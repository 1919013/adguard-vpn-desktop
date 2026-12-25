"""DNS controller ownership and CLI output parsing tests."""
import unittest

from modules.dns import DNSController


class DummyDNSClient:
    def __init__(self):
        self.applied = []
        self.restores = 0

    def apply(self, *args):
        self.applied.append(args)
        return {"active": True}

    def restore(self):
        self.restores += 1
        return {"restored": True}

    def status(self):
        return {"active": False}


class DNSControllerOwnershipTests(unittest.TestCase):
    def make_controller(self, config, status="Connected to STOCKHOLM in TUN mode, running on tun0"):
        def runner(args, timeout=8):
            if args == ["config", "show"]:
                return 0, config
            if args == ["status"]:
                return 0, status
            raise AssertionError(args)
        client = DummyDNSClient()
        return DNSController(client=client, cli_runner=runner), client

    def test_refuses_gui_dns_when_cli_also_manages_system_dns(self):
        controller, client = self.make_controller("Change system DNS: on")
        with self.assertRaisesRegex(RuntimeError, "Change system DNS: on"):
            controller.apply("cloudflare", "standard")
        self.assertEqual(client.applied, [])

    def test_allows_gui_dns_when_cli_dns_management_is_off(self):
        controller, client = self.make_controller(
            "Change system DNS: off",
            "Connected to \x1b[1mSTOCKHOLM\x1b[0m in \x1b[1mTUN\x1b[0m mode, running on \x1b[1mtun0\x1b[0m",
        )
        result = controller.apply("cloudflare", "standard")
        self.assertTrue(result["active"])
        self.assertEqual(
            client.applied,
            [("cloudflare", "tun0", ("1.1.1.1", "1.0.0.1", "2606:4700:4700::1111", "2606:4700:4700::1001"))],
        )

    def test_refuses_gui_dns_when_cli_dns_owner_is_unknown(self):
        controller, client = self.make_controller("VPN mode: TUN")
        with self.assertRaisesRegex(RuntimeError, "Не удалось однозначно определить"):
            controller.apply("cloudflare", "default")
        self.assertEqual(client.applied, [])

    def test_system_restore_does_not_require_cli_dns_setting(self):
        controller, client = self.make_controller("Change system DNS: on")
        self.assertTrue(controller.apply("system", "").get("restored"))
        self.assertEqual(client.restores, 1)


if __name__ == "__main__":
    unittest.main()
