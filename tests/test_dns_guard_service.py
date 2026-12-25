"""Regression tests for the DNS watchdog systemd sandbox."""
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
UNIT = ROOT / "debian" / "adguard-vpn-desktop-dns-guard.service"


class DNSGuardServiceTests(unittest.TestCase):
    def test_netlink_is_allowed_without_weakening_other_sandboxing(self):
        content = UNIT.read_text(encoding="utf-8")
        settings = {}
        for line in content.splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            settings[key] = value

        families = set(settings["RestrictAddressFamilies"].split())
        self.assertTrue({"AF_UNIX", "AF_INET", "AF_INET6", "AF_NETLINK"} <= families)
        self.assertTrue({"NoNewPrivileges", "PrivateTmp", "ProtectSystem",
                         "ProtectHome", "ReadWritePaths", "LockPersonality"} <= settings.keys())
        self.assertEqual(settings["NoNewPrivileges"], "true")
        self.assertEqual(settings["ProtectSystem"], "strict")
        self.assertEqual(settings["ProtectHome"], "read-only")
        self.assertEqual(settings["LockPersonality"], "true")


if __name__ == "__main__":
    unittest.main()
