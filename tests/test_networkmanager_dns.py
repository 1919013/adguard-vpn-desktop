import tempfile
import unittest
from pathlib import Path

from services.networkmanager_dns import (
    NetworkManagerDNSInventory,
    NetworkManagerDNSError,
    _csv_values,
    _split_nmcli,
)


class NetworkManagerDNSInventoryTests(unittest.TestCase):
    def test_nmcli_terse_parser_preserves_escaped_colons(self):
        self.assertEqual(
            _split_nmcli(r"Office\: VLAN:uuid-1:ethernet:enp1s0"),
            [["Office: VLAN", "uuid-1", "ethernet", "enp1s0"]],
        )

    def test_nmcli_terse_parser_preserves_escaped_ipv6_colons(self):
        self.assertEqual(
            _split_nmcli(r"IP6.DNS[1]:2001\:4860\:4860\:\:8888"),
            [["IP6.DNS[1]", "2001:4860:4860::8888"]],
        )

    def test_csv_values_splits_nmcli_dns_lists(self):
        self.assertEqual(
            _csv_values("1.1.1.1, 8.8.8.8;2001:4860:4860::8888"),
            ["1.1.1.1", "8.8.8.8", "2001:4860:4860::8888"],
        )

    def test_inventory_is_read_only_and_reports_multiple_active_connections(self):
        profile = "\n".join([
            "connection.id:Wired",
            "connection.uuid:uuid-wired",
            "connection.type:802-3-ethernet",
            "ipv4.method:auto",
            "ipv4.ignore-auto-dns:no",
            "ipv4.dns:",
            "ipv4.dns-search:",
            "ipv4.dns-priority:0",
            "ipv6.method:auto",
            "ipv6.ignore-auto-dns:no",
            "ipv6.dns:",
            "ipv6.dns-search:",
            "ipv6.dns-priority:0",
        ])

        def runner(argv, timeout=12):
            if "busctl" in argv:
                return 0, "GetAppliedConnection method u a{sa{sv}}t -\nReapply method a{sa{sv}}tu - -"
            if "general" in argv and "status" in argv:
                return 0, "STATE:connected"
            if "device" in argv and "show" in argv:
                return 0, "\n".join([
                    "GENERAL.DEVICE:enp1s0",
                    "GENERAL.TYPE:ethernet",
                    "IP4.DNS[1]:192.168.17.3",
                    "IP6.DNS:",
                    "DHCP4.OPTION[1]:domain_name_servers = 192.168.17.3",
                    "GENERAL.DBUS-PATH:/org/freedesktop/NetworkManager/Devices/2",
                    "GENERAL.DEVICE:wlp2s0",
                    "GENERAL.TYPE:wifi",
                    "IP4.DNS[1]:192.168.17.4",
                    "IP6.DNS:",
                    "DHCP4.OPTION[1]:domain_name_servers = 192.168.17.4",
                ])
            if "connection" in argv and "--active" in argv:
                return 0, (
                    "Wired:uuid-wired:802-3-ethernet:enp1s0\n"
                    "WiFi:uuid-wifi:802-11-wireless:wlp2s0"
                )
            if "connection" in argv and "uuid" in argv:
                return 0, profile
            raise AssertionError(argv)

        with tempfile.TemporaryDirectory() as directory:
            resolv = Path(directory) / "resolv.conf"
            resolv.write_text(
                "nameserver 192.168.17.3\n"
                "nameserver 192.168.17.4\n",
                encoding="utf-8",
            )
            result = NetworkManagerDNSInventory(
                runner=runner,
                resolv_conf=resolv,
                applied_connection_reader=lambda _path: (
                    {
                        "connection": {"uuid": "uuid-wired"},
                        "ipv4": {"dns": ["192.168.17.3"]},
                        "ipv6": {},
                    },
                    9,
                ),
            ).inspect()

        self.assertEqual(len(result["active_connections"]), 2)
        self.assertEqual(
            result["effective_interface_dns"],
            ["192.168.17.3", "192.168.17.4"],
        )
        self.assertEqual(
            result["resolver"]["nameservers"],
            ["192.168.17.3", "192.168.17.4"],
        )
        self.assertFalse(result["changes_made"])
        self.assertFalse(result["write_supported"])
        wired = result["devices"][0]["raw"]
        self.assertIn("DHCP4.OPTION[1]", wired)
        self.assertIn("GENERAL.DBUS-PATH", wired)
        applied = result["dbus_devices"][0]["applied_dns_snapshot"]
        self.assertTrue(applied["available"])
        self.assertEqual(applied["connection_uuid"], "uuid-wired")
        self.assertEqual(applied["version_id"], 9)
        self.assertEqual(applied["families"]["ipv4"]["dns_servers"], ["192.168.17.3"])


    def test_dbus_device_introspection_reports_required_methods_without_mutation(self):
        calls = []

        def runner(argv, timeout=12):
            calls.append(argv)
            return 0, "GetAppliedConnection method u a{sa{sv}}t -\nReapply method a{sa{sv}}tu - -"

        inventory = NetworkManagerDNSInventory(runner=runner)
        result = inventory._inspect_dbus_device(
            "/org/freedesktop/NetworkManager/Devices/2"
        )
        self.assertTrue(result["available"])
        self.assertTrue(result["get_applied_connection"])
        self.assertTrue(result["reapply"])
        self.assertEqual(len(calls), 1)
        self.assertIn("introspect", calls[0])


    def test_dbus_device_introspection_rejects_unexpected_method_signature(self):
        inventory = NetworkManagerDNSInventory(
            runner=lambda argv, timeout=12: (
                0,
                "GetAppliedConnection method u a{sv}t -\n"
                "Reapply method a{sa{sv}}tu - -",
            )
        )
        result = inventory._inspect_dbus_device(
            "/org/freedesktop/NetworkManager/Devices/2"
        )
        self.assertFalse(result["get_applied_connection"])
        self.assertTrue(result["reapply"])
        self.assertIsNotNone(result["error"])

    def test_dbus_device_introspection_rejects_untrusted_object_path(self):
        calls = []
        inventory = NetworkManagerDNSInventory(
            runner=lambda argv, timeout=12: calls.append(argv) or (0, "")
        )
        result = inventory._inspect_dbus_device(
            "/org/freedesktop/NetworkManager/Settings/1"
        )
        self.assertFalse(result["available"])
        self.assertFalse(calls)

    def test_loopback_stub_is_detected(self):
        with tempfile.TemporaryDirectory() as directory:
            resolv = Path(directory) / "resolv.conf"
            resolv.write_text("nameserver 127.0.0.53\n", encoding="utf-8")
            inventory = NetworkManagerDNSInventory(
                runner=lambda argv, timeout=12: (0, ""),
                resolv_conf=resolv,
            )
            result = inventory._resolver_file()
        self.assertTrue(result["stub_detected"])

    def test_dns_mutation_fails_closed(self):
        inventory = NetworkManagerDNSInventory()
        with self.assertRaisesRegex(NetworkManagerDNSError, "заблокировано"):
            inventory.apply_temporary_dns(["1.1.1.1"])
        with self.assertRaisesRegex(NetworkManagerDNSError, "не создаются"):
            inventory.restore_temporary_dns()


    def test_applied_snapshot_contains_only_dns_properties_and_decodes_ip_bytes(self):
        from services.networkmanager_dns import _sanitize_applied_dns

        settings = {
            "connection": {"uuid": "uuid-1", "id": "Private profile name"},
            "ipv4": {
                "dns": [bytes([1, 1, 1, 1])],
                "dns-data": [{"address": "8.8.8.8", "gateway": "192.0.2.1"}],
                "ignore-auto-dns": True,
                "dns-search": ["example.test"],
                "dns-priority": -50,
                "password": "must-not-leak",
            },
            "ipv6": {
                "dns": [[0x20, 0x01, 0x48, 0x60, 0x48, 0x60, 0, 0, 0, 0, 0, 0, 0, 0, 0x88, 0x88]],
                "ignore-auto-dns": False,
            },
            "vpn": {"secrets": {"token": "must-not-leak"}},
        }
        result = _sanitize_applied_dns(settings, 42, "uuid-1")
        self.assertEqual(result["connection_uuid"], "uuid-1")
        self.assertEqual(result["version_id"], 42)
        self.assertEqual(result["families"]["ipv4"]["dns_servers"], ["1.1.1.1", "8.8.8.8"])
        self.assertEqual(result["families"]["ipv6"]["dns_servers"], ["2001:4860:4860::8888"])
        self.assertNotIn("password", str(result))
        self.assertNotIn("token", str(result))
        self.assertNotIn("Private profile name", str(result))

    def test_applied_snapshot_rejects_changed_connection_uuid(self):
        from services.networkmanager_dns import _sanitize_applied_dns

        with self.assertRaisesRegex(NetworkManagerDNSError, "UUID"):
            _sanitize_applied_dns(
                {"connection": {"uuid": "different"}, "ipv4": {}, "ipv6": {}},
                1,
                "expected",
            )

    def test_snapshot_reader_is_injected_and_versioned(self):
        reader_calls = []
        def reader(path):
            reader_calls.append(path)
            return (
                {"connection": {"uuid": "uuid-2"}, "ipv4": {"dns": ["9.9.9.9"]}},
                77,
            )
        inventory = NetworkManagerDNSInventory(applied_connection_reader=reader)
        result = inventory._get_applied_dns_snapshot(
            "/org/freedesktop/NetworkManager/Devices/4", "uuid-2"
        )
        self.assertTrue(result["available"])
        self.assertEqual(result["version_id"], 77)
        self.assertEqual(result["families"]["ipv4"]["dns_servers"], ["9.9.9.9"])
        self.assertEqual(reader_calls, ["/org/freedesktop/NetworkManager/Devices/4"])


if __name__ == "__main__":
    unittest.main()
