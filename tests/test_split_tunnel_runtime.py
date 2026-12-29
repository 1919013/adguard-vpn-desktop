"""Tests for CLI configuration parsing and VPN status monitoring."""
import unittest
import threading

from services.split_tunnel_runtime import read_cli_split_tunnel_config, SplitTunnelRuntimeError
from services.vpn_status_watcher import VPNStatusWatcher


class SplitTunnelRuntimeTests(unittest.TestCase):
    def test_accepts_explicit_tun_script_and_system_dns(self):
        output = (
            "VPN mode: TUN\n"
            "VPN tunnel routing mode: SCRIPT\n"
            "Change system DNS: on\n"
        )
        result = read_cli_split_tunnel_config(lambda args, timeout=12: (0, output))
        self.assertEqual(result["routing_mode"], "SCRIPT")
        self.assertTrue(result["change_system_dns"])

    def test_accepts_common_cli_key_variants_and_boolean_values(self):
        output = (
            "Mode = TUN\n"
            "Routing mode = SCRIPT\n"
            "Change system DNS = enabled\n"
        )
        result = read_cli_split_tunnel_config(lambda args, timeout=12: (0, output))
        self.assertEqual(result["vpn_mode"], "TUN")
        self.assertEqual(result["routing_mode"], "SCRIPT")
        self.assertTrue(result["change_system_dns"])

    def test_accepts_json_configuration(self):
        output = (
            '{"vpn_mode":"TUN","vpn_tunnel_routing_mode":"SCRIPT",'
            '"change_system_dns":true}'
        )
        result = read_cli_split_tunnel_config(lambda args, timeout=12: (0, output))
        self.assertEqual(result["routing_mode"], "SCRIPT")
        self.assertTrue(result["change_system_dns"])

    def test_accepts_json_like_uppercase_boolean_tokens(self):
        output = (
            '{"VPN_MODE":"TUN","VPN_TUNNEL_ROUTING_MODE":"SCRIPT",'
            '"CHANGE_SYSTEM_DNS":TRUE}'
        )
        result = read_cli_split_tunnel_config(lambda args, timeout=12: (0, output))
        self.assertEqual(result["vpn_mode"], "TUN")
        self.assertEqual(result["routing_mode"], "SCRIPT")
        self.assertTrue(result["change_system_dns"])

    def test_json_false_boolean_is_reported_as_disabled_dns(self):
        output = (
            '{"vpn_mode":"TUN","vpn_tunnel_routing_mode":"SCRIPT",'
            '"change_system_dns":false}'
        )
        with self.assertRaises(SplitTunnelRuntimeError) as raised:
            read_cli_split_tunnel_config(lambda args, timeout=12: (0, output))
        self.assertIn("Change system DNS выключен", str(raised.exception))

    def test_reports_each_missing_prerequisite_separately(self):
        cases = [
            ("VPN mode: SOCKS\nVPN tunnel routing mode: SCRIPT\nChange system DNS: on", "режим TUN"),
            ("VPN mode: TUN\nVPN tunnel routing mode: AUTO\nChange system DNS: on", "выборочной маршрутизации приложений требуется SCRIPT"),
            ("VPN mode: TUN\nVPN tunnel routing mode: SCRIPT\nChange system DNS: off", "Change system DNS выключен"),
            ("VPN mode: TUN\nVPN tunnel routing mode: SCRIPT", "не удалось определить значение Change system DNS"),
        ]
        for output, expected in cases:
            with self.subTest(output=output):
                with self.assertRaises(SplitTunnelRuntimeError) as raised:
                    read_cli_split_tunnel_config(lambda args, timeout=12: (0, output))
                self.assertIn(expected, str(raised.exception))

    def test_refuses_auto_routing(self):
        output = (
            "VPN mode: TUN\n"
            "VPN tunnel routing mode: AUTO\n"
            "Change system DNS: on\n"
        )
        with self.assertRaises(SplitTunnelRuntimeError):
            read_cli_split_tunnel_config(lambda args, timeout=12: (0, output))

    def test_refuses_unknown_configuration_format(self):
        with self.assertRaises(SplitTunnelRuntimeError):
            read_cli_split_tunnel_config(lambda args, timeout=12: (0, "connected"))

    def test_dbus_activatable_app_uses_direct_exec_preflight_not_activation_block(self):
        from types import SimpleNamespace
        from unittest import mock
        from services.split_tunnel_runtime import SplitTunnelRuntime

        runtime = SplitTunnelRuntime.__new__(SplitTunnelRuntime)
        runtime._sessions = {}
        runtime._sessions_lock = threading.Lock()
        runtime._already_running = mock.Mock(return_value=False)
        runtime.runner = mock.Mock(return_value=(1, "controlled test failure"))
        app = SimpleNamespace(
            desktop_id="org.telegram.desktop",
            dbus_activatable=True,
        )
        with self.assertRaises(SplitTunnelRuntimeError) as raised:
            runtime.launch(app)
        self.assertIn("Не удалось прочитать конфигурацию AdGuard VPN CLI", str(raised.exception))
        runtime._already_running.assert_called_once_with(app)
        runtime.runner.assert_called_once()
        self.assertEqual(runtime._sessions, {})

    def test_existing_instance_detected_when_desktop_exec_is_symlink(self):
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace
        from services.split_tunnel_runtime import SplitTunnelRuntime

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            real_binary = root / "opt/telegram/Telegram"
            alias = root / "bin/telegram-desktop"
            real_binary.parent.mkdir(parents=True)
            alias.parent.mkdir(parents=True)
            real_binary.write_text("#!/bin/sh\n", encoding="utf-8")
            alias.symlink_to(real_binary)
            proc = root / "proc/987654"
            proc.mkdir(parents=True)
            (proc / "cmdline").write_bytes(
                (str(real_binary) + "\0--workdir\0").encode("utf-8")
            )
            (proc / "comm").write_text("Telegram\n", encoding="utf-8")
            (proc / "exe").symlink_to(real_binary)

            app = SimpleNamespace(
                exec_argv=(str(alias), "--"),
                desktop_id="org.telegram.desktop",
                flatpak=False,
                name="Telegram",
            )
            self.assertTrue(SplitTunnelRuntime._already_running(
                app, proc_root=root / "proc"
            ))

    def test_existing_instance_check_still_allows_closed_app(self):
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace
        from services.split_tunnel_runtime import SplitTunnelRuntime

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            binary = root / "bin/example-app"
            binary.parent.mkdir()
            binary.write_text("#!/bin/sh\n", encoding="utf-8")
            app = SimpleNamespace(
                exec_argv=(str(binary),),
                desktop_id="org.example.App.desktop",
                flatpak=False,
                name="Example App",
            )
            empty_proc = root / "empty-proc"
            empty_proc.mkdir()
            self.assertFalse(SplitTunnelRuntime._already_running(
                app, proc_root=empty_proc
            ))

    def test_existing_instance_detected_when_exec_uses_env_wrapper(self):
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace
        from services.split_tunnel_runtime import SplitTunnelRuntime

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            binary = root / "opt/example/Example"
            binary.parent.mkdir(parents=True)
            binary.write_text("#!/bin/sh\\n", encoding="utf-8")
            proc = root / "proc/987655"
            proc.mkdir(parents=True)
            (proc / "cmdline").write_bytes(
                (str(binary) + "\\0--profile\\0").encode("utf-8")
            )
            (proc / "comm").write_text("Example\\n", encoding="utf-8")
            (proc / "exe").symlink_to(binary)

            app = SimpleNamespace(
                exec_argv=("/usr/bin/env", "EXAMPLE_MODE=desktop", str(binary)),
                desktop_id="org.example.App.desktop",
                flatpak=False,
                name="Example",
            )
            self.assertTrue(SplitTunnelRuntime._already_running(
                app, proc_root=root / "proc"
            ))

    def test_unsupported_shell_wrapper_is_rejected_fail_closed(self):
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace
        from services.split_tunnel_runtime import SplitTunnelRuntime, SplitTunnelRuntimeError

        with tempfile.TemporaryDirectory() as tmp:
            proc = Path(tmp) / "proc"
            proc.mkdir()
            app = SimpleNamespace(
                exec_argv=("sh", "-c", "example-app"),
                desktop_id="org.example.App.desktop",
                flatpak=False,
                name="Example",
            )
            with self.assertRaisesRegex(SplitTunnelRuntimeError, "wrapper или интерпретатор"):
                SplitTunnelRuntime._already_running(app, proc_root=proc)

    def test_dns_health_failure_cancels_protected_launch(self):
        watcher = VPNStatusWatcher(
            runner=lambda args, timeout=8: (0, "Connected to Riga running on tun0"),
            interval=0.2,
        )
        watch = watcher.start("tun0", health_check=lambda: False)
        self.assertTrue(watch.cancel_event.is_set())
        watch.stop()

    def test_status_parser_requires_connected_tun_interface(self):
        parser = VPNStatusWatcher._active_interface
        self.assertEqual(parser(0, "Connected to Riga running on tun0"), "tun0")
        self.assertIsNone(parser(0, "Disconnected"))
        self.assertIsNone(parser(1, "Connected to Riga running on tun0"))

    def test_stop_routing_waits_for_confirmation_without_process_action(self):
        from services.split_tunnel_runtime import SplitTunnelRuntime
        runtime = SplitTunnelRuntime.__new__(SplitTunnelRuntime)
        request = threading.Event()
        completed = threading.Event()
        error = []
        other_request = threading.Event()
        other_completed = threading.Event()
        runtime._sessions = {
            "org.example.App.desktop": {
                "stop_request": request,
                "stopped_event": completed,
                "stop_error": error,
            },
            "org.example.Other.desktop": {
                "stop_request": other_request,
                "stopped_event": other_completed,
                "stop_error": [],
            },
        }
        runtime._sessions_lock = threading.Lock()

        def helper():
            self.assertTrue(request.wait(1))
            completed.set()

        worker = threading.Thread(target=helper)
        worker.start()
        self.assertTrue(runtime.stop_routing("org.example.App.desktop", timeout=1))
        worker.join(timeout=1)
        self.assertFalse(worker.is_alive())
        self.assertFalse(other_request.is_set())
        self.assertFalse(other_completed.is_set())


if __name__ == "__main__":
    unittest.main()
