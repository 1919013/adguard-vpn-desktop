"""Security and behavior tests for per-user desktop launcher migration."""
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from services.launcher_migration import migrate_user_launchers


class LauncherMigrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name) / "home"
        app_dir = self.home / ".local" / "share" / "applications"
        app_dir.mkdir(parents=True)
        self.user = SimpleNamespace(
            pw_name="desktop-test", pw_uid=os.getuid(), pw_dir=str(self.home)
        )
        self.app_dir = app_dir
        self.legacy = app_dir / "adguard-vpn-desktop.desktop"
        self.backup = app_dir / "adguard-vpn-desktop.desktop.legacy.bak"

    def write_legacy(self, terminal="true"):
        self.legacy.write_text(
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Name=ADGuard VPN Desktop\n"
            "Exec=adguard-vpn-desktop\n"
            f"Terminal={terminal}\n",
            encoding="utf-8",
        )

    def test_migrates_only_known_terminal_true_override(self):
        self.write_legacy()
        result = migrate_user_launchers([self.user], update_database=False)
        self.assertEqual(result[0]["status"], "migrated")
        self.assertFalse(self.legacy.exists())
        self.assertTrue(self.backup.is_file())
        self.assertIn("Terminal=true", self.backup.read_text(encoding="utf-8"))

    def test_does_not_change_correct_or_unrelated_desktop_entry(self):
        self.write_legacy(terminal="false")
        result = migrate_user_launchers([self.user], update_database=False)
        self.assertEqual(result[0]["status"], "unrelated-or-already-correct")
        self.assertTrue(self.legacy.is_file())
        self.assertFalse(self.backup.exists())

    def test_does_not_follow_symlink_desktop_file(self):
        target = self.app_dir / "other.desktop"
        target.write_text("[Desktop Entry]\nName=Other\n", encoding="utf-8")
        self.legacy.symlink_to(target)
        result = migrate_user_launchers([self.user], update_database=False)
        self.assertEqual(result[0]["status"], "skipped-symlink-or-unreadable-launcher")
        self.assertTrue(self.legacy.is_symlink())
        self.assertTrue(target.is_file())

    def test_existing_backup_is_never_overwritten(self):
        self.write_legacy()
        self.backup.write_text("previous preserved backup", encoding="utf-8")
        result = migrate_user_launchers([self.user], update_database=False)
        self.assertEqual(result[0]["status"], "backup-exists-conflict-left-in-place")
        self.assertTrue(self.legacy.is_file())
        self.assertEqual(self.backup.read_text(encoding="utf-8"), "previous preserved backup")

    def test_does_not_follow_symlink_parent_directory(self):
        real = self.home / "real-local"
        real.mkdir()
        (self.home / ".local").rename(self.home / ".local-old")
        (self.home / ".local").symlink_to(real, target_is_directory=True)
        result = migrate_user_launchers([self.user], update_database=False)
        self.assertEqual(result[0]["status"], "skipped-missing-or-symlink-directory")

    def test_migration_is_idempotent_and_does_not_create_backup_piles(self):
        self.write_legacy()
        first = migrate_user_launchers([self.user], update_database=False)
        self.assertEqual(first[0]["status"], "migrated")
        self.write_legacy()
        second = migrate_user_launchers([self.user], update_database=False)
        self.assertEqual(second[0]["status"], "backup-exists-conflict-left-in-place")
        self.assertEqual(len(list(self.app_dir.glob("*.legacy.bak"))), 1)
        self.assertTrue(self.legacy.is_file())

    def test_migrates_multiple_local_desktop_users(self):
        second_home = Path(self.temp.name) / "home-two"
        second_app_dir = second_home / ".local" / "share" / "applications"
        second_app_dir.mkdir(parents=True)
        second_user = SimpleNamespace(
            pw_name="desktop-test-two", pw_uid=os.getuid(), pw_dir=str(second_home)
        )
        self.write_legacy()
        second_legacy = second_app_dir / "adguard-vpn-desktop.desktop"
        second_legacy.write_text(self.legacy.read_text(encoding="utf-8"), encoding="utf-8")
        results = migrate_user_launchers([self.user, second_user], update_database=False)
        self.assertEqual([item["status"] for item in results], ["migrated", "migrated"])
        self.assertTrue(self.backup.is_file())
        self.assertTrue((second_app_dir / "adguard-vpn-desktop.desktop.legacy.bak").is_file())

    def test_ignores_system_accounts(self):
        system_user = SimpleNamespace(pw_name="daemon", pw_uid=1, pw_dir=str(self.home))
        self.assertEqual(migrate_user_launchers([system_user], update_database=False), [])


if __name__ == "__main__":
    unittest.main()
