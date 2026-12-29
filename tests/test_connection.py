"""VPN connection tests; use mocks and never require a live VPN in unit tests."""
import subprocess
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import commands


class FakeProcess:
    def __init__(self, returncode=None):
        self.returncode = returncode
        self.terminated = False

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        if self.returncode is None:
            raise subprocess.TimeoutExpired("fake-cli", timeout)
        return self.returncode


class VPNConnectLauncherTests(unittest.TestCase):
    def test_short_cli_commands_also_receive_desktop_askpass(self):
        completed = mock.Mock(returncode=0, stdout="Disconnected")
        with mock.patch.object(commands.subprocess, "run", return_value=completed) as run:
            result = commands.run_cli(["status"])
        self.assertEqual(result, (0, "Disconnected"))
        kwargs = run.call_args.kwargs
        self.assertIs(kwargs["stdin"], subprocess.DEVNULL)
        self.assertEqual(kwargs["env"]["SUDO_ASKPASS"], commands.ASKPASS_HELPER)


    def tearDown(self):
        commands._CONNECT_PROCESS = None

    def test_connect_uses_detached_process_without_inherited_pipes(self):
        fake = FakeProcess()
        log_mode = None
        with tempfile.TemporaryDirectory() as temp:
            log_path = Path(temp) / "connect.log"
            with (
                mock.patch.object(commands, "_CONNECT_LOG", log_path),
                mock.patch.object(commands, "_CONNECT_PROCESS", None),
                mock.patch.object(commands.subprocess, "Popen", return_value=fake) as popen,
            ):
                statuses = iter([
                    (0, "Disconnected"),
                    (0, "Connected to RIGA in TUN mode, running on tun0"),
                ])
                result = commands.launch_cli_connect(
                    ["connect", "-y", "-l", "RIGA"],
                    cli_path="/opt/adguardvpn_cli/adguardvpn-cli",
                    status_runner=lambda args, timeout=8: next(statuses),
                    timeout=1,
                    poll_interval=0.001,
                )
            log_mode = stat.S_IMODE(log_path.stat().st_mode)
        self.assertEqual(result[0], 0)
        kwargs = popen.call_args.kwargs
        self.assertIs(kwargs["stdin"], subprocess.DEVNULL)
        self.assertIs(kwargs["stderr"], subprocess.STDOUT)
        self.assertIsNot(kwargs["stdout"], subprocess.PIPE)
        self.assertTrue(kwargs["start_new_session"])
        self.assertTrue(kwargs["close_fds"])
        self.assertEqual(kwargs["env"]["SUDO_ASKPASS"], commands.ASKPASS_HELPER)
        self.assertEqual(log_mode, 0o600)
        self.assertEqual(
            popen.call_args.args[0],
            ["/opt/adguardvpn_cli/adguardvpn-cli", "connect", "-y", "-l", "RIGA"],
        )

    def test_unknown_status_prevents_new_connect_launch(self):
        with (
            mock.patch.object(commands, "_CONNECT_PROCESS", None),
            mock.patch.object(commands.subprocess, "Popen") as popen,
        ):
            result = commands.launch_cli_connect(
                ["connect", "-y"],
                status_runner=lambda args, timeout=8: (124, "status timeout"),
            )
        self.assertEqual(result[0], 124)
        self.assertIn("не запущен", result[1])
        popen.assert_not_called()

    def test_unrecognized_successful_status_prevents_new_connect_launch(self):
        with (
            mock.patch.object(commands, "_CONNECT_PROCESS", None),
            mock.patch.object(commands.subprocess, "Popen") as popen,
        ):
            result = commands.launch_cli_connect(
                ["connect", "-y"],
                status_runner=lambda args, timeout=8: (0, "VPN active, but status unavailable"),
            )
        self.assertEqual(result[0], 1)
        self.assertIn("неизвестное состояние", result[1])
        popen.assert_not_called()
    def test_logged_out_status_is_not_treated_as_disconnected_for_connect(self):
        with (
            mock.patch.object(commands, "_CONNECT_PROCESS", None),
            mock.patch.object(commands.subprocess, "Popen") as popen,
        ):
            result = commands.launch_cli_connect(
                ["connect", "-y"],
                status_runner=lambda args, timeout=8: (0, "You are not logged in"),
            )
        self.assertEqual(result[0], 1)
        self.assertIn("неизвестное состояние", result[1])
        popen.assert_not_called()
    def test_already_connected_does_not_launch_another_process(self):
        with (
            mock.patch.object(commands, "_CONNECT_PROCESS", None),
            mock.patch.object(commands.subprocess, "Popen") as popen,
        ):
            result = commands.launch_cli_connect(
                ["connect", "-y"],
                status_runner=lambda args, timeout=8: (
                    0, "Connected to AMSTERDAM in TUN mode, running on tun0"
                ),
            )
        self.assertEqual(result[0], 0)
        self.assertIn("уже подключён", result[1])
        popen.assert_not_called()

    def test_existing_unfinished_launch_blocks_duplicate_connect(self):
        running = FakeProcess()
        with (
            mock.patch.object(commands, "_CONNECT_PROCESS", running),
            mock.patch.object(commands.subprocess, "Popen") as popen,
        ):
            result = commands.launch_cli_connect(
                ["connect", "-y"],
                status_runner=lambda args, timeout=8: (0, "Disconnected"),
            )
        self.assertNotEqual(result[0], 0)
        self.assertIn("Предыдущий процесс", result[1])
        popen.assert_not_called()

    def test_timeout_does_not_kill_unconfirmed_background_process(self):
        running = FakeProcess()
        with tempfile.TemporaryDirectory() as temp:
            log_path = Path(temp) / "connect.log"
            with (
                mock.patch.object(commands, "_CONNECT_LOG", log_path),
                mock.patch.object(commands, "_CONNECT_PROCESS", None),
                mock.patch.object(commands.subprocess, "Popen", return_value=running),
            ):
                result = commands.launch_cli_connect(
                    ["connect", "-y"],
                    status_runner=lambda args, timeout=8: (0, "Disconnected"),
                    timeout=0.01,
                    poll_interval=0.001,
                )
        self.assertEqual(result[0], 124)
        self.assertIsNone(running.returncode)
        self.assertFalse(running.terminated)



class VPNSwitchLifecycleTests(unittest.TestCase):
    def test_switches_location_only_after_confirmed_disconnect(self):
        status = "Connected to \x1b[1mSTOCKHOLM\x1b[0m in \x1b[1mTUN\x1b[0m mode, running on \x1b[1mtun0\x1b[0m"
        with (
            mock.patch.object(commands, "disconnect_cli", return_value=(0, "VPN stopped")) as disconnect,
            mock.patch.object(
                commands, "launch_cli_connect",
                return_value=(0, "Connected to RIGA in TUN mode, running on tun0"),
            ) as launch,
        ):
            code, output = commands.connect_cli_location(
                ["connect", "-y", "-l", "Riga"], city="Riga",
                status_runner=lambda args, timeout=8: (0, status),
            )
        self.assertEqual(code, 0)
        self.assertIn("Переключение на выбранный сервер завершено", output)
        disconnect.assert_called_once()
        launch.assert_called_once()

    def test_switch_does_not_report_success_if_cli_connects_to_wrong_location(self):
        with (
            mock.patch.object(commands, "disconnect_cli", return_value=(0, "VPN stopped")),
            mock.patch.object(
                commands, "launch_cli_connect",
                return_value=(0, "Connected to STOCKHOLM in TUN mode, running on tun0"),
            ),
        ):
            code, output = commands.connect_cli_location(
                ["connect", "-y", "-l", "Riga"], city="Riga",
                status_runner=lambda args, timeout=8: (
                    0, "Connected to AMSTERDAM in TUN mode, running on tun0"
                ),
            )
        self.assertEqual(code, 1)
        self.assertIn("CLI подключил VPN к «STOCKHOLM»", output)
        self.assertIn("успех переключения не подтверждён", output)

    def test_same_location_does_not_disconnect_or_reconnect(self):
        with (
            mock.patch.object(commands, "disconnect_cli") as disconnect,
            mock.patch.object(commands, "launch_cli_connect") as launch,
        ):
            code, output = commands.connect_cli_location(
                ["connect", "-y", "-l", "Stockholm"], city="Stockholm",
                status_runner=lambda args, timeout=8: (
                    0, "Connected to STOCKHOLM in TUN mode, running on tun0"
                ),
            )
        self.assertEqual(code, 0)
        self.assertIn("уже подключён к выбранной локации", output)
        disconnect.assert_not_called()
        launch.assert_not_called()

    def test_switch_aborts_if_old_session_cannot_be_disconnected(self):
        with (
            mock.patch.object(commands, "disconnect_cli", return_value=(124, "disconnect timeout")),
            mock.patch.object(commands, "launch_cli_connect") as launch,
        ):
            code, output = commands.connect_cli_location(
                ["connect", "-y", "-l", "Riga"], city="Riga",
                status_runner=lambda args, timeout=8: (
                    0, "Connected to STOCKHOLM in TUN mode, running on tun0"
                ),
            )
        self.assertEqual(code, 124)
        self.assertIn("новое подключение не запускалось", output)
        launch.assert_not_called()

    def test_switch_does_not_overlap_a_still_running_previous_cli_process(self):
        previous = FakeProcess()
        commands._CONNECT_PROCESS = previous
        try:
            with (
                mock.patch.object(commands, "disconnect_cli", return_value=(0, "VPN stopped")),
                mock.patch.object(commands, "launch_cli_connect") as launch,
            ):
                code, output = commands.connect_cli_location(
                    ["connect", "-y", "-l", "Riga"], city="Riga",
                    status_runner=lambda args, timeout=8: (
                        0, "Connected to STOCKHOLM in TUN mode, running on tun0"
                    ),
                )
        finally:
            commands._CONNECT_PROCESS = None
        self.assertEqual(code, 124)
        self.assertIn("предыдущий процесс CLI ещё не завершился", output)
        launch.assert_not_called()

    def test_switch_refuses_unknown_initial_status(self):
        with (
            mock.patch.object(commands, "disconnect_cli") as disconnect,
            mock.patch.object(commands, "launch_cli_connect") as launch,
        ):
            code, output = commands.connect_cli_location(
                ["connect", "-y", "-l", "Riga"], city="Riga",
                status_runner=lambda args, timeout=8: (124, "status timeout"),
            )
        self.assertEqual(code, 124)
        self.assertIn("переключение отменено", output)
        disconnect.assert_not_called()
        launch.assert_not_called()


if __name__ == "__main__":
    unittest.main()

class ConnectLogSafetyTests(unittest.TestCase):
    def tearDown(self):
        commands._CONNECT_PROCESS = None

    def _attempt_connect(self, log_path):
        with (
            mock.patch.object(commands, "_CONNECT_LOG", log_path),
            mock.patch.object(commands, "_CONNECT_PROCESS", None),
            mock.patch.object(commands.subprocess, "Popen") as popen,
        ):
            result = commands.launch_cli_connect(
                ["connect", "-y"],
                status_runner=lambda args, timeout=8: (0, "Disconnected"),
                timeout=0.01,
                poll_interval=0.001,
            )
        return result, popen

    def test_existing_parent_permissions_are_never_changed(self):
        with tempfile.TemporaryDirectory() as temp:
            parent = Path(temp)
            parent.chmod(0o755)
            before = stat.S_IMODE(parent.stat().st_mode)
            result, popen = self._attempt_connect(parent / "vpn-connect.log")
            after = stat.S_IMODE(parent.stat().st_mode)
        self.assertNotEqual(result[0], 0)
        self.assertIn("права автоматически не изменялись", result[1])
        self.assertEqual(before, after)
        popen.assert_not_called()

    def test_existing_insecure_log_is_rejected_without_chmod_or_truncation(self):
        with tempfile.TemporaryDirectory() as temp:
            log_path = Path(temp) / "vpn-connect.log"
            log_path.write_text("support evidence", encoding="utf-8")
            log_path.chmod(0o644)
            before = stat.S_IMODE(log_path.stat().st_mode)
            result, popen = self._attempt_connect(log_path)
            after = stat.S_IMODE(log_path.stat().st_mode)
            contents = log_path.read_text(encoding="utf-8")
        self.assertNotEqual(result[0], 0)
        self.assertIn("права автоматически не изменялись", result[1])
        self.assertEqual(before, after)
        self.assertEqual(contents, "support evidence")
        popen.assert_not_called()

    def test_symlink_log_is_rejected_without_touching_target(self):
        with tempfile.TemporaryDirectory() as temp:
            parent = Path(temp)
            target = parent / "target.log"
            target.write_text("do not truncate", encoding="utf-8")
            log_path = parent / "vpn-connect.log"
            log_path.symlink_to(target)
            result, popen = self._attempt_connect(log_path)
            contents = target.read_text(encoding="utf-8")
        self.assertNotEqual(result[0], 0)
        self.assertEqual(contents, "do not truncate")
        popen.assert_not_called()

    def test_polkit_or_cli_cancellation_is_reported_as_failure(self):
        cancelled = FakeProcess(returncode=1)
        with tempfile.TemporaryDirectory() as temp:
            log_path = Path(temp) / "vpn-connect.log"
            with (
                mock.patch.object(commands, "_CONNECT_LOG", log_path),
                mock.patch.object(commands, "_CONNECT_PROCESS", None),
                mock.patch.object(commands.subprocess, "Popen", return_value=cancelled),
            ):
                statuses = iter([
                    (0, "Disconnected"),
                    (0, "Disconnected"),
                    (0, "Disconnected"),
                ])
                result = commands.launch_cli_connect(
                    ["connect", "-y"],
                    status_runner=lambda args, timeout=8: next(statuses),
                    timeout=0.01,
                    poll_interval=0.001,
                )
        self.assertNotEqual(result[0], 0)
        self.assertIn("не подтвердил подключение", result[1])

    def test_duplicate_operation_uses_documented_busy_code(self):
        with mock.patch.object(commands, "_VPN_OPERATION_LOCK") as lock:
            lock.acquire.return_value = False
            result = commands.launch_cli_connect(
                ["connect", "-y"],
                status_runner=lambda args, timeout=8: (0, "Disconnected"),
            )
        self.assertEqual(result[0], 1)
        self.assertIn("уже выполняется", result[1])




class VPNDisconnectLifecycleTests(unittest.TestCase):
    def tearDown(self):
        commands._CONNECT_PROCESS = None

    def test_polkit_cancellation_returns_without_full_polling_delay(self):
        runner = mock.Mock(side_effect=[
            (1, "Authentication was cancelled"),
            (0, "Connected to RIGA in TUN mode, running on tun0"),
        ])
        with mock.patch.object(commands.time, "sleep") as sleep:
            code, output = commands.disconnect_cli(runner=runner, timeout=1)
        self.assertEqual(code, 1)
        self.assertIn("VPN остаётся подключённым", output)
        sleep.assert_not_called()

    def test_already_disconnected_is_idempotent_even_if_disconnect_command_fails(self):
        runner = mock.Mock(side_effect=[
            (1, "Nothing to disconnect"),
            (0, "Disconnected"),
        ])
        code, output = commands.disconnect_cli(runner=runner, timeout=1)
        self.assertEqual(code, 0)
        self.assertIn("Disconnected", output)

