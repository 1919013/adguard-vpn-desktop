"""Safe command execution for the AdGuard VPN CLI."""
from __future__ import annotations

import os
import subprocess
import threading
import time
from pathlib import Path
from collections.abc import Sequence

CLI = "adguardvpn-cli"
ASKPASS_HELPER = "/usr/libexec/adguard-vpn-desktop-askpass"
_VPN_OPERATION_LOCK = threading.RLock()
_CONNECT_PROCESS: subprocess.Popen | None = None
_CONNECT_LOG = Path.home() / ".local" / "state" / "adguard-vpn-desktop" / "vpn-connect.log"


def run_cli(
    args: Sequence[str], timeout: int = 25, cli_path: str = CLI
) -> tuple[int, str]:
    """Run a short CLI command and return (exit_code, combined_output)."""
    if isinstance(args, (str, bytes)) or not all(isinstance(arg, str) for arg in args):
        return 2, "Аргументы команды должны быть последовательностью строк."
    try:
        env = os.environ.copy()
        env["SUDO_ASKPASS"] = ASKPASS_HELPER
        result = subprocess.run(
            [cli_path, *args],
            text=True,
            stdin=subprocess.DEVNULL,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=timeout,
            check=False,
        )
        return result.returncode, (result.stdout or "").strip()
    except FileNotFoundError:
        return 127, "Не найден adguardvpn-cli. Установите официальный AdGuard VPN CLI."
    except subprocess.TimeoutExpired:
        return 124, "Команда выполняется слишком долго."
    except Exception as error:
        return 1, str(error)


def _tail_connect_log(limit: int = 6000) -> str:
    try:
        return _CONNECT_LOG.read_text(encoding="utf-8", errors="replace")[-limit:].strip()
    except OSError:
        return ""


def _strip_ansi(output: str) -> str:
    """Remove ANSI CSI/OSC terminal control sequences before parsing CLI text."""
    import re
    text = output or ""
    text = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", text)
    text = re.sub(r"\x1b\][^\x07]*(?:\x07|\x1b\\)", "", text)
    return text


def _is_connected(output: str) -> bool:
    import re
    return bool(re.search(r"(?im)^\s*connected\s+to\b", _strip_ansi(output)))


def _is_disconnected(output: str) -> bool:
    import re
    return bool(re.search(r"(?i)\b(disconnected|not connected)\b", output or ""))


def _is_logged_out(output: str) -> bool:
    import re
    return bool(re.search(r"(?i)\byou are not logged in\b", output or ""))

def launch_cli_connect(
    args: Sequence[str],
    *,
    cli_path: str = CLI,
    status_runner=run_cli,
    timeout: int = 75,
    poll_interval: float = 2.0,
) -> tuple[int, str]:
    """Launch the long-lived VPN CLI without inheritable pipes, then poll status.

    The CLI may start a background/root process which remains alive after the
    tunnel is ready. Never wait for that process to exit as a success signal.
    """
    global _CONNECT_PROCESS

    if isinstance(args, (str, bytes)) or not all(isinstance(arg, str) for arg in args):
        return 2, "Аргументы команды должны быть последовательностью строк."
    if not _VPN_OPERATION_LOCK.acquire(blocking=False):
        return 1, "Другая операция подключения или отключения VPN уже выполняется."

    try:
        status_code, status = status_runner(["status"], timeout=8)
        if status_code == 0 and _is_connected(status):
            return 0, "VPN уже подключён.\n" + status
        if status_code != 0:
            return status_code, (
                "Не удалось достоверно определить состояние VPN; новый процесс не запущен.\n"
                + (status or "Команда status не вернула подробностей.")
            )
        if not _is_disconnected(status):
            return 1, (
                "CLI вернул неизвестное состояние VPN; новый процесс не запущен.\n"
                + (status or "Проверьте adguardvpn-cli status вручную.")
            )
        if _CONNECT_PROCESS is not None and _CONNECT_PROCESS.poll() is None:
            return 1, (
                "Предыдущий процесс подключения ещё работает; повторный запуск запрещён. "
                "Проверьте фактическое состояние командой adguardvpn-cli status.\n"
                + (status or "")
            )
        _CONNECT_PROCESS = None

        try:
            _CONNECT_LOG.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            os.chmod(_CONNECT_LOG.parent, 0o700)
            log_fd = os.open(
                _CONNECT_LOG,
                os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0),
                0o600,
            )
            os.fchmod(log_fd, 0o600)
            env = os.environ.copy()
            env["SUDO_ASKPASS"] = ASKPASS_HELPER
            with os.fdopen(log_fd, "w", encoding="utf-8") as log_stream:
                process = subprocess.Popen(
                    [cli_path, *args],
                    stdin=subprocess.DEVNULL,
                    stdout=log_stream,
                    stderr=subprocess.STDOUT,
                    close_fds=True,
                    start_new_session=True,
                    text=True,
                    env=env,
                )
            _CONNECT_PROCESS = process
        except FileNotFoundError:
            return 127, "Не найден adguardvpn-cli. Установите официальный AdGuard VPN CLI."
        except OSError as error:
            return 1, "Не удалось запустить AdGuard VPN CLI: " + str(error)

        deadline = time.monotonic() + max(0.01, timeout)
        last_status = status
        while time.monotonic() < deadline:
            status_code, status = status_runner(["status"], timeout=8)
            if status:
                last_status = status
            if status_code == 0 and _is_connected(status):
                return 0, "Подключение подтверждено командой status.\n" + status

            process_code = process.poll()
            if process_code not in (None, 0) and status_code == 0 and _is_disconnected(status):
                break
            time.sleep(min(poll_interval, max(0.0, deadline - time.monotonic())))

        # A timed-out launch may still be establishing the tunnel. Do not kill
        # it blindly: check once more and leave the process intact if it lives.
        status_code, status = status_runner(["status"], timeout=8)
        if status_code == 0 and _is_connected(status):
            return 0, "Подключение подтверждено командой status.\n" + status

        log_output = _tail_connect_log()
        details = "\n".join(part for part in (status or last_status, log_output) if part)
        if process.poll() is None:
            return 124, (
                "Истекло время ожидания подтверждения подключения. Фоновый процесс "
                "не завершён и не был принудительно остановлен; перед повторной "
                "попыткой проверьте adguardvpn-cli status.\n" + details
            )
        return 1, "VPN не подтвердил подключение.\n" + details
    finally:
        _VPN_OPERATION_LOCK.release()



def connect_cli_location(
    args: Sequence[str],
    *,
    city: str | None,
    cli_path: str = CLI,
    status_runner=run_cli,
    timeout: int = 75,
) -> tuple[int, str]:
    """Connect to a requested location, safely switching an existing session.

    The re-entrant operation lock covers the complete disconnect/connect
    transaction, so the Connection and Program tabs cannot start a competing
    lifecycle operation in the gap between the two CLI commands.
    """
    global _CONNECT_PROCESS

    if isinstance(args, (str, bytes)) or not all(isinstance(arg, str) for arg in args):
        return 2, "Аргументы команды должны быть последовательностью строк."
    if not _VPN_OPERATION_LOCK.acquire(blocking=False):
        return 1, "Другая операция подключения или отключения VPN уже выполняется."

    try:
        status_code, status = status_runner(["status"], timeout=8)
        if status_code != 0:
            return status_code, (
                "Не удалось достоверно определить состояние VPN; переключение отменено.\n"
                + (status or "Команда status не вернула подробностей.")
            )

        if _is_connected(status):
            if not city:
                return 0, "VPN уже подключён.\n" + status

            import re
            clean_status = _strip_ansi(status)
            match = re.search(
                r"(?im)^\s*Connected\s+to\s+(.+?)\s+in\s+(?:TUN|SOCKS)\s+mode\b",
                clean_status,
            )
            if not match:
                return 1, (
                    "VPN подключён, но активную локацию нельзя надёжно определить; "
                    "переключение отменено.\n" + status
                )

            current = match.group(1).strip().casefold()
            target = city.split(",", 1)[0].strip().casefold()
            if target and target == current:
                return 0, "VPN уже подключён к выбранной локации.\n" + status

            disconnect_code, disconnect_output = disconnect_cli(
                cli_path=cli_path, runner=status_runner, timeout=45
            )
            if disconnect_code != 0:
                return disconnect_code, (
                    "Не удалось подтвердить отключение прежнего сервера; "
                    "новое подключение не запускалось.\n"
                    + (disconnect_output or "Проверьте состояние VPN командой status.")
                )
            if _CONNECT_PROCESS is not None:
                try:
                    _CONNECT_PROCESS.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    return 124, (
                        "VPN отключён, но предыдущий процесс CLI ещё не завершился. "
                        "Новый процесс не запущен во избежание наложения сессий.\n"
                        + (disconnect_output or status)
                    )
                if _CONNECT_PROCESS.poll() is not None:
                    _CONNECT_PROCESS = None
        elif not _is_disconnected(status):
            return 1, (
                "CLI вернул неизвестное состояние VPN; переключение отменено.\n"
                + (status or "Проверьте adguardvpn-cli status вручную.")
            )

        code, output = launch_cli_connect(
            args, cli_path=cli_path, status_runner=status_runner, timeout=timeout
        )
        if code == 0:
            if city:
                import re
                clean_output = _strip_ansi(output)
                match = re.search(
                    r"(?im)^\s*Connected\s+to\s+(.+?)\s+in\s+(?:TUN|SOCKS)\s+mode\b",
                    clean_output,
                )
                target = city.split(",", 1)[0].strip().casefold()
                if not match:
                    return 1, (
                        "VPN подключён, но CLI не позволил подтвердить выбранную локацию. "
                        "Проверьте фактический сервер командой status.\n" + output
                    )
                actual = match.group(1).strip()
                if target != actual.casefold():
                    return 1, (
                        f"CLI подключил VPN к «{actual}», а был выбран сервер «{city}». "
                        "Текущее подключение оставлено активным; успех переключения не подтверждён.\n"
                        + output
                    )
            return 0, "Переключение на выбранный сервер завершено.\n" + output
        return code, "Не удалось подключиться к выбранному серверу.\n" + output
    finally:
        _VPN_OPERATION_LOCK.release()

def disconnect_cli(
    *,
    cli_path: str = CLI,
    runner=run_cli,
    timeout: int = 45,
) -> tuple[int, str]:
    """Disconnect through the CLI and confirm the resulting status."""
    global _CONNECT_PROCESS
    if not _VPN_OPERATION_LOCK.acquire(blocking=False):
        return 1, "Другая операция подключения или отключения VPN уже выполняется."
    try:
        code, output = runner(["disconnect"], timeout=timeout)
        deadline = time.monotonic() + 20
        last_status = ""
        while time.monotonic() < deadline:
            status_code, status = runner(["status"], timeout=8)
            last_status = status or last_status
            if status_code == 0 and (_is_disconnected(status) or _is_logged_out(status)):
                if _CONNECT_PROCESS is not None:
                    try:
                        _CONNECT_PROCESS.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        pass
                    if _CONNECT_PROCESS.poll() is not None:
                        _CONNECT_PROCESS = None
                return 0, "\n".join(part for part in (output, "Проверка состояния: " + status) if part)
            time.sleep(2)
        detail = last_status or "CLI не вернул состояние VPN."
        return (code if code else 124), "\n".join(part for part in (output, "Не удалось подтвердить отключение: " + detail) if part)
    finally:
        _VPN_OPERATION_LOCK.release()
