"""Regression tests for the Debian application-menu launcher."""
import configparser
import unittest
from pathlib import Path


ROOT = Path(__file__).parents[1]


class DesktopLauncherTests(unittest.TestCase):
    def test_desktop_entry_uses_installed_gui_executable_without_terminal(self):
        parser = configparser.ConfigParser(interpolation=None)
        parser.read(ROOT / "adguard-vpn-desktop.desktop", encoding="utf-8")
        entry = parser["Desktop Entry"]
        self.assertEqual(entry.get("Terminal"), "false")
        self.assertEqual(entry.get("Exec"), "/usr/bin/adguard-vpn-desktop")
        self.assertEqual(entry.get("TryExec"), "/usr/bin/adguard-vpn-desktop")
        self.assertEqual(entry.get("DBusActivatable"), "false")

    def test_package_installs_and_runs_legacy_launcher_migration_helper(self):
        install = (ROOT / "debian" / "install").read_text(encoding="utf-8")
        rules = (ROOT / "debian" / "rules").read_text(encoding="utf-8")
        postinst = (ROOT / "debian" / "postinst").read_text(encoding="utf-8")
        self.assertIn(
            "tools/adguard-vpn-desktop-launcher-migrate usr/libexec",
            install,
        )
        self.assertIn("adguard-vpn-desktop-launcher-migrate", rules)
        self.assertIn("/usr/libexec/adguard-vpn-desktop-launcher-migrate", postinst)

    def test_installed_launcher_replaces_itself_with_python_gui_process(self):
        launcher = (ROOT / "tools" / "adguard-vpn-desktop").read_text(encoding="utf-8")
        self.assertIn('exec /usr/bin/python3 /usr/lib/adguard-vpn-desktop/main.py "$@"', launcher)
        self.assertNotIn("gnome-terminal", launcher)
        self.assertNotIn("x-terminal-emulator", launcher)


if __name__ == "__main__":
    unittest.main()
