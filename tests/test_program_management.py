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

    def test_connect_uses_shared_vpn_service_with_resolved_cli_path(self):
        service = mock.Mock()
        service.connect.return_value = (0, "Connected to RIGA in TUN mode, running on tun0")
        with (
            mock.patch.object(program_manager, "locate_cli", return_value="/opt/adguardvpn_cli/adguardvpn-cli"),
            mock.patch.object(program_manager, "_vpn_service", return_value=service) as factory,
        ):
            code, output = program_manager.connect()
        self.assertEqual(code, 0)
        self.assertIn("Connected to RIGA", output)
        factory.assert_called_once_with("/opt/adguardvpn_cli/adguardvpn-cli")
        service.connect.assert_called_once_with()

    def test_connect_reports_missing_cli_without_launching(self):
        with (
            mock.patch.object(program_manager, "locate_cli", return_value=None),
            mock.patch.object(program_manager, "_vpn_service") as factory,
        ):
            code, output = program_manager.connect()
        self.assertEqual(code, 127)
        self.assertIn("не установлен", output)
        factory.assert_not_called()

    def test_disconnect_uses_shared_vpn_service(self):
        service = mock.Mock()
        service.disconnect.return_value = (0, "Disconnected")
        with (
            mock.patch.object(program_manager, "locate_cli", return_value="/opt/adguardvpn_cli/adguardvpn-cli"),
            mock.patch.object(program_manager, "_vpn_service", return_value=service) as factory,
        ):
            code, output = program_manager.disconnect()
        self.assertEqual(code, 0)
        self.assertIn("Disconnected", output)
        factory.assert_called_once_with("/opt/adguardvpn_cli/adguardvpn-cli")
        service.disconnect.assert_called_once_with()

    def test_backup_listing_reports_permission_denied_instead_of_empty_list(self):
        directory = Path("/var/lib/adguard-vpn-desktop/program-backups")
        with (
            mock.patch.object(program_manager, "BACKUP_METADATA_DIR", directory),
            mock.patch.object(Path, "lstat", side_effect=PermissionError("Permission denied")),
        ):
            items, error = program_manager.list_backups_with_status()
        self.assertEqual(items, [])
        self.assertIsNotNone(error)
        self.assertIn("Permission denied", error)

    def test_backup_listing_reads_public_metadata_without_privileged_auth(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp) / "program-backups"
            directory.mkdir()
            backup_id = "20261211T172042000229Z-v1.8.3"
            (directory / f"{backup_id}.tar.gz").write_bytes(b"private archive")
            (directory / f"{backup_id}.tar.gz").chmod(0o600)
            metadata = {
                "id": backup_id, "version": "1.8.3",
                "created_utc": "20261211T172042000229Z",
                "sha256": "a" * 64, "archive": f"{backup_id}.tar.gz",
            }
            (directory / f"{backup_id}.json").write_text(json.dumps(metadata), encoding="utf-8")
            (directory / f"{backup_id}.json").chmod(0o644)
            with (
                mock.patch.object(program_manager, "BACKUP_METADATA_DIR", directory),
                mock.patch.object(program_manager, "_safe_backup_path", return_value=True),
                mock.patch.object(program_manager, "_run_privileged") as privileged,
            ):
                items, error = program_manager.list_backups_with_status()
        privileged.assert_not_called()
        self.assertIsNone(error)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["version"], "1.8.3")
        self.assertTrue(items[0]["available"])

    def test_backup_listing_reports_missing_archive_without_authentication(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp) / "program-backups"
            directory.mkdir()
            backup_id = "20261211T172042000229Z-v1.8.3"
            metadata = {
                "id": backup_id, "version": "1.8.3",
                "created_utc": "20261211T172042000229Z",
                "sha256": "a" * 64, "archive": f"{backup_id}.tar.gz",
            }
            (directory / f"{backup_id}.json").write_text(json.dumps(metadata), encoding="utf-8")
            with (
                mock.patch.object(program_manager, "BACKUP_METADATA_DIR", directory),
                mock.patch.object(program_manager, "_safe_backup_path", side_effect=lambda path, **kwargs: path.exists()),
                mock.patch.object(program_manager, "_run_privileged") as privileged,
            ):
                items, error = program_manager.list_backups_with_status()
        privileged.assert_not_called()
        self.assertIsNone(error)
        self.assertEqual(len(items), 1)
        self.assertFalse(items[0]["available"])

    def test_backup_listing_reports_only_invalid_metadata_without_authentication(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp) / "program-backups"
            directory.mkdir()
            (directory / "invalid.json").write_text('{"id":"../../etc/passwd"}', encoding="utf-8")
            with (
                mock.patch.object(program_manager, "BACKUP_METADATA_DIR", directory),
                mock.patch.object(program_manager, "_safe_backup_path", return_value=True),
                mock.patch.object(program_manager, "_run_privileged") as privileged,
            ):
                items, error = program_manager.list_backups_with_status()
        privileged.assert_not_called()
        self.assertEqual(items, [])
        self.assertIsNotNone(error)
        self.assertIn("invalid.json", error)

 
    def test_disconnect_guard_reads_status_as_requesting_desktop_user(self):
        account = mock.Mock(pw_name="vk", pw_dir="/home/vk")
        with (
            mock.patch.dict(program_privileged.os.environ, {"PKEXEC_UID": "1000"}),
            mock.patch.object(program_privileged.pwd, "getpwuid", return_value=account),
            mock.patch.object(program_privileged.shutil, "which", return_value="/usr/sbin/runuser"),
            mock.patch.object(program_privileged, "_run", return_value=(0, "Disconnected")) as run,
        ):
            program_privileged._require_disconnected()
        run.assert_called_once_with([
            "/usr/sbin/runuser", "-u", "vk", "--", "env",
            "HOME=/home/vk", "XDG_DATA_HOME=/home/vk/.local/share",
            "XDG_RUNTIME_DIR=/run/user/1000",
            "DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus",
            "PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
            str(program_privileged.INSTALL_DIR / program_privileged.BINARY_NAME), "status",
        ], timeout=15)

    def test_disconnect_guard_fails_closed_without_polkit_user_uid(self):
        with (
            mock.patch.dict(program_privileged.os.environ, {}, clear=True),
            mock.patch.object(program_privileged, "_run") as run,
        ):
            with self.assertRaises(program_privileged.ProgramHelperError):
                program_privileged._require_disconnected()
        run.assert_not_called()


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
                mock.patch.object(program_privileged, "_cli_status_as_requesting_user", return_value=(0, "Disconnected")),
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
                    mock.patch.object(program_privileged, "_cli_status_as_requesting_user", return_value=(1, "status timeout")),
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
            mock.patch.object(program_privileged, "_cli_status_as_requesting_user", return_value=(1, "You are not logged in")),
            mock.patch.object(program_privileged, "_active_cli_processes", return_value=[]),
            mock.patch.object(program_privileged, "_tun_interfaces", return_value=[]),
            mock.patch.object(program_privileged, "_routes_using_tun", return_value=[]),
        ):
            program_privileged._require_disconnected()

    def test_logged_out_cli_is_rejected_when_tun_interface_exists(self):
        with (
            mock.patch.object(program_privileged, "_cli_status_as_requesting_user", return_value=(1, "You are not logged in")),
            mock.patch.object(program_privileged, "_active_cli_processes", return_value=[]),
            mock.patch.object(program_privileged, "_tun_interfaces", return_value=["tun0"]),
            mock.patch.object(program_privileged, "_routes_using_tun", return_value=[]),
        ):
            with self.assertRaises(program_privileged.ProgramHelperError):
                program_privileged._require_disconnected()

    def test_logged_out_cli_is_rejected_when_cli_process_exists(self):
        with (
            mock.patch.object(program_privileged, "_cli_status_as_requesting_user", return_value=(1, "You are not logged in")),
            mock.patch.object(program_privileged, "_active_cli_processes", return_value=["1234"]),
            mock.patch.object(program_privileged, "_tun_interfaces", return_value=[]),
            mock.patch.object(program_privileged, "_routes_using_tun", return_value=[]),
        ):
            with self.assertRaises(program_privileged.ProgramHelperError):
                program_privileged._require_disconnected()

    def test_logged_out_cli_is_rejected_when_tun_route_exists(self):
        with (
            mock.patch.object(program_privileged, "_cli_status_as_requesting_user", return_value=(1, "You are not logged in")),
            mock.patch.object(program_privileged, "_active_cli_processes", return_value=[]),
            mock.patch.object(program_privileged, "_tun_interfaces", return_value=[]),
            mock.patch.object(program_privileged, "_routes_using_tun", return_value=["tun0"]),
        ):
            with self.assertRaises(program_privileged.ProgramHelperError):
                program_privileged._require_disconnected()

    def test_update_and_restore_fail_closed_if_status_is_unknown(self):
        with mock.patch.object(program_privileged, "_cli_status_as_requesting_user", return_value=(1, "status timeout")):
            with self.assertRaises(program_privileged.ProgramHelperError):
                program_privileged._require_disconnected()

    def test_update_and_restore_refuse_connected_vpn(self):
        with mock.patch.object(program_privileged, "_cli_status_as_requesting_user", return_value=(0, "Connected to TALLINN in TUN mode")):
            with self.assertRaises(program_privileged.ProgramHelperError):
                program_privileged._require_disconnected()

    def test_disconnected_state_is_accepted(self):
        with mock.patch.object(program_privileged, "_cli_status_as_requesting_user", return_value=(0, "Disconnected")):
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
