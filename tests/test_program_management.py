"""Tests for safe AdGuard VPN CLI management and backup metadata."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from services import program_manager
from services.program_privileged import _validate_members, _version_from_output
import tarfile
import ast

from services import program_privileged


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

    def test_update_and_restore_fail_closed_if_status_is_unknown(self):
        with mock.patch.object(program_privileged, "_run", return_value=(1, "status timeout")):
            with self.assertRaises(program_privileged.ProgramHelperError):
                program_privileged._require_disconnected()

    def test_update_and_restore_refuse_connected_vpn(self):
        with mock.patch.object(program_privileged, "_run", return_value=(0, "Connected to TALLINN in TUN mode")):
            with self.assertRaises(program_privileged.ProgramHelperError):
                program_privileged._require_disconnected()

    def test_disconnected_state_is_accepted(self):
        with mock.patch.object(program_privileged, "_run", return_value=(0, "Disconnected")):
            program_privileged._require_disconnected()


class ProgramTabRegistrationTests(unittest.TestCase):
    def test_program_tab_is_registered_in_main_notebook(self):
        source = (Path(__file__).parents[1] / "ui" / "tabs.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        calls = [
            node for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "append_page"
        ]
        self.assertTrue(any(
            isinstance(call.args[0], ast.Call)
            and isinstance(call.args[0].func, ast.Name)
            and call.args[0].func.id == "build_program_tab"
            and any(
                keyword.arg == "label"
                and isinstance(keyword.value, ast.Constant)
                and keyword.value.value == "Программа AdGuard"
                for keyword in call.args[1].keywords
            )
            for call in calls if len(call.args) >= 2
        ))


if __name__ == "__main__":
    unittest.main()
