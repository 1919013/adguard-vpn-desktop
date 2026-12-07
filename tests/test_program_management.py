"""Tests for safe AdGuard VPN CLI management and backup metadata."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from services import program_manager
from services.program_privileged import _validate_members, _version_from_output
import tarfile


class ProgramManagerTests(unittest.TestCase):
    def test_detects_missing_cli(self):
        with mock.patch.object(program_manager, "locate_cli", return_value=None):
            result = program_manager.inspect_installation()
        self.assertFalse(result["installed"])
        self.assertIsNone(result["version"])

    def test_reads_installed_version_without_shell(self):
        with mock.patch.object(program_manager, "locate_cli", return_value="/opt/adguardvpn_cli/adguardvpn-cli"), \
             mock.patch.object(program_manager, "_run", return_value=(0, "AdGuard VPN CLI v1.8.3")) as run:
            result = program_manager.inspect_installation()
        self.assertTrue(result["installed"])
        self.assertEqual(result["version"], "1.8.3")
        run.assert_called_once_with(
            ["/opt/adguardvpn_cli/adguardvpn-cli", "--version"], timeout=15
        )

    def test_check_update_uses_official_cli_subcommand(self):
        with mock.patch.object(program_manager, "locate_cli", return_value="/opt/adguardvpn_cli/adguardvpn-cli"), \
             mock.patch.object(program_manager, "_run", return_value=(0, "No updates available")) as run:
            result = program_manager.check_updates()
        self.assertEqual(result, (0, "No updates available"))
        run.assert_called_once_with(
            ["/opt/adguardvpn_cli/adguardvpn-cli", "check-update"], timeout=90
        )

    def test_backup_listing_ignores_invalid_metadata(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            backup_id = "20261207T101112123456Z-v1.8.3"
            (root / f"{backup_id}.tar.gz").write_bytes(b"archive-placeholder")
            (root / f"{backup_id}.json").write_text(json.dumps({
                "schema": 1, "id": backup_id, "version": "1.8.3",
                "archive": f"{backup_id}.tar.gz", "sha256": "a" * 64,
            }), encoding="utf-8")
            (root / "bad.json").write_text(json.dumps({
                "schema": 1, "id": "../../etc/passwd",
                "archive": "../../etc/passwd.tar.gz",
            }), encoding="utf-8")
            with mock.patch.object(program_manager, "BACKUP_METADATA_DIR", root):
                items = program_manager.list_backups()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["id"], backup_id)
        self.assertTrue(items[0]["available"])


class ProgramBackupValidationTests(unittest.TestCase):
    def member(self, name, kind="file", linkname=""):
        item = tarfile.TarInfo(name)
        if kind == "dir":
            item.type = tarfile.DIRTYPE
        elif kind == "symlink":
            item.type = tarfile.SYMTYPE
            item.linkname = linkname
        elif kind == "fifo":
            item.type = tarfile.FIFOTYPE
        else:
            item.type = tarfile.REGTYPE
        return item

    def test_accepts_normal_install_tree(self):
        self.assertTrue(_validate_members([
            self.member("adguardvpn_cli", "dir"),
            self.member("adguardvpn_cli/adguardvpn-cli"),
            self.member("adguardvpn_cli/lib/runtime.so"),
        ]))

    def test_rejects_absolute_and_parent_traversal_paths(self):
        self.assertFalse(_validate_members([self.member("/etc/passwd")]))
        self.assertFalse(_validate_members([self.member("adguardvpn_cli/../../etc/passwd")]))

    def test_rejects_symlink_escape_and_special_files(self):
        self.assertFalse(_validate_members([
            self.member("adguardvpn_cli/escape", "symlink", "../../../etc")
        ]))
        self.assertFalse(_validate_members([self.member("adguardvpn_cli/pipe", "fifo")]))

    def test_accepts_relative_symlink_inside_install_tree(self):
        self.assertTrue(_validate_members([
            self.member("adguardvpn_cli/bin", "dir"),
            self.member("adguardvpn_cli/lib", "dir"),
            self.member("adguardvpn_cli/bin/lib", "symlink", "../lib"),
        ]))

    def test_parses_version_output(self):
        self.assertEqual(_version_from_output("AdGuard VPN CLI v1.8.3"), "1.8.3")
        self.assertEqual(_version_from_output("version unavailable"), "unknown")


if __name__ == "__main__":
    unittest.main()
