"""Tests for safe transfer of system-DNS ownership between CLI and GUI."""
import unittest

from modules.dns import DNSController


class FakeDNSClient:
    def __init__(self, active=False, restore_ok=True):
        self.active = active
        self.restore_ok = restore_ok
        self.restore_calls = 0

    def status(self):
        return {"active": self.active}

    def restore(self):
        self.restore_calls += 1
        if not self.restore_ok:
            raise RuntimeError("restore failed")
        self.active = False
        return {"restored": True}


class FakeCLI:
    def __init__(self, enabled=False):
        self.enabled = enabled
        self.calls = []

    def __call__(self, args, timeout=8):
        self.calls.append(list(args))
        if args == ["config", "show"]:
            return 0, "Change system DNS: " + ("on" if self.enabled else "off")
        if args[:2] == ["config", "set-change-system-dns"]:
            self.enabled = args[2] == "on"
            return 0, "OK"
        if args == ["status"]:
            return 0, "Disconnected"
        return 2, "unsupported"


class SystemDNSOwnershipTests(unittest.TestCase):
    def test_reads_effective_cli_state(self):
        cli = FakeCLI(enabled=True)
        controller = DNSController(FakeDNSClient(), cli_runner=cli)
        self.assertTrue(controller.system_dns_state())

    def test_switching_off_is_read_back_and_verified(self):
        cli = FakeCLI(enabled=True)
        controller = DNSController(FakeDNSClient(), cli_runner=cli)
        result = controller.set_system_dns(False)
        self.assertFalse(result["change_system_dns"])
        self.assertIn(["config", "set-change-system-dns", "off"], cli.calls)

    def test_switching_on_restores_active_temporary_dns_before_cli_command(self):
        cli = FakeCLI(enabled=False)
        client = FakeDNSClient(active=True)
        controller = DNSController(client, cli_runner=cli)
        result = controller.set_system_dns(True)
        self.assertTrue(result["change_system_dns"])
        self.assertTrue(result["restored_temporary_dns"])
        self.assertEqual(client.restore_calls, 1)
        self.assertLess(
            cli.calls.index(["config", "show"]),
            cli.calls.index(["config", "set-change-system-dns", "on"]),
        )

    def test_restore_failure_blocks_cli_setting_change(self):
        cli = FakeCLI(enabled=False)
        client = FakeDNSClient(active=True, restore_ok=False)
        controller = DNSController(client, cli_runner=cli)
        with self.assertRaises(RuntimeError):
            controller.set_system_dns(True)
        self.assertFalse(cli.enabled)
        self.assertNotIn(["config", "set-change-system-dns", "on"], cli.calls)

    def test_unknown_temporary_dns_state_blocks_cli_setting_change(self):
        class UnknownClient:
            def status(self):
                return {}
        cli = FakeCLI(enabled=False)
        controller = DNSController(UnknownClient(), cli_runner=cli)
        with self.assertRaises(RuntimeError):
            controller.set_system_dns(True)
        self.assertNotIn(["config", "set-change-system-dns", "on"], cli.calls)

    def test_cli_failure_and_readback_mismatch_are_not_reported_as_success(self):
        class FailedCLI(FakeCLI):
            def __call__(self, args, timeout=8):
                if args[:2] == ["config", "set-change-system-dns"]:
                    return 1, "failed"
                return super().__call__(args, timeout)
        cli = FailedCLI(enabled=False)
        with self.assertRaises(RuntimeError):
            DNSController(FakeDNSClient(), cli_runner=cli).set_system_dns(True)

    def test_cli_already_on_still_restores_stale_wrapper_dns(self):
        cli = FakeCLI(enabled=True)
        client = FakeDNSClient(active=True)
        result = DNSController(client, cli_runner=cli).set_system_dns(True)
        self.assertTrue(result["already_set"])
        self.assertTrue(result["restored_temporary_dns"])
        self.assertEqual(client.restore_calls, 1)
        self.assertNotIn(["config", "set-change-system-dns", "on"], cli.calls)

    def test_already_selected_state_is_idempotent(self):
        cli = FakeCLI(enabled=False)
        result = DNSController(FakeDNSClient(active=True), cli_runner=cli).set_system_dns(False)
        self.assertTrue(result["already_set"])
        self.assertEqual(result["change_system_dns"], False)


if __name__ == "__main__":
    unittest.main()
