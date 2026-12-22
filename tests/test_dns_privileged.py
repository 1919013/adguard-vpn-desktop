"""Tests for transactional, runtime-only NetworkManager DNS helper."""
import json
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from services.dns_privileged import DNSHelperError, DNSLockBusy, TemporaryDNSHelper


class FakeNetwork:
    def __init__(self):
        self.commands = []
        self.fail_once = False
        self.vpn_connected = True
        self.vpn_status_code = 0
        self.vpn_status_output = None
        self.dhcp_dns = {
            "enp1s0": (["192.168.1.1"], []),
            "wlp2s0": (["192.168.2.1"], ["2001:db8::53"]),
        }
        self.runtime_dns = {key: (list(v4), list(v6)) for key, (v4, v6) in self.dhcp_dns.items()}
        self.fail_reapply = False
        self.uuids = {"enp1s0": "uuid-wired", "wlp2s0": "uuid-wifi"}
        self.nft_exists = False
        self.nft_rules = []
        self.system_dns_fail = False
        self.resolver_unavailable = False

    def runner(self, argv, **kwargs):
        self.commands.append(list(argv))
        if argv[:3] == ["nft", "list", "table"]:
            return SimpleNamespace(returncode=0 if self.nft_exists else 1, stdout="" if self.nft_exists else "table not found")
        if argv[:3] == ["nft", "add", "table"]:
            self.nft_exists = True
            return SimpleNamespace(returncode=0, stdout="")
        if argv[:3] == ["nft", "add", "chain"] or argv[:3] == ["nft", "add", "rule"]:
            self.nft_rules.append(list(argv))
            return SimpleNamespace(returncode=0, stdout="")
        if argv[:3] == ["nft", "delete", "table"]:
            self.nft_exists = False
            return SimpleNamespace(returncode=0, stdout="")
        if argv[:2] == ["getent", "ahosts"]:
            if self.resolver_unavailable:
                return SimpleNamespace(returncode=2, stdout="Temporary failure in name resolution")
            overridden = any(
                self.runtime_dns.get(dev) != self.dhcp_dns.get(dev)
                for dev in self.dhcp_dns
            )
            if self.system_dns_fail and overridden:
                return SimpleNamespace(returncode=2, stdout="Temporary failure in name resolution")
            return SimpleNamespace(returncode=0, stdout="93.184.216.34 STREAM example.com")
        if argv[:2] == ["adguardvpn-cli", "status"]:
            out = self.vpn_status_output
            if out is None:
                out = "Connected to TALLINN in TUN mode, running on tun0" if self.vpn_connected else "Disconnected"
            return SimpleNamespace(returncode=self.vpn_status_code, stdout=out)
        if argv[:2] == ["nmcli", "--colors"] and argv[-2:] == ["device", "status"]:
            return SimpleNamespace(returncode=0, stdout="enp1s0:ethernet:connected\nwlp2s0:wifi:connected\ntun0:tun:connected")
        if argv[:2] == ["nmcli", "--get-values"]:
            dev = argv[-1]
            return SimpleNamespace(returncode=0, stdout=self.uuids.get(dev, ""))
        if argv[:2] == ["nmcli", "--colors"] and "IP4.DNS,IP6.DNS" in argv:
            dev = argv[-1]
            v4, v6 = self.runtime_dns.get(dev, ([], []))
            output = "IP4.DNS:" + ",".join(v4) + "\nIP6.DNS:" + ",".join(v6)
            return SimpleNamespace(returncode=0, stdout=output)
        if "connection" in argv and "show" in argv:
            return SimpleNamespace(returncode=0, stdout=(
                "ipv4.dns:192.168.1.1\nipv4.ignore-auto-dns:no\nipv4.dns-priority:100\n"
                "ipv6.dns:2001:db8::1\nipv6.ignore-auto-dns:no\nipv6.dns-priority:100"
            ))
        if argv[:4] in (["ip", "-j", "-4", "route"], ["ip", "-j", "-6", "route"]):
            return SimpleNamespace(returncode=0, stdout='[{"dev":"tun0"}]')
        if argv[:3] == ["nmcli", "device", "reapply"]:
            if self.fail_reapply:
                return SimpleNamespace(returncode=1, stdout="simulated reapply failure")
            dev = argv[3]
            self.runtime_dns[dev] = (
                list(self.dhcp_dns.get(dev, ([], []))[0]),
                list(self.dhcp_dns.get(dev, ([], []))[1]),
            )
            return SimpleNamespace(returncode=0, stdout="reapplied")
        if argv[:3] == ["nmcli", "device", "modify"]:
            if self.fail_once and "wlp2s0" in argv:
                self.fail_once = False
                return SimpleNamespace(returncode=1, stdout="simulated failure")
            dev = argv[3]
            v4 = argv[argv.index("ipv4.dns") + 1].split()
            v6 = argv[argv.index("ipv6.dns") + 1].split()
            self.runtime_dns[dev] = (v4, v6)
            return SimpleNamespace(returncode=0, stdout="success")
        return SimpleNamespace(returncode=0, stdout="")

    def helper(self, state_file):
        return TemporaryDNSHelper(state_file=state_file, runner=self.runner,
                                   euid=lambda: 0, which=lambda name: "/usr/bin/" + name,
                                   state_owner=os.getuid)


class TemporaryDNSHelperTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.state_file = os.path.join(self.tmp.name, "dns-runtime.json")
        self.fake = FakeNetwork()
        self.helper = self.fake.helper(self.state_file)
        self.env = patch.dict(os.environ, {"PKEXEC_UID": "0"})
        self.env.start()
        self.addCleanup(self.env.stop)

    def _apply(self):
        with patch.object(TemporaryDNSHelper, "_probe_dns", return_value=None):
            return self.helper.apply(provider="cloudflare",
                servers=["1.1.1.1", "2606:4700:4700::1111"], tunnel="tun0")


    def test_state_directory_must_not_be_a_symlink(self):
        real_dir = os.path.join(self.tmp.name, "real-state")
        os.mkdir(real_dir, 0o700)
        link_dir = os.path.join(self.tmp.name, "linked-state")
        os.symlink(real_dir, link_dir)
        helper = self.fake.helper(os.path.join(link_dir, "dns-runtime.json"))
        with self.assertRaises(DNSHelperError):
            helper._locked()

    def test_state_directory_permissions_are_restricted(self):
        directory = os.path.join(self.tmp.name, "open-state")
        os.mkdir(directory, 0o755)
        helper = self.fake.helper(os.path.join(directory, "dns-runtime.json"))
        fd = helper._locked()
        os.close(fd)
        self.assertEqual(os.stat(directory).st_mode & 0o777, 0o700)

    def test_apply_and_restore_are_runtime_only_and_private(self):
        result = self._apply()
        self.assertTrue(result["active"])
        self.assertEqual(set(result["devices"]), {"enp1s0", "wlp2s0"})
        with open(self.state_file, encoding="utf-8") as stream:
            state = json.load(stream)
        self.assertEqual(state["owner"], "adguard-vpn-desktop-dns")
        self.assertEqual(state["phase"], "active")
        self.assertTrue(self.fake.nft_exists)
        self.assertEqual(os.stat(self.state_file).st_mode & 0o777, 0o600)
        self.assertTrue(any(c[:3] == ["nmcli", "device", "modify"] for c in self.fake.commands))
        apply_commands = [c for c in self.fake.commands if c[:3] == ["nmcli", "device", "modify"]]
        self.assertIn("-32768", apply_commands[0])
        self.assertIn("ipv4.dns-priority", apply_commands[0])
        self.assertIn("ipv6.dns-priority", apply_commands[0])
        self.assertFalse(any("connection" in c and "modify" in c for c in self.fake.commands))
        self.assertTrue(self.helper.restore()["restored"])
        reapply_commands = [c for c in self.fake.commands if c[:3] == ["nmcli", "device", "reapply"]]
        self.assertEqual({c[3] for c in reapply_commands}, {"enp1s0", "wlp2s0"})
        self.assertEqual(self.fake.runtime_dns, self.fake.dhcp_dns)
        self.assertFalse(any("connection" in c and "modify" in c for c in self.fake.commands))
        self.assertFalse(os.path.exists(self.state_file))

    def test_restore_uses_current_dhcp_and_ra_dns_after_lease_change(self):
        self._apply()
        # Simulate DHCP renewal and a changed IPv6 DNS advertisement while the
        # temporary DNS override is active. Restore must not replay old values.
        self.fake.dhcp_dns["enp1s0"] = (["192.168.1.254"], [])
        self.fake.dhcp_dns["wlp2s0"] = (["192.168.2.254"], ["2001:db8::99"])
        self.assertTrue(self.helper.restore()["restored"])
        self.assertEqual(self.fake.runtime_dns, self.fake.dhcp_dns)
        self.assertFalse(os.path.exists(self.state_file))
        self.assertFalse(self.fake.nft_exists)

    def test_restore_does_not_reapply_a_replacement_connection(self):
        self._apply()
        self.fake.uuids["enp1s0"] = "replacement-profile"
        self.fake.runtime_dns["enp1s0"] = (["192.168.1.1"], [])
        self.assertTrue(self.helper.restore()["restored"])
        reapply_devices = [
            command[3] for command in self.fake.commands
            if command[:3] == ["nmcli", "device", "reapply"]
        ]
        self.assertNotIn("enp1s0", reapply_devices)
        self.assertIn("wlp2s0", reapply_devices)
        self.assertEqual(self.fake.runtime_dns["enp1s0"], (["192.168.1.1"], []))
        self.assertFalse(os.path.exists(self.state_file))

    def test_reapply_failure_keeps_state_and_dns_guard(self):
        self._apply()
        self.fake.fail_reapply = True
        with self.assertRaisesRegex(DNSHelperError, "watchdog повторит попытку"):
            self.helper.restore()
        self.assertTrue(os.path.exists(self.state_file))
        self.assertTrue(self.fake.nft_exists)
        state = json.load(open(self.state_file, encoding="utf-8"))
        self.assertEqual(state["phase"], "restore-pending")

    def test_system_resolver_is_checked_after_applying_dns(self):
        result = self._apply()
        self.assertTrue(result["active"])
        getent_index = next(i for i, command in enumerate(self.fake.commands)
                            if command[:3] == ["getent", "ahosts", "example.com"])
        modify_indices = [i for i, command in enumerate(self.fake.commands)
                          if command[:3] == ["nmcli", "device", "modify"]]
        self.assertTrue(modify_indices)
        self.assertGreater(getent_index, max(modify_indices))

    def test_failed_system_resolution_rolls_back_dns_and_firewall(self):
        self.fake.system_dns_fail = True
        with self.assertRaisesRegex(DNSHelperError, "Системный DNS"):
            self._apply()
        self.assertFalse(os.path.exists(self.state_file))
        self.assertFalse(self.fake.nft_exists)
        self.assertEqual(
            sum(1 for c in self.fake.commands if c[:3] == ["nmcli", "device", "modify"]), 2
        )
        self.assertEqual(
            sum(1 for c in self.fake.commands if c[:3] == ["nmcli", "device", "reapply"]), 2
        )

    def test_refuses_dns_server_route_outside_vpn(self):
        original = self.fake.runner
        def runner(argv, **kwargs):
            if argv[:4] == ["ip", "-j", "-4", "route"]:
                return SimpleNamespace(returncode=0, stdout='[{"dev":"enp1s0"}]')
            return original(argv, **kwargs)
        self.helper.runner = runner
        with patch.object(TemporaryDNSHelper, "_probe_dns", return_value=None):
            with self.assertRaises(DNSHelperError):
                self._apply()
        self.assertFalse(os.path.exists(self.state_file))
        self.assertFalse(any(c[:3] == ["nmcli", "device", "modify"] for c in self.fake.commands))

    def test_partial_apply_failure_rolls_back_all_devices(self):
        self.fake.fail_once = True
        with patch.object(TemporaryDNSHelper, "_probe_dns", return_value=None):
            with self.assertRaises(DNSHelperError):
                self._apply()
        self.assertFalse(os.path.exists(self.state_file))
        self.assertFalse(self.fake.nft_exists)
        self.assertEqual(sum(1 for c in self.fake.commands if c[:3] == ["nmcli", "device", "modify"]), 2)
        self.assertEqual(sum(1 for c in self.fake.commands if c[:3] == ["nmcli", "device", "reapply"]), 2)

    def test_refuses_preexisting_firewall_table_without_deleting_it(self):
        self.fake.nft_exists = True
        with patch.object(TemporaryDNSHelper, "_probe_dns", return_value=None):
            with self.assertRaises(DNSHelperError):
                self._apply()
        self.assertTrue(self.fake.nft_exists)
        self.assertFalse(any(c[:3] == ["nmcli", "device", "modify"] for c in self.fake.commands))
        self.assertFalse(os.path.exists(self.state_file))

    def test_watchdog_restores_after_vpn_disconnect(self):
        self._apply()
        self.fake.vpn_connected = False
        self.assertTrue(self.helper.watchdog_once())
        self.assertFalse(os.path.exists(self.state_file))

    def test_watchdog_keeps_state_for_ansi_formatted_connected_status(self):
        self._apply()
        self.fake.vpn_status_output = "\\x1b[1mConnected to STOCKHOLM in TUN mode, running on tun0\\x1b[0m"
        self.assertFalse(self.helper.watchdog_once())
        self.assertTrue(os.path.exists(self.state_file))
        self.assertTrue(self.fake.nft_exists)

    def test_watchdog_restores_when_connected_tun_changes(self):
        self._apply()
        self.fake.vpn_status_output = "Connected to STOCKHOLM in TUN mode, running on tun1"
        self.assertTrue(self.helper.watchdog_once())
        self.assertFalse(os.path.exists(self.state_file))
        self.assertFalse(self.fake.nft_exists)

    def test_watchdog_does_not_restore_on_cli_status_error(self):
        self._apply()
        self.fake.vpn_status_code = 1
        self.fake.vpn_status_output = "temporary CLI failure"
        self.assertFalse(self.helper.watchdog_once())
        self.assertTrue(os.path.exists(self.state_file))
        self.assertTrue(self.fake.nft_exists)
        self.assertFalse(any(c[:3] == ["nmcli", "device", "reapply"]
                             for c in self.fake.commands))

    def test_watchdog_does_not_restore_on_unrecognized_cli_status(self):
        self._apply()
        self.fake.vpn_status_output = "AdGuard VPN status is temporarily unavailable"
        self.assertFalse(self.helper.watchdog_once())
        self.assertTrue(os.path.exists(self.state_file))
        self.assertTrue(self.fake.nft_exists)

    def test_watchdog_reinstalls_missing_guard_when_cli_status_is_unknown(self):
        self._apply()
        self.fake.nft_exists = False
        self.fake.nft_rules.clear()
        self.fake.vpn_status_code = 1
        self.assertFalse(self.helper.watchdog_once())
        self.assertTrue(os.path.exists(self.state_file))
        self.assertTrue(self.fake.nft_exists)
        self.assertTrue(self.fake.nft_rules)

    def test_watchdog_skips_tick_when_gui_owns_dns_lock(self):
        self._apply()
        lock_fd = self.helper._locked()
        try:
            self.assertFalse(self.helper.watchdog_once())
        finally:
            os.close(lock_fd)
        self.assertTrue(os.path.exists(self.state_file))
        self.assertTrue(self.fake.nft_exists)

    def test_lock_contention_has_a_distinct_exception(self):
        lock_fd = self.helper._locked()
        try:
            with self.assertRaises(DNSLockBusy):
                self.helper._locked()
        finally:
            os.close(lock_fd)


    def test_restore_releases_dns_guard_when_nm_state_is_restored_but_resolver_probe_fails(self):
        self._apply()
        self.fake.resolver_unavailable = True
        result = self.helper.restore()
        self.assertTrue(result["restored"])
        self.assertFalse(result["resolver_ok"])
        self.assertIn("не смог разрешить", result["resolver_warning"])
        self.assertFalse(self.fake.nft_exists)
        self.assertFalse(os.path.exists(self.state_file))
        self.assertEqual(self.fake.runtime_dns, self.fake.dhcp_dns)

    def test_restore_keeps_state_if_nmcli_cannot_be_queried(self):
        self._apply()
        def failed_runner(argv, **kwargs):
            if argv[:2] == ["nmcli", "--colors"]:
                return SimpleNamespace(returncode=1, stdout="NetworkManager unavailable")
            return self.fake.runner(argv, **kwargs)
        self.helper.runner = failed_runner
        with self.assertRaises(DNSHelperError):
            self.helper.restore()
        self.assertTrue(os.path.exists(self.state_file))
        self.assertTrue(self.fake.nft_exists)


if __name__ == "__main__":
    unittest.main()
