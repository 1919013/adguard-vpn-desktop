"""Tests for CLI configuration parsing and VPN status monitoring."""
import unittest

from services.split_tunnel_runtime import read_cli_split_tunnel_config, SplitTunnelRuntimeError
from services.vpn_status_watcher import VPNStatusWatcher


class SplitTunnelRuntimeTests(unittest.TestCase):
    def test_accepts_explicit_tun_script_and_system_dns(self):
        output = (
            "VPN mode: TUN\n"
            "VPN tunnel routing mode: SCRIPT\n"
            "Change system DNS: on\n"
        )
        result = read_cli_split_tunnel_config(lambda args, timeout=12: (0, output))
        self.assertEqual(result["routing_mode"], "SCRIPT")
        self.assertTrue(result["change_system_dns"])

    def test_refuses_auto_routing(self):
        output = (
            "VPN mode: TUN\n"
            "VPN tunnel routing mode: AUTO\n"
            "Change system DNS: on\n"
        )
        with self.assertRaises(SplitTunnelRuntimeError):
            read_cli_split_tunnel_config(lambda args, timeout=12: (0, output))

    def test_refuses_unknown_configuration_format(self):
        with self.assertRaises(SplitTunnelRuntimeError):
            read_cli_split_tunnel_config(lambda args, timeout=12: (0, "connected"))

    def test_status_parser_requires_connected_tun_interface(self):
        parser = VPNStatusWatcher._active_interface
        self.assertEqual(parser(0, "Connected to Riga running on tun0"), "tun0")
        self.assertIsNone(parser(0, "Disconnected"))
        self.assertIsNone(parser(1, "Connected to Riga running on tun0"))

    def test_stop_routing_delegates_to_the_named_application(self):
        from services.split_tunnel_runtime import SplitTunnelRuntime
        runtime = SplitTunnelRuntime.__new__(SplitTunnelRuntime)
        calls = []
        class Session:
            def request_stop(self, desktop_id, timeout):
                calls.append((desktop_id, timeout))
                return True
        runtime.session = Session()
        self.assertTrue(runtime.stop_routing("org.example.App.desktop", timeout=1))
        self.assertEqual(calls, [("org.example.App.desktop", 1)])


if __name__ == "__main__":
    unittest.main()
