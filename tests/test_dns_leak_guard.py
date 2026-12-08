"""Tests for the read-only DNS leak guard."""
import tempfile
import unittest
from pathlib import Path

from services.dns_leak_guard import DNSLeakGuard, _dns_question


class DNSLeakGuardTests(unittest.TestCase):
    def test_dns_question_uses_wire_format_terminator(self):
        packet = _dns_question("example.com", 0x1234)
        self.assertEqual(packet[:2], b"\\x12\\x34")
        self.assertEqual(packet[-5:], b"\\x00\\x01\\x00\\x01")
        self.assertIn(b"\\x07example\\x03com\\x00", packet)

    def test_ready_only_when_cli_and_system_dns_match_and_route_over_tun(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cli = root / "cli-resolv.conf"
            active = root / "resolv.conf"
            cli.write_text("nameserver 46.243.231.30\nnameserver 46.243.231.31\n")
            active.write_text("nameserver 46.243.231.30\nnameserver 46.243.231.31\n")

            def runner(argv, timeout=8):
                return 0, '[{"dst":"46.243.231.30","dev":"tun0"}]' if argv[-1] == "46.243.231.30" else '[{"dst":"46.243.231.31","dev":"tun0"}]'

            guard = DNSLeakGuard(runner=runner, resolv_conf=active, cli_resolv_conf=cli, probe=lambda server: True)
            result = guard.inspect("tun0")
            self.assertTrue(result["ready"], result["reasons"])
            self.assertEqual(set(result["servers"]), {"46.243.231.30", "46.243.231.31"})

    def test_refuses_mismatched_system_resolver(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cli = root / "cli-resolv.conf"
            active = root / "resolv.conf"
            cli.write_text("nameserver 46.243.231.30\n")
            active.write_text("nameserver 192.168.17.3\n")
            guard = DNSLeakGuard(
                runner=lambda argv, timeout=8: (0, '[{"dev":"tun0"}]'),
                resolv_conf=active, cli_resolv_conf=cli, probe=lambda server: False,
            )
            result = guard.inspect("tun0")
            self.assertFalse(result["ready"])
            self.assertTrue(any("не совпадают" in reason for reason in result["reasons"]))

    def test_refuses_dns_route_outside_tunnel(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cli = root / "cli-resolv.conf"
            active = root / "resolv.conf"
            cli.write_text("nameserver 46.243.231.30\n")
            active.write_text("nameserver 46.243.231.30\n")
            guard = DNSLeakGuard(
                runner=lambda argv, timeout=8: (0, '[{"dev":"enp1s0"}]'),
                resolv_conf=active, cli_resolv_conf=cli,
            )
            result = guard.inspect("tun0")
            self.assertFalse(result["ready"])
            self.assertTrue(any("не подтверждён через tun0" in reason for reason in result["reasons"]))

    def test_refuses_loopback_stub_resolver(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cli = root / "cli-resolv.conf"
            active = root / "resolv.conf"
            cli.write_text("nameserver 46.243.231.30\n")
            active.write_text("nameserver 127.0.0.53\n")
            guard = DNSLeakGuard(resolv_conf=active, cli_resolv_conf=cli)
            result = guard.inspect("tun0")
            self.assertFalse(result["ready"])
            self.assertTrue(any("DNS-stub" in reason for reason in result["reasons"]))

    
    def test_reads_cli_upstreams(self):
        with tempfile.TemporaryDirectory() as tmp:
            cli = Path(tmp) / "cli-resolv.conf"
            cli.write_text("# CLI resolver\nnameserver 46.243.231.30\nnameserver 2606:4700:4700::1111\n")
            guard = DNSLeakGuard(cli_resolv_conf=cli)
            self.assertEqual(
                guard.read_cli_upstreams(),
                ("46.243.231.30", "2606:4700:4700::1111"),
            )

    def test_real_dns_probe_is_required_for_ready_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cli = root / "cli-resolv.conf"
            active = root / "resolv.conf"
            cli.write_text("nameserver 46.243.231.30\n")
            active.write_text("nameserver 46.243.231.30\n")
            guard = DNSLeakGuard(
                runner=lambda argv, timeout=8: (0, '[{"dev":"tun0"}]'),
                resolv_conf=active, cli_resolv_conf=cli,
                probe=lambda server: False,
            )
            result = guard.inspect("tun0")
            self.assertFalse(result["ready"])
            self.assertEqual(result["probed_servers"], ())
            self.assertTrue(any("Реальный DNS-запрос" in reason for reason in result["reasons"]))


if __name__ == "__main__":
    unittest.main()
