"""Tests for safe, explicit routing-mode and route-script controls."""
import os
import tempfile
import unittest
from pathlib import Path

from services.cli_settings import (
    CLISettingsError,
    RoutingModeController,
    route_script_status,
    prepare_selected_app_route_script,
    restore_original_route_script,
)


class FakeCLI:
    def __init__(self, mode="AUTO", dns=True, vpn="TUN", connected=False):
        self.mode, self.dns, self.vpn = mode, dns, vpn
        self.connected = connected
        self.calls = []

    def __call__(self, args, timeout=12):
        self.calls.append(list(args))
        if args == ["config", "show"]:
            return 0, (
                f"VPN mode: {self.vpn}\n"
                f"VPN tunnel routing mode: {self.mode}\n"
                f"Change system DNS: {'on' if self.dns else 'off'}"
            )
        if args == ["status"]:
            return 0, "Connected to STOCKHOLM in TUN mode running on tun0" if self.connected else "Disconnected"
        if args == ["disconnect"]:
            self.connected = False
            return 0, "Disconnected"
        if args[:2] == ["config", "set-change-system-dns"]:
            self.dns = args[2] == "on"
            return 0, "OK"
        if args[:2] == ["config", "set-tun-routing-mode"]:
            self.mode = args[2]
            return 0, "OK"
        return 2, "unsupported"


class FakeDNSStatus:
    def __init__(self, state=None):
        self.state = {"active": False} if state is None else state

    def status(self):
        return self.state

    def restore(self):
        self.state = {"active": False}
        return {"restored": True}


class RoutingModeControllerTests(unittest.TestCase):
    def make_script(self, home):
        path = home / ".local/share/adguardvpn-cli/setup_routes.sh"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("#!/bin/sh\n\nip route add 0.0.0.0/1 dev $1\nip route add 128.0.0.0/1 dev $1\nip -6 route add 2000::/3 dev $1 || true\n", encoding="utf-8")
        path.chmod(0o700)
        return path

    def test_prepare_selected_app_script_backs_up_stock_template_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            path = home / ".local/share/adguardvpn-cli/setup_routes.sh"
            path.parent.mkdir(parents=True, exist_ok=True)
            stock = (
                "#!/bin/sh\n\nip route add 0.0.0.0/1 dev $1\n"
                "ip route add 128.0.0.0/1 dev $1\n"
                "ip -6 route add 2000::/3 dev $1 || true\n"
            )
            path.write_text(stock, encoding="utf-8")
            path.chmod(0o664)

            result = prepare_selected_app_route_script(home)
            backup = Path(result["backup_path"])
            self.assertTrue(result["ready"])
            self.assertTrue(result["adapted_for_selected_apps"])
            self.assertEqual(backup.read_text(encoding="utf-8"), stock)
            self.assertEqual(backup.stat().st_mode & 0o777, 0o600)
            self.assertEqual(path.stat().st_mode & 0o777, 0o755)
            self.assertIn("selected-app-only routing", path.read_text(encoding="utf-8"))
            self.assertEqual(path.read_text(encoding="utf-8").splitlines()[-1], "exit 0")

            second = prepare_selected_app_route_script(home)
            self.assertTrue(second["ready"])
            self.assertEqual(backup.read_text(encoding="utf-8"), stock)

    def test_prepare_selected_app_script_refuses_custom_script_without_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            path = home / ".local/share/adguardvpn-cli/setup_routes.sh"
            path.parent.mkdir(parents=True, exist_ok=True)
            custom = "#!/bin/sh\nip route add 10.0.0.0/8 dev $1\n"
            path.write_text(custom, encoding="utf-8")
            path.chmod(0o755)
            with self.assertRaises(CLISettingsError):
                prepare_selected_app_route_script(home)
            self.assertEqual(path.read_text(encoding="utf-8"), custom)
            self.assertFalse(path.with_name(path.name + ".adguard-vpn-desktop.bak").exists())

    def test_prepare_selected_app_script_refuses_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            path = home / ".local/share/adguardvpn-cli/setup_routes.sh"
            path.parent.mkdir(parents=True, exist_ok=True)
            target = path.parent / "target.sh"
            target.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            path.symlink_to(target)
            with self.assertRaises((CLISettingsError, OSError)):
                prepare_selected_app_route_script(home)
            self.assertTrue(path.is_symlink())
            self.assertEqual(target.read_text(encoding="utf-8"), "#!/bin/sh\nexit 0\n")

    def test_reads_current_mode_and_script_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            self.make_script(home)
            cli = FakeCLI()
            data = RoutingModeController(cli, home=home, dns_client=FakeDNSStatus()).status()
            self.assertEqual(data["routing_mode"], "AUTO")
            self.assertTrue(data["route_script"]["ready"])
            self.assertFalse(data["temporary_dns_active"])

    def test_prepare_script_mode_runs_disconnect_dns_on_create_and_script_in_one_flow(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            (home / ".local/share/adguardvpn-cli").mkdir(parents=True)
            cli = FakeCLI(mode="AUTO", dns=False, vpn="TUN", connected=True)
            dns = FakeDNSStatus()
            def runner(args, timeout=12):
                if args == ["config", "create-route-script"]:
                    cli.calls.append(list(args))
                    path = home / ".local/share/adguardvpn-cli/setup_routes.sh"
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text("#!/bin/sh\n\nip route add 0.0.0.0/1 dev $1\nip route add 128.0.0.0/1 dev $1\nip -6 route add 2000::/3 dev $1 || true\n", encoding="utf-8")
                    path.chmod(0o700)
                    return 0, "created"
                return cli(args, timeout=timeout)
            controller = RoutingModeController(runner, home=home, dns_client=dns)
            result = controller.prepare_script_mode()
            self.assertEqual(result["routing_mode"], "SCRIPT")
            self.assertFalse(cli.connected)
            self.assertTrue(cli.dns)
            self.assertTrue(result["preparation"]["disconnected_vpn"])
            self.assertTrue(result["preparation"]["created_route_script"])
            self.assertTrue(result["preparation"]["enabled_change_system_dns"])
            self.assertTrue(result["preparation"]["adapted_route_script"])
            self.assertTrue(Path(result["preparation"]["route_script_backup"]).is_file())
            self.assertIn("selected-app-only routing", (home / ".local/share/adguardvpn-cli/setup_routes.sh").read_text())
            self.assertLess(cli.calls.index(["disconnect"]), cli.calls.index(["config", "set-change-system-dns", "on"]))
            self.assertLess(cli.calls.index(["config", "set-change-system-dns", "on"]), cli.calls.index(["config", "set-tun-routing-mode", "SCRIPT"]))

    def test_prepare_script_mode_restores_wrapper_dns_automatically(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            cli = FakeCLI(dns=True)
            self.make_script(home)
            dns = FakeDNSStatus({"active": True})
            controller = RoutingModeController(cli, home=home, dns_client=dns)
            result = controller.prepare_script_mode()
            self.assertEqual(result["routing_mode"], "SCRIPT")
            self.assertFalse(dns.state["active"])
            self.assertTrue(cli.dns)
    def test_prepare_script_mode_does_not_change_anything_when_vpn_mode_is_socks(self):
        with tempfile.TemporaryDirectory() as tmp:
            cli = FakeCLI(vpn="SOCKS", connected=True, dns=False)
            controller = RoutingModeController(cli, home=Path(tmp), dns_client=FakeDNSStatus())
            with self.assertRaises(CLISettingsError):
                controller.prepare_script_mode()
            self.assertTrue(cli.connected)
            self.assertFalse(cli.dns)
            self.assertNotIn(["disconnect"], cli.calls)

    def test_prepare_script_mode_refuses_unknown_wrapper_dns_before_disconnect(self):
        with tempfile.TemporaryDirectory() as tmp:
            for state in ({},):
                cli = FakeCLI(connected=True, dns=False)
                controller = RoutingModeController(cli, home=Path(tmp), dns_client=FakeDNSStatus(state))
                with self.subTest(state=state):
                    with self.assertRaises(CLISettingsError):
                        controller.prepare_script_mode()
                    self.assertTrue(cli.connected)
                    self.assertNotIn(["disconnect"], cli.calls)
    def test_switches_to_script_only_after_prerequisite_checks_and_readback(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            self.make_script(home)
            cli = FakeCLI()
            result = RoutingModeController(cli, home=home, dns_client=FakeDNSStatus()).set_mode("SCRIPT")
            self.assertEqual(result["routing_mode"], "SCRIPT")
            self.assertIn(["config", "set-tun-routing-mode", "SCRIPT"], cli.calls)

    def test_create_route_script_refuses_group_writable_cli_data_dir_without_mutation(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            data_dir = home / ".local/share/adguardvpn-cli"
            data_dir.mkdir(parents=True)
            data_dir.chmod(0o775)
            before_mode = data_dir.stat().st_mode & 0o777
            calls = []

            def runner(args, timeout=12):
                calls.append(list(args))
                return 0, "must not be called"

            with self.assertRaisesRegex(CLISettingsError, "группе или остальным разрешена запись"):
                RoutingModeController(
                    runner, home=home, dns_client=FakeDNSStatus()
                ).create_route_script()

            self.assertEqual(calls, [])
            self.assertEqual(data_dir.stat().st_mode & 0o777, before_mode)
            self.assertFalse((data_dir / "setup_routes.sh").exists())

    def test_route_script_status_reports_unsafe_directory_without_mutation(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            data_dir = home / ".local/share/adguardvpn-cli"
            data_dir.mkdir(parents=True)
            path = data_dir / "setup_routes.sh"
            path.write_text("#!/bin/sh\\nexit 0\\n", encoding="utf-8")
            path.chmod(0o700)
            data_dir.chmod(0o775)
            before = (data_dir.stat().st_mode & 0o777, path.read_bytes(),
                      path.stat().st_mode & 0o777)

            result = route_script_status(home)

            self.assertFalse(result["ready"])
            self.assertIn("права", result["reason"])
            self.assertEqual(
                (data_dir.stat().st_mode & 0o777, path.read_bytes(),
                 path.stat().st_mode & 0o777),
                before,
            )

    def test_create_route_script_uses_official_cli_command_and_checks_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            (home / ".local/share/adguardvpn-cli").mkdir(parents=True)
            cli = FakeCLI()
            def runner(args, timeout=12):
                cli.calls.append(list(args))
                if args == ["config", "create-route-script"]:
                    path = home / ".local/share/adguardvpn-cli/setup_routes.sh"
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text("#!/bin/sh\n\nip route add 0.0.0.0/1 dev $1\nip route add 128.0.0.0/1 dev $1\nip -6 route add 2000::/3 dev $1 || true\n", encoding="utf-8")
                    path.chmod(0o700)
                    return 0, "Route script created"
                return cli(args, timeout=timeout)
            controller = RoutingModeController(runner, home=home, dns_client=FakeDNSStatus())
            result = controller.create_route_script()
            self.assertTrue(result["ready"])
            self.assertEqual(
                cli.calls, [["config", "create-route-script"]]
            )
            self.assertTrue(Path(result["path"]).stat().st_mode & 0o100)

    def test_timeout_after_file_creation_never_changes_permissions_or_content(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            calls = []
            path = home / ".local/share/adguardvpn-cli/setup_routes.sh"
            path.parent.mkdir(parents=True, exist_ok=True)

            def runner(args, timeout=12):
                calls.append(list(args))
                if args == ["config", "create-route-script"]:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(
                        "#!/bin/sh\n\nip route add 0.0.0.0/1 dev $1\n"
                        "ip route add 128.0.0.0/1 dev $1\n"
                        "ip -6 route add 2000::/3 dev $1 || true\n",
                        encoding="utf-8",
                    )
                    path.chmod(0o664)
                    return 124, "Команда выполняется слишком долго."
                return 2, "unexpected"

            before = (
                "#!/bin/sh\n\nip route add 0.0.0.0/1 dev $1\n"
                "ip route add 128.0.0.0/1 dev $1\n"
                "ip -6 route add 2000::/3 dev $1 || true\n"
            )
            with self.assertRaisesRegex(CLISettingsError, "оставлен без изменений"):
                RoutingModeController(
                    runner, home=home, dns_client=FakeDNSStatus()
                ).create_route_script()
            self.assertEqual(path.read_text(encoding="utf-8"), before)
            self.assertEqual(path.stat().st_mode & 0o777, 0o664)
            self.assertEqual(calls, [["config", "create-route-script"]])

    def test_timeout_without_file_does_not_retry_alternate_command(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            (home / ".local/share/adguardvpn-cli").mkdir(parents=True)
            calls = []

            def runner(args, timeout=12):
                calls.append(list(args))
                return 124, "timeout"

            with self.assertRaises(CLISettingsError):
                RoutingModeController(
                    runner, home=home, dns_client=FakeDNSStatus()
                ).create_route_script()
            self.assertEqual(calls, [["config", "create-route-script"]])

    def test_create_route_script_never_overwrites_existing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            path = self.make_script(home)
            before = path.read_text(encoding="utf-8")
            cli = FakeCLI()
            controller = RoutingModeController(cli, home=home, dns_client=FakeDNSStatus())
            with self.assertRaises(CLISettingsError):
                controller.create_route_script()
            self.assertEqual(path.read_text(encoding="utf-8"), before)
            self.assertNotIn(["config", "create-route-script"], cli.calls)

    def test_create_route_script_rejects_cli_success_without_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            (home / ".local/share/adguardvpn-cli").mkdir(parents=True)
            cli = FakeCLI()
            def runner(args, timeout=12):
                cli.calls.append(list(args))
                if args == ["config", "create-route-script"]:
                    return 0, "OK"
                return cli(args, timeout=timeout)
            controller = RoutingModeController(runner, home=home, dns_client=FakeDNSStatus())
            with self.assertRaises(CLISettingsError):
                controller.create_route_script()
            self.assertNotIn(["config", "set-tun-routing-mode", "SCRIPT"], cli.calls)

    def test_refuses_script_without_existing_route_script(self):
        with tempfile.TemporaryDirectory() as tmp:
            cli = FakeCLI()
            with self.assertRaises(CLISettingsError):
                RoutingModeController(cli, home=Path(tmp), dns_client=FakeDNSStatus()).set_mode("SCRIPT")
            self.assertNotIn(["config", "set-tun-routing-mode", "SCRIPT"], cli.calls)

    def test_refuses_script_when_dns_off_or_vpn_mode_not_tun(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            self.make_script(home)
            with self.assertRaises(CLISettingsError):
                RoutingModeController(FakeCLI(dns=False), home=home, dns_client=FakeDNSStatus()).set_mode("SCRIPT")
            with self.assertRaises(CLISettingsError):
                RoutingModeController(FakeCLI(vpn="SOCKS"), home=home, dns_client=FakeDNSStatus()).set_mode("SCRIPT")

    def test_refuses_script_when_wrapper_temporary_dns_is_active_or_unknown(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            self.make_script(home)
            for state in ({"active": True}, {}):
                cli = FakeCLI()
                controller = RoutingModeController(
                    cli, home=home, dns_client=FakeDNSStatus(state)
                )
                with self.subTest(state=state):
                    with self.assertRaises(CLISettingsError):
                        controller.set_mode("SCRIPT")
                    self.assertNotIn(["config", "set-tun-routing-mode", "SCRIPT"], cli.calls)

    def test_refuses_mode_change_while_vpn_connected(self):
        cli = FakeCLI(connected=True)
        with self.assertRaises(CLISettingsError):
            RoutingModeController(cli, dns_client=FakeDNSStatus()).set_mode("SCRIPT")
        self.assertNotIn(["config", "set-tun-routing-mode", "SCRIPT"], cli.calls)

    def test_prepare_auto_mode_disconnects_before_switching_back_to_system_wide_routing(self):
        cli = FakeCLI(mode="SCRIPT", connected=True)
        result = RoutingModeController(cli, dns_client=FakeDNSStatus()).prepare_auto_mode()
        self.assertEqual(result["routing_mode"], "AUTO")
        self.assertFalse(cli.connected)
        self.assertTrue(result["preparation"]["disconnected_vpn"])
        self.assertLess(cli.calls.index(["disconnect"]), cli.calls.index(["config", "set-tun-routing-mode", "AUTO"]))
    def test_auto_transition_is_also_verified_and_requires_disconnect(self):
        cli = FakeCLI(mode="SCRIPT")
        result = RoutingModeController(cli, dns_client=FakeDNSStatus()).set_mode("AUTO")
        self.assertEqual(result["routing_mode"], "AUTO")

    def test_rejects_missing_or_ambiguous_cli_config(self):
        def runner(args, timeout=12):
            return 0, "connected"
        with self.assertRaises(CLISettingsError):
            RoutingModeController(runner).status()

    def test_route_script_shell_syntax_must_be_valid(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            path = home / ".local/share/adguardvpn-cli/setup_routes.sh"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("#!/bin/sh\nif then\n", encoding="utf-8")
            path.chmod(0o700)
            self.assertFalse(route_script_status(home)["ready"])

    def test_route_script_must_be_regular_executable_nonempty_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            path = home / ".local/share/adguardvpn-cli/setup_routes.sh"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("", encoding="utf-8")
            path.chmod(0o700)
            self.assertFalse(route_script_status(home)["ready"])
            path.write_text("#!/bin/sh\n", encoding="utf-8")
            path.chmod(0o600)
            self.assertFalse(route_script_status(home)["ready"])


    def test_route_script_status_rejects_symlink_without_following_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            parent = home / ".local/share/adguardvpn-cli"
            parent.mkdir(parents=True)
            target = parent / "target.sh"
            target.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            target.chmod(0o700)
            path = parent / "setup_routes.sh"
            path.symlink_to(target)
            result = route_script_status(home)
            self.assertFalse(result["ready"])
            self.assertIn("безопасно прочитать", result["reason"])
            self.assertTrue(path.is_symlink())
            self.assertEqual(target.read_text(encoding="utf-8"), "#!/bin/sh\nexit 0\n")

    def test_route_script_status_rejects_fifo_without_blocking(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            parent = home / ".local/share/adguardvpn-cli"
            parent.mkdir(parents=True)
            path = parent / "setup_routes.sh"
            os.mkfifo(path)
            result = route_script_status(home)
            self.assertFalse(result["ready"])
            self.assertIn("обычным файлом", result["reason"])


    def test_restore_original_route_script_restores_exact_mode_and_content(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            path = home / ".local/share/adguardvpn-cli/setup_routes.sh"
            path.parent.mkdir(parents=True, exist_ok=True)
            stock = (
                "#!/bin/sh\n\nip route add 0.0.0.0/1 dev $1\n"
                "ip route add 128.0.0.0/1 dev $1\n"
                "ip -6 route add 2000::/3 dev $1 || true\n"
            )
            path.write_text(stock, encoding="utf-8")
            path.chmod(0o640)
            prepared = prepare_selected_app_route_script(home)
            self.assertTrue(prepared["restore_available"])
            self.assertEqual(prepared["original_mode"], 0o640)
            result = restore_original_route_script(home)
            self.assertTrue(result["restored"])
            self.assertEqual(result["original_mode"], 0o640)
            self.assertEqual(path.read_text(encoding="utf-8"), stock)
            self.assertEqual(path.stat().st_mode & 0o777, 0o640)

    def test_restore_refuses_legacy_backup_without_original_mode_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            path = home / ".local/share/adguardvpn-cli/setup_routes.sh"
            path.parent.mkdir(parents=True, exist_ok=True)
            stock = (
                "#!/bin/sh\n\nip route add 0.0.0.0/1 dev $1\n"
                "ip route add 128.0.0.0/1 dev $1\n"
                "ip -6 route add 2000::/3 dev $1 || true\n"
            )
            path.write_text("#!/bin/sh\n# Managed by ADGuard VPN Desktop: selected-app-only routing.\n# Keep the main routing table direct; cgroup policy routes selected apps.\nexit 0\n", encoding="utf-8")
            path.chmod(0o755)
            backup = path.with_name(path.name + ".adguard-vpn-desktop.bak")
            backup.write_text(stock, encoding="utf-8")
            backup.chmod(0o600)
            before = path.read_bytes()
            with self.assertRaisesRegex(CLISettingsError, "метаданные"):
                restore_original_route_script(home)
            self.assertEqual(path.read_bytes(), before)

    def test_restore_refuses_tampered_backup_metadata_without_mutating_script(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            path = home / ".local/share/adguardvpn-cli/setup_routes.sh"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                "#!/bin/sh\n\nip route add 0.0.0.0/1 dev $1\n"
                "ip route add 128.0.0.0/1 dev $1\n"
                "ip -6 route add 2000::/3 dev $1 || true\n",
                encoding="utf-8",
            )
            path.chmod(0o700)
            prepare_selected_app_route_script(home)
            metadata_path = path.with_name(path.name + ".adguard-vpn-desktop.bak.json")
            metadata = __import__("json").loads(metadata_path.read_text(encoding="utf-8"))
            metadata["original_mode"] = 0o7777
            metadata_path.write_text(__import__("json").dumps(metadata), encoding="utf-8")
            metadata_path.chmod(0o600)
            before = path.read_bytes()
            with self.assertRaises(CLISettingsError):
                restore_original_route_script(home)
            self.assertEqual(path.read_bytes(), before)

    def test_controller_restores_script_only_after_switching_to_auto_and_disconnect(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            path = home / ".local/share/adguardvpn-cli/setup_routes.sh"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                "#!/bin/sh\n\nip route add 0.0.0.0/1 dev $1\n"
                "ip route add 128.0.0.0/1 dev $1\n"
                "ip -6 route add 2000::/3 dev $1 || true\n",
                encoding="utf-8",
            )
            path.chmod(0o700)
            prepare_selected_app_route_script(home)
            cli = FakeCLI(mode="SCRIPT", connected=True)
            result = RoutingModeController(cli, home=home, dns_client=FakeDNSStatus()).restore_route_script()
            self.assertTrue(result["restored"])
            self.assertEqual(result["routing_mode"], "AUTO")
            self.assertFalse(cli.connected)
            self.assertEqual(path.read_text(encoding="utf-8").splitlines()[0], "#!/bin/sh")
            self.assertLess(cli.calls.index(["disconnect"]), cli.calls.index(["config", "set-tun-routing-mode", "AUTO"]))



if __name__ == "__main__":
    unittest.main()
