"""Tests for safe AdGuard VPN CLI management and backup metadata."""
import hashlib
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

    def test_reads_build_id_and_sha256_of_installed_cli(self):
        with tempfile.TemporaryDirectory() as temp:
            binary = Path(temp) / "adguardvpn-cli"
            binary.write_bytes(b"test AdGuard CLI executable")
            build_id = "20261211T172042000229Z-v1.8.3"
            with mock.patch.object(program_manager, "locate_cli", return_value=str(binary)), \
                 mock.patch.object(
                     program_manager, "_run",
                     return_value=(0, "AdGuard VPN CLI v1.8.3\nBuild ID: " + build_id),
                 ):
                result = program_manager.inspect_installation()
            self.assertEqual(result["version"], "1.8.3")
            self.assertEqual(result["build_id"], build_id)
            self.assertEqual(
                result["sha256"],
                hashlib.sha256(b"test AdGuard CLI executable").hexdigest(),
            )

    def test_check_update_uses_official_cli_subcommand(self):
        with mock.patch.object(program_manager, "locate_cli", return_value="/opt/adguardvpn_cli/adguardvpn-cli"), \
             mock.patch.object(program_manager, "_run", return_value=(0, "No updates available")) as run:
            result = program_manager.check_updates()
        self.assertEqual(result, (0, "No updates available"))
        run.assert_called_once_with(
            ["/opt/adguardvpn_cli/adguardvpn-cli", "check-update"], timeout=90
        )

    def test_connect_uses_noninteractive_cli_and_confirms_connected_status(self):
        calls = []
        def runner(argv, timeout=30):
            calls.append((argv, timeout))
            if argv[-2:] == ["connect", "-y"]:
                return 0, "Connecting to RIGA"
            if argv[-1:] == ["status"]:
                return 0, "Connected to RIGA in TUN mode, running on tun0"
            return 1, "unexpected command"
        with (
            mock.patch.object(program_manager, "locate_cli", return_value="/opt/adguardvpn_cli/adguardvpn-cli"),
            mock.patch.object(program_manager, "_run", side_effect=runner),
        ):
            code, output = program_manager.connect()
        self.assertEqual(code, 0)
        self.assertIn("Connected to RIGA", output)
        self.assertEqual(calls[0][0], ["/opt/adguardvpn_cli/adguardvpn-cli", "connect", "-y"])
        self.assertEqual(calls[1][0], ["/opt/adguardvpn_cli/adguardvpn-cli", "status"])

    def test_connect_fails_if_cli_does_not_confirm_connection(self):
        def runner(argv, timeout=30):
            if argv[-2:] == ["connect", "-y"]:
                return 0, "Connect command completed"
            return 0, "Disconnected"
        with (
            mock.patch.object(program_manager, "locate_cli", return_value="/opt/adguardvpn_cli/adguardvpn-cli"),
            mock.patch.object(program_manager, "_run", side_effect=runner),
        ):
            code, output = program_manager.connect()
        self.assertNotEqual(code, 0)
        self.assertIn("не подтверждено", output)

    def test_disconnect_confirms_disconnected_status(self):
        def runner(argv, timeout=30):
            if argv[-1:] == ["disconnect"]:
                return 0, "Disconnecting"
            return 0, "Disconnected"
        with (
            mock.patch.object(program_manager, "locate_cli", return_value="/opt/adguardvpn_cli/adguardvpn-cli"),
            mock.patch.object(program_manager, "_run", side_effect=runner),
        ):
            code, output = program_manager.disconnect()
        self.assertEqual(code, 0)
        self.assertIn("Disconnected", output)

    def test_backup_listing_uses_privileged_helper(self):
        payload = {"backups": [{
            "id": "20261211T172042000229Z-v1.8.3",
            "version": "1.8.3", "created_utc": "20261211T172042000229Z",
            "available": True,
        }]}
        with mock.patch.object(program_manager, "_run_privileged", return_value=(0, json.dumps(payload))) as run:
            items, error = program_manager.list_backups_with_status()
        run.assert_called_once_with("list")
        self.assertIsNone(error)
        self.assertEqual(items[0]["version"], "1.8.3")
        self.assertTrue(items[0]["available"])

    def test_backup_listing_reports_authorization_denial(self):
        with mock.patch.object(program_manager, "_run_privileged", return_value=(1, "Not authorized")):
            items, error = program_manager.list_backups_with_status()
        self.assertEqual(items, [])
        self.assertIn("Not authorized", error)

    def test_backup_listing_rejects_malformed_helper_response(self):
        with mock.patch.object(program_manager, "_run_privileged", return_value=(0, "not-json")):
            items, error = program_manager.list_backups_with_status()
        self.assertEqual(items, [])
        self.assertIn("некорректный", error)

    def test_backup_listing_ignores_invalid_metadata(self):
        valid = {
            "id": "20261207T101112123456Z-v1.8.3",
            "version": "1.8.3",
            "created_utc": "20261207T101112123456Z",
            "available": True,
        }
        payload = {"backups": [valid, {"id": "../../etc/passwd"}]}
        with mock.patch.object(program_manager, "_run_privileged", return_value=(0, json.dumps(payload))):
            items = program_manager.list_backups()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["id"], valid["id"])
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

    def test_privileged_listing_returns_only_public_metadata(self):
        records = [{
            "id": "20261211T172042000229Z-v1.8.3",
            "version": "1.8.3", "created_utc": "20261211T172042000229Z",
            "sha256": "a" * 64, "archive": "private.tar.gz", "available": True,
        }]
        with (
            mock.patch.object(program_privileged, "_require_root"),
            mock.patch.object(program_privileged, "_ensure_backup_dir"),
            mock.patch.object(program_privileged, "_list_backups", return_value=records),
        ):
            result = program_privileged._list_backup_metadata()
        self.assertEqual(result["backups"], [{
            "id": records[0]["id"], "version": "1.8.3",
            "created_utc": records[0]["created_utc"], "available": True,
        }])
        self.assertNotIn("sha256", result["backups"][0])
        self.assertNotIn("archive", result["backups"][0])

    def test_backup_and_restore_previous_installation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            install = root / "opt" / "adguardvpn_cli"
            install.mkdir(parents=True)
            backups = root / "var" / "program-backups"
            binary = install / "adguardvpn-cli"

            def write_cli(version):
                binary.write_text(
                    "#!/bin/sh\n"
                    'if [ "$1" = "--version" ]; then echo "AdGuard VPN CLI v'
                    + version
                    + '"; elif [ "$1" = "status" ]; then echo "Disconnected"; fi\n',
                    encoding="utf-8",
                )
                binary.chmod(0o755)

            write_cli("1.8.3")
            ensure_dir = lambda: backups.mkdir(parents=True, exist_ok=True)
            with (
                mock.patch.object(program_privileged, "INSTALL_DIR", install),
                mock.patch.object(program_privileged, "BACKUP_DIR", backups),
                mock.patch.object(program_privileged, "_require_root"),
                mock.patch.object(program_privileged, "_ensure_backup_dir", side_effect=ensure_dir),
            ):
                saved = program_privileged._backup_current()
                write_cli("1.8.4")
                restored = program_privileged._restore(saved["id"])
                self.assertTrue(restored["restored"])
                self.assertEqual(restored["version"], "1.8.3")
                self.assertEqual(restored["previous_version"], "1.8.4")
                self.assertEqual(program_privileged._version_from_output(
                    program_privileged._run([str(binary), "--version"])[1]
                ), "1.8.3")
                self.assertTrue((backups / f"{restored['rollback_backup']}.tar.gz").is_file())


    def test_restore_refuses_when_cli_status_is_unavailable(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            install = root / "opt" / "adguardvpn_cli"
            install.mkdir(parents=True)
            binary = install / "adguardvpn-cli"
            binary.write_text('#!/bin/sh\necho "AdGuard VPN CLI v1.8.3"\n', encoding="utf-8")
            binary.chmod(0o755)
            backups = root / "var" / "program-backups"
            ensure_dir = lambda: backups.mkdir(parents=True, exist_ok=True)
            with (
                mock.patch.object(program_privileged, "INSTALL_DIR", install),
                mock.patch.object(program_privileged, "BACKUP_DIR", backups),
                mock.patch.object(program_privileged, "_require_root"),
                mock.patch.object(program_privileged, "_ensure_backup_dir", side_effect=ensure_dir),
            ):
                saved = program_privileged._backup_current()
                with (
                    mock.patch.object(program_privileged, "_check_installation", return_value="1.8.3"),
                    mock.patch.object(program_privileged, "_run", return_value=(1, "status timeout")),
                ):
                    with self.assertRaises(program_privileged.ProgramHelperError):
                        program_privileged._restore(saved["id"])
                self.assertTrue(binary.is_file())
                self.assertIn("1.8.3", binary.read_text(encoding="utf-8"))

    def test_restore_rejects_archive_checksum_mismatch(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            install = root / "opt" / "adguardvpn_cli"
            install.mkdir(parents=True)
            binary = install / "adguardvpn-cli"
            binary.write_text('#!/bin/sh\necho "AdGuard VPN CLI v1.8.3"\n', encoding="utf-8")
            binary.chmod(0o755)
            backups = root / "var" / "program-backups"
            ensure_dir = lambda: backups.mkdir(parents=True, exist_ok=True)
            with (
                mock.patch.object(program_privileged, "INSTALL_DIR", install),
                mock.patch.object(program_privileged, "BACKUP_DIR", backups),
                mock.patch.object(program_privileged, "_require_root"),
                mock.patch.object(program_privileged, "_ensure_backup_dir", side_effect=ensure_dir),
            ):
                saved = program_privileged._backup_current()
                archive = backups / saved["archive"]
                archive.write_bytes(archive.read_bytes() + b"tamper")
                with self.assertRaises(program_privileged.ProgramHelperError):
                    program_privileged._verify_archive(saved["id"])

    def test_tun_route_diagnostics_deduplicate_repeated_routes(self):
        routes = [
            {"dst": "1.0.0.0/8", "dev": "tun0"},
            {"dst": "2.0.0.0/7", "dev": "tun0"},
            {"dst": "2000::/4", "dev": "tun0"},
            {"dst": "default", "dev": "enp1s0"},
        ]
        with mock.patch.object(program_privileged, "_run", return_value=(0, json.dumps(routes))):
            self.assertEqual(program_privileged._routes_using_tun(), ["tun0"])

    def test_tun_interface_diagnostics_deduplicate_names(self):
        links = [
            {"ifname": "tun0", "flags": ["UP"]},
            {"ifname": "tun0", "flags": ["UP"]},
            {"ifname": "wlp2s0", "flags": ["UP"]},
        ]
        with mock.patch.object(program_privileged, "_run", return_value=(0, json.dumps(links))):
            self.assertEqual(program_privileged._tun_interfaces(), ["tun0"])

    def test_logged_out_cli_is_accepted_only_when_runtime_is_absent(self):
        with (
            mock.patch.object(program_privileged, "_run", return_value=(1, "You are not logged in")),
            mock.patch.object(program_privileged, "_active_cli_processes", return_value=[]),
            mock.patch.object(program_privileged, "_tun_interfaces", return_value=[]),
            mock.patch.object(program_privileged, "_routes_using_tun", return_value=[]),
        ):
            program_privileged._require_disconnected()

    def test_logged_out_cli_is_rejected_when_tun_interface_exists(self):
        with (
            mock.patch.object(program_privileged, "_run", return_value=(1, "You are not logged in")),
            mock.patch.object(program_privileged, "_active_cli_processes", return_value=[]),
            mock.patch.object(program_privileged, "_tun_interfaces", return_value=["tun0"]),
            mock.patch.object(program_privileged, "_routes_using_tun", return_value=[]),
        ):
            with self.assertRaises(program_privileged.ProgramHelperError):
                program_privileged._require_disconnected()

    def test_logged_out_cli_is_rejected_when_cli_process_exists(self):
        with (
            mock.patch.object(program_privileged, "_run", return_value=(1, "You are not logged in")),
            mock.patch.object(program_privileged, "_active_cli_processes", return_value=["1234"]),
            mock.patch.object(program_privileged, "_tun_interfaces", return_value=[]),
            mock.patch.object(program_privileged, "_routes_using_tun", return_value=[]),
        ):
            with self.assertRaises(program_privileged.ProgramHelperError):
                program_privileged._require_disconnected()

    def test_logged_out_cli_is_rejected_when_tun_route_exists(self):
        with (
            mock.patch.object(program_privileged, "_run", return_value=(1, "You are not logged in")),
            mock.patch.object(program_privileged, "_active_cli_processes", return_value=[]),
            mock.patch.object(program_privileged, "_tun_interfaces", return_value=[]),
            mock.patch.object(program_privileged, "_routes_using_tun", return_value=["tun0"]),
        ):
            with self.assertRaises(program_privileged.ProgramHelperError):
                program_privileged._require_disconnected()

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
        assignments = [
            node for node in ast.walk(tree)
            if isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name) and target.id == "TAB_REGISTRY" for target in node.targets)
        ]
        self.assertTrue(assignments)
        entries = assignments[0].value.elts
        self.assertTrue(any(
            isinstance(entry, ast.Tuple)
            and len(entry.elts) == 3
            and isinstance(entry.elts[0], ast.Constant)
            and entry.elts[0].value == "program"
            and isinstance(entry.elts[1], ast.Name)
            and entry.elts[1].id == "build_program_tab"
            for entry in entries
        ))

    def test_language_tab_is_registered_in_main_notebook(self):
        source = (Path(__file__).parents[1] / "ui" / "tabs.py").read_text(encoding="utf-8")
        self.assertIn("build_language_tab", source)
        self.assertIn('"language"', source)


if __name__ == "__main__":
    unittest.main()
