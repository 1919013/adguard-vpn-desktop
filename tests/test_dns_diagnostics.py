"""Read-only system DNS diagnostic tests."""
import unittest
from types import SimpleNamespace
from unittest import mock

from modules.dns import DNSController


class DNSControllerDiagnosticTests(unittest.TestCase):
    def test_diagnose_reports_systemd_networkmanager_and_cli_without_mutations(self):
        cli = mock.Mock(side_effect=[
            (0, "Change system DNS: on\nDNS upstream: Default\nMode: tun\nTunnel routing mode: auto"),
            (0, "Connected to STOCKHOLM in TUN mode, running on tun0\nWarning: System DNS could not be configured"),
        ])
        controller = DNSController(client=object(), cli_runner=cli)
        with (
            mock.patch(
                "modules.dns.subprocess.run",
                side_effect=[
                    SimpleNamespace(returncode=0, stdout="inactive\n"),
                    SimpleNamespace(returncode=0, stdout="GENERAL.DEVICE: enp1s0\nIP4.DNS: 192.0.2.1\n"),
                ],
            ) as run,
            mock.patch("modules.dns.Path.read_text", return_value="nameserver 192.168.17.3\n"),
        ):
            report = controller.diagnose()

        self.assertIn("systemd-resolved: inactive", report)
        self.assertIn("192.168.17.3 не является публичным глобальным адресом", report)
        self.assertIn("NetworkManager", report)
        self.assertIn("Change system DNS: on", report)
        self.assertIn("System DNS could not be configured", report)
        self.assertEqual(cli.call_args_list, [
            mock.call(["config", "show"], timeout=8),
            mock.call(["status"], timeout=8),
        ])
        self.assertEqual(run.call_count, 2)
        self.assertFalse(any(
            "modify" in call.args[0] or call.args[0][:2] == ["nmcli", "connection"]
            for call in run.call_args_list
        ))
        self.assertIn("ничего не меняет", report)


if __name__ == "__main__":
    unittest.main()
