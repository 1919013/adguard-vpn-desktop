"""Unit tests for DNS manager and its UI-independent controller."""
import json
import os
import tempfile
import unittest

from modules.dns import DNSController
from services.dns_manager import (
    ADGUARD_DNS, BACKUP_FIELDS, DNSManager, DNSManagerError, TEST_PROFILES,
)


class FakeManager:
    def status(self):
        return {"vpn_connected_tun": True, "vpn_output": "connected", "profiles": {}}
    def dry_run(self):
        return {"changes_made": False}
    def create_backup(self):
        return "/tmp/test-backup.json"
    def apply_adguard_dns(self):
        self.applied = True
    def validate_backup(self):
        return {"created": "today", "profiles": {}}
    def restore(self):
        self.restored = True


class DNSManagerTests(unittest.TestCase):
    def test_production_profiles_are_rejected(self):
        for profile in ("custom-wired-profile", "custom-wifi-profile"):
            with self.subTest(profile=profile):
                with self.assertRaises(ValueError):
                    DNSManager(profiles=(profile,))

    def test_unknown_test_profile_is_rejected(self):
        with self.assertRaises(ValueError):
            DNSManager(profiles=("unapproved-user-profile",))

    def test_dry_run_never_changes_network(self):
        calls = []

        def runner(command, timeout=15):
            calls.append(command)
            if command[:2] == ["adguardvpn-cli", "status"]:
                return 0, "Connected to RIGA in TUN mode, running on tun0"
            if "connection" in command and "show" in command:
                return 0, ""
            return 0, ""

        with tempfile.TemporaryDirectory() as directory:
            manager = DNSManager(state_dir=directory, runner=runner)
            result = manager.dry_run()
            self.assertTrue(result["vpn_connected_tun"])
            self.assertFalse(result["changes_made"])
            self.assertFalse(any("modify" in command for command in calls))

    def test_backup_validation_rejects_wrong_profile_set(self):
        with tempfile.TemporaryDirectory() as directory:
            manager = DNSManager(state_dir=directory, runner=lambda *a, **k: (0, ""))
            manager._ensure_state_dir()
            data = {
                "version": 1,
                "created": "now",
                "profiles": {
                    TEST_PROFILES[0]: {field: "" for field in BACKUP_FIELDS}
                },
            }
            manager.backup_file.write_text(json.dumps(data), encoding="utf-8")
            os.chmod(manager.backup_file, 0o600)
            with self.assertRaises(DNSManagerError):
                manager.validate_backup()

    def test_backup_validation_accepts_complete_owned_0600_file(self):
        with tempfile.TemporaryDirectory() as directory:
            manager = DNSManager(state_dir=directory, runner=lambda *a, **k: (0, ""))
            manager._ensure_state_dir()
            data = {
                "version": 1,
                "created": "now",
                "profiles": {
                    profile: {field: "" for field in BACKUP_FIELDS}
                    for profile in TEST_PROFILES
                },
            }
            manager.backup_file.write_text(json.dumps(data), encoding="utf-8")
            os.chmod(manager.backup_file, 0o600)
            self.assertEqual(manager.validate_backup(), data)

    def test_missing_test_profiles_are_reported_as_not_created(self):
        def runner(command, timeout=15):
            if command[:2] == ["adguardvpn-cli", "status"]:
                return 0, "Connected to HELSINKI in TUN mode, running on tun0"
            if command[-2:] == ["connection", "show"]:
                return 0, ""
            if command[-3:] == ["connection", "show", "--active"]:
                return 0, ""
            return 0, ""

        with tempfile.TemporaryDirectory() as directory:
            manager = DNSManager(state_dir=directory, runner=runner)
            status = manager.status()
            for profile in TEST_PROFILES:
                self.assertTrue(status["profiles"][profile]["not_created"])
                self.assertFalse(status["profiles"][profile]["exists"])
                self.assertNotIn("error", status["profiles"][profile])

    def test_dns_constants(self):
        self.assertEqual(ADGUARD_DNS, ("46.243.231.30", "46.243.231.31"))


class DNSControllerTests(unittest.TestCase):
    def test_controller_delegates_status(self):
        controller = DNSController(FakeManager())
        self.assertTrue(controller.get_status()["vpn_connected_tun"])

    def test_controller_delegates_dry_run(self):
        controller = DNSController(FakeManager())
        self.assertFalse(controller.get_dry_run()["changes_made"])

    def test_controller_delegates_backup(self):
        controller = DNSController(FakeManager())
        self.assertEqual(controller.create_backup(), "/tmp/test-backup.json")

    def test_controller_delegates_apply_and_restore(self):
        manager = FakeManager()
        controller = DNSController(manager)
        controller.apply()
        controller.restore()
        self.assertTrue(manager.applied)
        self.assertTrue(manager.restored)


    def test_runtime_dns_requires_confirmed_tun(self):
        from types import SimpleNamespace
        class Inspector:
            def inspect(self):
                return SimpleNamespace(connected=False, tunnel_interface="")
        class Client:
            def apply(self, *args):
                raise AssertionError("DNS must not be changed without TUN")
        controller = DNSController(
            FakeManager(), runtime_client=Client(), routing_inspector=Inspector()
        )
        with self.assertRaisesRegex(RuntimeError, "не подтвердил активный TUN"):
            controller.apply_runtime_dns()

    def test_runtime_dns_applies_and_verifies_real_dns(self):
        from types import SimpleNamespace
        class Inspector:
            def inspect(self):
                return SimpleNamespace(connected=True, tunnel_interface="tun0")
        class Guard:
            def read_cli_upstreams(self):
                return ("46.243.231.30", "46.243.231.31")
            def inspect(self, tunnel):
                self.checked = tunnel
                return {"ready": True, "probed_servers": ("46.243.231.30", "46.243.231.31"), "reasons": ()}
        class Client:
            def apply(self, tunnel, servers):
                self.applied = (tunnel, servers)
                return {"active": True, "tunnel": tunnel, "dns_servers": list(servers)}
            def restore(self):
                self.restored = True
                return {"restored": True}
        client, guard = Client(), Guard()
        controller = DNSController(
            FakeManager(), runtime_client=client,
            routing_inspector=Inspector(), dns_guard=guard,
        )
        result = controller.apply_runtime_dns()
        self.assertEqual(client.applied, ("tun0", ("46.243.231.30", "46.243.231.31")))
        self.assertEqual(guard.checked, "tun0")
        self.assertEqual(result["verification"]["probed_servers"], ["46.243.231.30", "46.243.231.31"])

    def test_runtime_dns_rolls_back_when_verification_fails(self):
        from types import SimpleNamespace
        class Inspector:
            def inspect(self):
                return SimpleNamespace(connected=True, tunnel_interface="tun0")
        class Guard:
            def read_cli_upstreams(self):
                return ("46.243.231.30",)
            def inspect(self, tunnel):
                return {"ready": False, "probed_servers": (), "reasons": ("DNS probe failed",)}
        class Client:
            restored = False
            def apply(self, tunnel, servers):
                return {"active": True}
            def restore(self):
                self.restored = True
                return {"restored": True}
        client = Client()
        controller = DNSController(
            FakeManager(), runtime_client=client,
            routing_inspector=Inspector(), dns_guard=Guard(),
        )
        with self.assertRaisesRegex(RuntimeError, "DNS probe failed"):
            controller.apply_runtime_dns()
        self.assertTrue(client.restored)


if __name__ == "__main__":
    unittest.main()
