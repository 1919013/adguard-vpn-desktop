"""Tests for least-privilege DNS Polkit entry points."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from services.polkit_dns import PolkitDNSClient
import services.polkit_dns as polkit_dns


class PolkitDNSClientTests(unittest.TestCase):
    def make_executable(self, path):
        path.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        path.chmod(0o755)
        return path

    def test_read_only_status_uses_passwordless_fixed_polkit_action(self):
        with tempfile.TemporaryDirectory() as temp:
            helper = self.make_executable(Path(temp) / "dns-helper")
            status_helper = self.make_executable(Path(temp) / "dns-status")
            runner = mock.Mock(return_value=SimpleNamespace(
                returncode=0, stdout=json.dumps({"active": False})
            ))
            client = PolkitDNSClient(helper=helper, status_helper=status_helper, runner=runner)
            with mock.patch.object(polkit_dns.shutil, "which", return_value="/usr/bin/pkexec"):
                self.assertEqual(client.status(), {"active": False})
        runner.assert_called_once_with(
            ["/usr/bin/pkexec", str(status_helper)],
            text=True, stdout=mock.ANY, stderr=mock.ANY, timeout=45, check=False,
        )

    def test_mutating_dns_operation_still_uses_authenticated_helper(self):
        with tempfile.TemporaryDirectory() as temp:
            helper = self.make_executable(Path(temp) / "dns-helper")
            status_helper = self.make_executable(Path(temp) / "dns-status")
            runner = mock.Mock(return_value=SimpleNamespace(
                returncode=0, stdout=json.dumps({"active": True})
            ))
            client = PolkitDNSClient(helper=helper, status_helper=status_helper, runner=runner)
            with mock.patch.object(polkit_dns.shutil, "which", return_value="/usr/bin/pkexec"):
                client.restore()
        self.assertEqual(runner.call_args.args[0][:3], [
            "/usr/bin/pkexec", str(helper), "restore"
        ])

    def test_read_only_status_rejects_missing_fixed_helper(self):
        client = PolkitDNSClient(
            helper=Path("/not-used"), status_helper=Path("/missing-dns-status"),
            runner=mock.Mock(),
        )
        with (
            mock.patch.object(polkit_dns.shutil, "which", return_value="/usr/bin/pkexec"),
            self.assertRaisesRegex(RuntimeError, "helper не установлен"),
        ):
            client.status()


class DNSStatusEntrypointTests(unittest.TestCase):
    def test_status_entrypoint_rejects_user_arguments(self):
        source = (Path(__file__).parents[1] / "tools" / "adguard-vpn-desktop-dns-status").read_text(encoding="utf-8")
        self.assertIn("if len(sys.argv) != 1:", source)
        self.assertIn('os.execv(HELPER, [HELPER, "status"])', source)
        self.assertNotIn("sys.argv[1]", source)


if __name__ == "__main__":
    unittest.main()
