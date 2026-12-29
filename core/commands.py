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


def _open_connect_log(*, truncate: bool, read_only: bool = False) -> int:
    """Open the private connect log without following symlinks or changing permissions.

    Missing directories are created with restrictive modes. Existing directories
    and files are validated; unsafe ownership or permissions are rejected rather
    than repaired behind the user's back.
    """
    import stat

    path = Path(os.path.abspath(_CONNECT_LOG))
    if not path.is_absolute() or path.name in ("", ".", ".."):
        raise OSError("Некорректный путь журнала подключения.")

    directory_fd = os.open(
        "/", os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_CLOEXEC", 0)
    )
    home = Path(os.path.abspath(Path.home()))
    uid = os.getuid()
    try:
        current = Path("/")
        for component in path.parent.parts[1:]:
            current = current / component
            try:
                next_fd = os.open(
                    component,
                    os.O_RDONLY
                    | getattr(os, "O_DIRECTORY", 0)
                    | getattr(os, "O_NOFOLLOW", 0)
                    | getattr(os, "O_CLOEXEC", 0),
                    dir_fd=directory_fd,
                )
            except FileNotFoundError:
                os.mkdir(component, 0o700, dir_fd=directory_fd)
                next_fd = os.open(
                    component,
                    os.O_RDONLY
                    | getattr(os, "O_DIRECTORY", 0)
                    | getattr(os, "O_NOFOLLOW", 0)
                    | getattr(os, "O_CLOEXEC", 0),
                    dir_fd=directory_fd,
                )

            info = os.fstat(next_fd)
            if not stat.S_ISDIR(info.st_mode):
                os.close(next_fd)
                raise OSError(f"Компонент пути журнала не является каталогом: {current}")
            if current == home or current.is_relative_to(home):
                if info.st_uid != uid:
                    os.close(next_fd)
                    raise OSError(f"Каталог журнала принадлежит другому пользователю: {current}")
            if info.st_mode & 0o022 and not info.st_mode & stat.S_ISVTX:
                os.close(next_fd)
                raise OSError(f"Каталог журнала доступен для записи группе или другим: {current}")
            if current == path.parent and info.st_mode & 0o077:
                os.close(next_fd)
                raise OSError(
                    "Каталог журнала должен иметь закрытые права (700); "
                    "права автоматически не изменялись."
                )
            os.close(directory_fd)
            directory_fd = next_fd

        flags = (
            (os.O_RDONLY if read_only else os.O_WRONLY | os.O_CREAT)
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_NONBLOCK", 0)
            | getattr(os, "O_CLOEXEC", 0)
        )
        file_fd = os.open(path.name, flags, 0o600, dir_fd=directory_fd)
        info = os.fstat(file_fd)
        if not stat.S_ISREG(info.st_mode):
            os.close(file_fd)
            raise OSError("Файл журнала не является обычным файлом.")
        if info.st_uid != uid:
            os.close(file_fd)
            raise OSError("Файл журнала принадлежит другому пользователю.")
        if info.st_mode & 0o077:
            os.close(file_fd)
            raise OSError(
                "Файл журнала имеет небезопасные права; "
                "права автоматически не изменялись."
            )
        if truncate:
            os.ftruncate(file_fd, 0)
        return file_fd
    finally:
        os.close(directory_fd)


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
    """Read only a regular, user-owned log file without following symlinks."""
    import stat

    fd = None
    try:
        fd = _open_connect_log(truncate=False, read_only=True)
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            return ""
        with os.fdopen(fd, "r", encoding="utf-8", errors="replace") as stream:
            fd = None
            stream.seek(max(0, info.st_size - limit))
            return stream.read(limit).strip()
    except OSError:
        return ""
    finally:
        if fd is not None:
            os.close(fd)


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
            log_fd = _open_connect_log(truncate=True)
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
            return 1, "Не удалось безопасно подготовить журнал подключения или запустить AdGuard VPN CLI: " + str(error)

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
                return 0, "\\n".join(part for part in (output, "Проверка состояния: " + status) if part)

            # A rejected command (most commonly a cancelled Polkit prompt) must
            # not leave the UI waiting through the full polling budget when
            # status already proves that the tunnel is still connected.
            if code != 0 and status_code == 0 and _is_connected(status):
                return code, "\\n".join(
                    part for part in (
                        output,
                        "Отключение не выполнено: VPN остаётся подключённым.",
                        status,
                    ) if part
                )
            if code != 0:
                return code, "\\n".join(
                    part for part in (
                        output,
                        "Отключение не подтверждено; повторное ожидание не выполняется после ошибки команды.",
                        status or "Не удалось достоверно определить состояние VPN.",
                    ) if part
                )
            time.sleep(2)
        detail = last_status or "CLI не вернул состояние VPN."
        return (code if code else 124), "\n".join(part for part in (output, "Не удалось подтвердить отключение: " + detail) if part)
    finally:
        _VPN_OPERATION_LOCK.release()
