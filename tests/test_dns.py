"""Tests for DNS selection controller and polkit delegation."""
import unittest
from modules.dns import DNSController


class FakeClient:
    def __init__(self):
        self.applied, self.restored = [], False
        self.state = {"active": False}
    def apply(self, provider, tunnel, servers):
        self.applied.append((provider, tunnel, servers))
        return {"active": True}
    def restore(self):
        self.restored = True
        return {"restored": True}
    def status(self):
        return self.state


class DNSControllerTests(unittest.TestCase):
    def setUp(self):
        self.client = FakeClient()
        def cli_runner(args, timeout=8):
            if args == ["config", "show"]:
                return 0, "Change system DNS: off"
            return 0, "Connected to TALLINN in TUN mode, running on tun0"
        self.controller = DNSController(self.client, cli_runner=cli_runner)

    def test_apply_adguard_uses_selected_mode_and_live_tun(self):
        result = self.controller.apply("adguard", "default")
        self.assertTrue(result["active"])
        self.assertEqual(self.client.applied, [(
            "adguard", "tun0",
            ("94.140.14.14", "94.140.15.15", "2a10:50c0::ad1:ff", "2a10:50c0::ad2:ff"),
        )])

    def test_custom_dns_is_validated_before_polkit_call(self):
        self.controller.apply("custom", "", "1.1.1.1 1.0.0.1", "2606:4700:4700::1111")
        self.assertEqual(self.client.applied[0][0], "custom")
        self.assertEqual(self.client.applied[0][2], ("1.1.1.1", "1.0.0.1", "2606:4700:4700::1111"))

    def test_invalid_custom_dns_is_rejected(self):
        with self.assertRaises(ValueError):
            self.controller.apply("custom", "", "2001:db8::1", "")

    def test_system_dns_selection_restores_original_settings(self):
        self.controller.apply("system", "")
        self.assertTrue(self.client.restored)
        self.assertFalse(self.client.applied)

    def test_vpn_must_be_connected_in_tun_mode(self):
        def cli_runner(args, timeout=8):
            if args == ["config", "show"]:
                return 0, "Change system DNS: off"
            return 0, "Disconnected"
        controller = DNSController(self.client, cli_runner=cli_runner)
        with self.assertRaises(RuntimeError):
            controller.apply("google", "standard")
        self.assertFalse(self.client.applied)

    def test_status_delegates_to_polkit_client(self):
        self.client.state = {"active": True, "provider": "quad9"}
        self.assertEqual(self.controller.status(), self.client.state)


if __name__ == "__main__":
    unittest.main()
