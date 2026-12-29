"""Safe, explicit controls for official AdGuard VPN CLI routing and DNS ownership."""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import subprocess
import tempfile
from pathlib import Path

from core.commands import run_cli
from services.polkit_dns import PolkitDNSClient
from core.commands import disconnect_cli


class CLISettingsError(RuntimeError):
    pass


def _key(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", value.casefold())


def _read_config(runner=run_cli) -> dict:
    code, output = runner(["config", "show"], timeout=12)
    if code:
        raise CLISettingsError(
            "Не удалось прочитать конфигурацию AdGuard VPN CLI: "
            + (output or f"код {code}")
        )
    values = {}
    aliases = {
        "mode": "vpn_mode",
        "vpnmode": "vpn_mode",
        "routingmode": "routing_mode",
        "tunroutingmode": "routing_mode",
        "tunnelroutingmode": "routing_mode",
        "vpntunnelroutingmode": "routing_mode",
        "changesystemdns": "change_system_dns",
    }
    for line in (output or "").splitlines():
        match = re.match(r"^\s*([^:=]+?)\s*[:=]\s*(.*?)\s*$", line)
        if not match:
            continue
        target = aliases.get(_key(match.group(1)))
        if target:
            values[target] = match.group(2).strip().strip('"').strip("'")
    if "routing_mode" not in values:
        raise CLISettingsError("CLI не сообщил текущий режим маршрутизации.")
    if "vpn_mode" not in values:
        raise CLISettingsError("CLI не сообщил режим VPN (TUN/SOCKS).")
    dns = values.get("change_system_dns")
    truth = {"on": True, "yes": True, "true": True, "enabled": True, "1": True,
             "off": False, "no": False, "false": False, "disabled": False, "0": False}
    dns_value = truth.get((dns or "").casefold())
    if dns_value is None:
        raise CLISettingsError("CLI не сообщил однозначное значение Change system DNS.")
    return {
        "vpn_mode": values["vpn_mode"].upper(),
        "routing_mode": values["routing_mode"].upper(),
        "change_system_dns": dns_value,
    }


def _require_disconnected(runner=run_cli) -> None:
    code, output = runner(["status"], timeout=10)
    clean = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", output or "")
    if code != 0:
        raise CLISettingsError(
            "Не удалось достоверно проверить состояние VPN; режим не изменён. "
            + (clean or f"код {code}")
        )
    if re.search(r"(?im)^\s*(?:VPN\s+is\s+)?Connected\b", clean):
        raise CLISettingsError(
            "Сначала штатно отключите AdGuard VPN. Изменение AUTO/SCRIPT при активном "
            "туннеле запрещено, чтобы не оставить частично применённые системные маршруты."
        )
    if not re.search(r"(?im)^\s*(?:VPN\s+is\s+)?Disconnected\b", clean):
        raise CLISettingsError(
            "CLI не подтвердил отключённое состояние VPN; режим не изменён."
        )


def _vpn_connection_state(runner=run_cli) -> str:
    code, output = runner(["status"], timeout=10)
    clean = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", output or "")
    if code != 0:
        return "unknown"
    if re.search(r"(?im)^\s*(?:VPN\s+is\s+)?Connected\b", clean):
        return "connected"
    if re.search(r"(?im)^\s*(?:VPN\s+is\s+)?Disconnected\b", clean):
        return "disconnected"
    return "unknown"


def _validate_cli_data_directory(home: Path) -> Path:
    """Read-only safety preflight for the official CLI data directory.

    Never chmod/chown the user's home, XDG directories or AdGuard CLI data
    directory. The vendor CLI refuses group/other-writable data directories;
    fail before invoking it and explain the exact offending component.
    """
    base = Path(home)
    components = (base, base / ".local", base / ".local/share",
                  base / ".local/share/adguardvpn-cli")
    for directory in components:
        try:
            info = directory.lstat()
        except OSError as exc:
            raise CLISettingsError(
                f"Не удалось проверить каталог данных AdGuard VPN {directory}: {exc}. "
                "Права и владельца оболочка не изменяла."
            ) from exc
        mode = stat.S_IMODE(info.st_mode)
        if not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode):
            raise CLISettingsError(
                f"Путь данных AdGuard VPN не является обычным каталогом: {directory}. "
                "Права и владельца оболочка не изменяла."
            )
        if info.st_uid != os.getuid():
            raise CLISettingsError(
                f"Каталог {directory} принадлежит UID {info.st_uid}, "
                f"а текущий пользователь имеет UID {os.getuid()}. "
                "Автоматический chown запрещён; ничего не изменено."
            )
        if mode & 0o022:
            raise CLISettingsError(
                f"Каталог {directory} имеет небезопасные права {mode:04o}: "
                "группе или остальным разрешена запись. Официальный AdGuard VPN CLI "
                "может отказаться работать с таким каталогом. Оболочка не выполняет "
                "chmod/chown и не меняет каталог."
            )
        if not (mode & stat.S_IWUSR and mode & stat.S_IXUSR):
            raise CLISettingsError(
                f"Владелец не имеет права записи и входа в каталог {directory} "
                f"(права {mode:04o}). Оболочка не меняет права автоматически."
            )
    return components[-1]


def route_script_status(home: Path | None = None) -> dict:
    """Inspect the per-user route script through a no-follow file descriptor."""
    base = Path(home) if home is not None else Path.home()
    path = base / ".local/share/adguardvpn-cli/setup_routes.sh"
    try:
        _validate_cli_data_directory(base)
    except CLISettingsError as exc:
        return {"path": str(path), "ready": False, "reason": str(exc)}
    try:
        info, raw = _read_owned_regular(path)
    except FileNotFoundError as exc:
        return {"path": str(path), "ready": False, "reason": "Файл route script не найден: " + str(exc)}
    except (OSError, CLISettingsError) as exc:
        return {"path": str(path), "ready": False, "reason": "Не удалось безопасно прочитать route script: " + str(exc)}
    if info.st_size == 0 or not raw:
        return {"path": str(path), "ready": False, "reason": "Route script пуст."}
    if not (info.st_mode & stat.S_IXUSR):
        return {"path": str(path), "ready": False, "reason": "Route script должен иметь право исполнения для владельца."}
    try:
        text = raw.decode("utf-8")
        first_line = text.splitlines()[0].strip() if text.splitlines() else ""
        if first_line not in {"#!/bin/sh", "#!/usr/bin/env sh"}:
            return {"path": str(path), "ready": False, "reason": "Route script должен использовать поддерживаемую оболочку /bin/sh."}
        check = subprocess.run(
            ["/bin/sh", "-n"],
            input=raw, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            timeout=5, check=False,
        )
        if check.returncode:
            output = check.stdout.decode("utf-8", errors="replace") if check.stdout else "ошибка shell"
            return {"path": str(path), "ready": False, "reason": "Синтаксис route script не прошёл проверку /bin/sh -n: " + output}
    except (OSError, UnicodeError, subprocess.SubprocessError) as exc:
        return {"path": str(path), "ready": False, "reason": "Не удалось проверить route script: " + str(exc)}
    return {"path": str(path), "ready": True, "reason": ""}



_OFFICIAL_DEFAULT_ROUTE_SCRIPT = (
    "#!/bin/sh",
    "ip route add 0.0.0.0/1 dev $1",
    "ip route add 128.0.0.0/1 dev $1",
    "ip -6 route add 2000::/3 dev $1 || true",
)
_SELECTED_APPS_ROUTE_SCRIPT = (
    "#!/bin/sh",
    "# Managed by ADGuard VPN Desktop: selected-app-only routing.",
    "# Keep the main routing table direct; cgroup policy routes selected apps.",
    "exit 0",
)
_SELECTED_APPS_ROUTE_BYTES = ("\n".join(_SELECTED_APPS_ROUTE_SCRIPT) + "\n").encode("utf-8")

def _route_script_backup_metadata_path(backup: Path) -> Path:
    return backup.with_name(backup.name + ".json")


def _write_route_script_backup_metadata(
    backup: Path, raw: bytes, original_mode: int, *, exclusive: bool = True
) -> dict:
    metadata = {
        "schema": 1,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "size": len(raw),
        "original_mode": stat.S_IMODE(original_mode),
        "original_uid": os.getuid(),
    }
    flags = os.O_WRONLY | os.O_CREAT | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    if exclusive:
        flags |= os.O_EXCL
    fd = os.open(_route_script_backup_metadata_path(backup), flags, 0o600)
    try:
        os.fchmod(fd, 0o600)
        payload = (json.dumps(metadata, sort_keys=True) + "\n").encode("utf-8")
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(fd)
    return metadata


def _load_route_script_backup(backup: Path) -> tuple[bytes, dict]:
    backup_info, raw = _read_owned_regular(backup)
    if stat.S_IMODE(backup_info.st_mode) != 0o600:
        raise CLISettingsError("Резервная копия route script должна иметь права 0600.")
    metadata_path = _route_script_backup_metadata_path(backup)
    metadata_info, metadata_raw = _read_owned_regular(metadata_path, limit=4096)
    if stat.S_IMODE(metadata_info.st_mode) != 0o600:
        raise CLISettingsError("Метаданные резервной копии должны иметь права 0600.")
    try:
        metadata = json.loads(metadata_raw.decode("utf-8"))
    except (UnicodeError, ValueError) as exc:
        raise CLISettingsError("Метаданные резервной копии повреждены.") from exc
    if (
        not isinstance(metadata, dict)
        or metadata.get("schema") != 1
        or metadata.get("sha256") != hashlib.sha256(raw).hexdigest()
        or metadata.get("size") != len(raw)
        or metadata.get("original_uid") != os.getuid()
        or not isinstance(metadata.get("original_mode"), int)
        or isinstance(metadata.get("original_mode"), bool)
        or metadata["original_mode"] < 0
        or metadata["original_mode"] > 0o777
    ):
        raise CLISettingsError(
            "Метаданные резервной копии не прошли проверку; исходные права файла неизвестны."
        )
    return raw, metadata


def _read_owned_regular(path: Path, *, limit: int = 16384) -> tuple[os.stat_result, bytes]:
    flags = (os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    fd = os.open(path, flags)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise CLISettingsError(f"Файл {path} должен быть обычным файлом, не ссылкой.")
        if info.st_uid != os.getuid():
            raise CLISettingsError(f"Файл {path} принадлежит не текущему пользователю.")
        if info.st_size > limit:
            raise CLISettingsError(f"Файл {path} слишком велик для безопасной проверки.")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            content = stream.read(limit + 1)
        if len(content) > limit:
            raise CLISettingsError(f"Файл {path} превышает допустимый размер.")
        return info, content
    finally:
        os.close(fd)


def prepare_selected_app_route_script(home: Path | None = None) -> dict:
    """Back up the exact stock CLI full-tunnel template and replace it with a no-op.

    This is called only by the user's explicit Prepare SCRIPT action. Unknown
    custom scripts are never rewritten. The backup is exclusive, user-owned
    and mode 0600; replacement is atomic and executable.
    """
    base = Path(home) if home is not None else Path.home()
    path = base / ".local/share/adguardvpn-cli/setup_routes.sh"
    parent = path.parent
    backup = parent / "setup_routes.sh.adguard-vpn-desktop.bak"
    _validate_cli_data_directory(base)
    try:
        info, raw = _read_owned_regular(path)
    except FileNotFoundError as exc:
        raise CLISettingsError("Route script не найден; сначала создайте его штатной командой AdGuard VPN CLI.") from exc
    if info.st_mode & 0o7000:
        raise CLISettingsError("Route script с setuid/setgid/sticky-битами не будет автоматически изменён.")
    lines = tuple(line.strip() for line in raw.decode("utf-8").splitlines() if line.strip())

    if lines == _SELECTED_APPS_ROUTE_SCRIPT:
        try:
            backup_raw, backup_metadata = _load_route_script_backup(backup)
        except FileNotFoundError as exc:
            # Older releases created a content-only backup. Keep the already
            # installed no-op script usable, but never invent its original mode.
            backup_info, backup_raw = _read_owned_regular(backup)
            original_lines = tuple(line.strip() for line in backup_raw.decode("utf-8").splitlines() if line.strip())
            if original_lines != _OFFICIAL_DEFAULT_ROUTE_SCRIPT or stat.S_IMODE(backup_info.st_mode) != 0o600:
                raise CLISettingsError("Резервная копия route script не прошла проверку; файл не изменён.") from exc
            result = route_script_status(base)
            if not result["ready"]:
                raise CLISettingsError("Подготовленный route script не прошёл проверку: " + result["reason"])
            result.update({
                "adapted_for_selected_apps": True,
                "backup_path": str(backup),
                "restore_available": False,
                "backup_warning": "Старая резервная копия не содержит исходные права доступа; безопасное восстановление невозможно.",
            })
            return result
        except (OSError, CLISettingsError) as exc:
            raise CLISettingsError("Метаданные резервной копии не прошли проверку; скрипт не изменён: " + str(exc)) from exc
        original_lines = tuple(line.strip() for line in backup_raw.decode("utf-8").splitlines() if line.strip())
        if original_lines != _OFFICIAL_DEFAULT_ROUTE_SCRIPT:
            raise CLISettingsError("Резервная копия route script не прошла проверку; файл не изменён.")
        result = route_script_status(base)
        if not result["ready"]:
            raise CLISettingsError("Подготовленный route script не прошёл проверку: " + result["reason"])
        result.update({
            "adapted_for_selected_apps": True,
            "backup_path": str(backup),
            "restore_available": True,
            "original_mode": backup_metadata["original_mode"],
        })
        return result

    if lines != _OFFICIAL_DEFAULT_ROUTE_SCRIPT:
        raise CLISettingsError(
            "Существующий route script не совпадает с известным шаблоном AdGuard VPN CLI. "
            "Он оставлен без изменений. Автоматически менять пользовательский скрипт небезопасно."
        )

    # Create or verify a private content backup and a separate, checksummed
    # record of the original permission bits. Legacy content-only backups are
    # upgraded only while the original stock script is still present.
    try:
        backup_fd = os.open(
            backup,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL
            | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0),
            0o600,
        )
    except FileExistsError:
        backup_info, backup_raw = _read_owned_regular(backup)
        if backup_raw != raw or stat.S_IMODE(backup_info.st_mode) != 0o600:
            raise CLISettingsError("Резервная копия уже существует, но не совпадает с исходным скриптом; ничего не изменено.")
        metadata_path = _route_script_backup_metadata_path(backup)
        if metadata_path.exists() or metadata_path.is_symlink():
            _load_route_script_backup(backup)
        else:
            _write_route_script_backup_metadata(backup, raw, info.st_mode, exclusive=True)
    else:
        try:
            os.fchmod(backup_fd, 0o600)
            with os.fdopen(backup_fd, "wb", closefd=False) as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
        except Exception:
            backup.unlink(missing_ok=True)
            raise
        finally:
            os.close(backup_fd)
        try:
            _write_route_script_backup_metadata(backup, raw, info.st_mode, exclusive=True)
        except Exception:
            backup.unlink(missing_ok=True)
            raise

    # Refuse to replace a file that changed while its contents were inspected.
    latest = path.lstat()
    if latest.st_dev != info.st_dev or latest.st_ino != info.st_ino:
        raise CLISettingsError("Route script изменился во время проверки; замена отменена.")

    fd, temporary_name = tempfile.mkstemp(prefix=".setup_routes.", dir=parent)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(fd, "wb") as stream:
            os.fchmod(stream.fileno(), 0o755)
            stream.write(_SELECTED_APPS_ROUTE_BYTES)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        directory_fd = os.open(parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass

    result = route_script_status(base)
    if not result["ready"]:
        raise CLISettingsError("Подготовленный route script не прошёл проверку: " + result["reason"])
    result["adapted_for_selected_apps"] = True
    result["backup_path"] = str(backup)
    result["restore_available"] = True
    result["original_mode"] = stat.S_IMODE(info.st_mode)
    return result


def restore_original_route_script(home: Path | None = None) -> dict:
    """Atomically restore the backed-up stock script and its original mode.

    A legacy backup without authenticated mode metadata is deliberately refused:
    guessing executable permissions could change how the vendor CLI runs it.
    """
    base = Path(home) if home is not None else Path.home()
    path = base / ".local/share/adguardvpn-cli/setup_routes.sh"
    backup = path.with_name(path.name + ".adguard-vpn-desktop.bak")
    parent = path.parent
    parent_info = parent.lstat()
    if (
        not stat.S_ISDIR(parent_info.st_mode) or stat.S_ISLNK(parent_info.st_mode)
        or parent_info.st_uid != os.getuid() or parent_info.st_mode & 0o022
    ):
        raise CLISettingsError("Каталог route script имеет небезопасного владельца или права.")
    try:
        current_info, current_raw = _read_owned_regular(path)
    except OSError as exc:
        raise CLISettingsError("Не удалось безопасно прочитать текущий route script: " + str(exc)) from exc
    current_lines = tuple(line.strip() for line in current_raw.decode("utf-8").splitlines() if line.strip())
    if current_lines != _SELECTED_APPS_ROUTE_SCRIPT:
        raise CLISettingsError(
            "Текущий route script не является шаблоном, установленным оболочкой. "
            "Он оставлен без изменений."
        )
    try:
        backup_raw, metadata = _load_route_script_backup(backup)
    except FileNotFoundError as exc:
        raise CLISettingsError(
            "Резервная копия создана старой версией и не содержит метаданные исходных прав доступа; "
            "безопасное восстановление невозможно."
        ) from exc
    except (OSError, CLISettingsError) as exc:
        raise CLISettingsError(
            "Не удалось безопасно восстановить исходный route script: " + str(exc)
        ) from exc
    original_lines = tuple(line.strip() for line in backup_raw.decode("utf-8").splitlines() if line.strip())
    if original_lines != _OFFICIAL_DEFAULT_ROUTE_SCRIPT:
        raise CLISettingsError("Резервная копия не совпадает с проверенным шаблоном AdGuard VPN CLI.")
    latest = path.lstat()
    if latest.st_dev != current_info.st_dev or latest.st_ino != current_info.st_ino:
        raise CLISettingsError("Route script изменился во время проверки; восстановление отменено.")

    fd, temporary_name = tempfile.mkstemp(prefix=".setup_routes.restore.", dir=parent)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(fd, "wb") as stream:
            os.fchmod(stream.fileno(), metadata["original_mode"])
            stream.write(backup_raw)
            stream.flush()
            os.fsync(stream.fileno())
        latest = path.lstat()
        if latest.st_dev != current_info.st_dev or latest.st_ino != current_info.st_ino:
            raise CLISettingsError("Route script изменился перед восстановлением; файл не заменён.")
        os.replace(temporary, path)
        directory_fd = os.open(parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        temporary.unlink(missing_ok=True)

    restored_info, restored_raw = _read_owned_regular(path)
    if restored_raw != backup_raw or stat.S_IMODE(restored_info.st_mode) != metadata["original_mode"]:
        raise CLISettingsError("Файл восстановлен, но контроль содержимого или исходных прав не совпал.")
    return {
        "path": str(path),
        "restored": True,
        "original_mode": metadata["original_mode"],
        "mode_octal": format(metadata["original_mode"], "04o"),
        "backup_path": str(backup),
        "ready": bool(restored_info.st_mode & stat.S_IXUSR),
        "message": "Исходный route script и его права доступа восстановлены.",
    }


def create_route_script(home: Path | None = None, runner=run_cli) -> dict:
    """Create the official route script using AdGuard VPN CLI's own command.

    Never overwrite an existing file. The CLI is responsible for creating the
    script with its documented permissions and template.
    """
    base = Path(home) if home is not None else Path.home()
    path = base / ".local/share/adguardvpn-cli/setup_routes.sh"
    # Check every user-owned directory before calling the vendor CLI. This is
    # read-only: never repair permissions or ownership behind the user's back.
    _validate_cli_data_directory(base)
    try:
        path.lstat()
    except FileNotFoundError:
        pass
    except OSError as exc:
        raise CLISettingsError("Не удалось проверить путь route script: " + str(exc)) from exc
    else:
        raise CLISettingsError(
            f"Файл уже существует: {path}. Оболочка не перезаписывает его. "
            "Проверьте или отредактируйте существующий скрипт вручную."
        )

    # The official CLI README documents the singular command. A timeout is
    # never treated as an unsupported-command response and is never retried.
    command = ["config", "create-route-script"]
    code, output = runner(command, timeout=30)
    if code == 124:
        try:
            path.lstat()
        except FileNotFoundError:
            detail = "Файл route script не появился."
        except OSError as exc:
            detail = "Не удалось проверить появившийся файл: " + str(exc)
        else:
            detail = "Файл route script уже появился, но его завершённость не подтверждена; он оставлен без изменений."
        raise CLISettingsError(
            "CLI превысил лимит времени при создании route script. "
            + detail + " Повторная команда автоматически не запускается. "
            + (output or "Код завершения 124.")
        )
    if code != 0:
        try:
            path.lstat()
        except FileNotFoundError:
            pass
        except OSError as exc:
            raise CLISettingsError(
                "Команда CLI завершилась ошибкой, а состояние route script "
                "не удалось проверить: " + str(exc)
            ) from exc
        else:
            raise CLISettingsError(
                "CLI вернул ошибку, но файл route script уже появился; "
                "повторную команду не запускаю во избежание изменения файла. "
                + (output or f"код {code}")
            )
        raise CLISettingsError(
            "Не удалось создать route script командой AdGuard VPN CLI. "
            + (output or f"код {code}")
        )
    result = route_script_status(base)
    if not result["ready"]:
        raise CLISettingsError(
            "CLI сообщил об успешном создании, но проверка скрипта не пройдена: "
            + result["reason"]
        )
    return result


class RoutingModeController:
    def __init__(self, runner=run_cli, home: Path | None = None, dns_client=None):
        self.runner = runner
        self.home = home
        self.dns_client = dns_client or PolkitDNSClient()

    def create_route_script(self) -> dict:
        """Create the missing route script via the official CLI command."""
        return create_route_script(self.home, self.runner)

    def restore_route_script(self) -> dict:
        """Return to AUTO safely, then restore the original user route script."""
        current = self.status()
        connection = current.get("vpn_connection", "unknown")
        if connection == "unknown":
            raise CLISettingsError("Не удалось определить состояние VPN; восстановление отменено.")
        if current["routing_mode"] == "SCRIPT":
            self.prepare_auto_mode()
        elif connection == "connected":
            code, output = disconnect_cli(runner=self.runner, timeout=45)
            if code:
                raise CLISettingsError(
                    "Не удалось отключить VPN; route script не изменён. " + (output or f"код {code}")
                )
        _require_disconnected(self.runner)
        restored = restore_original_route_script(self.home)
        restored["routing_mode"] = _read_config(self.runner)["routing_mode"]
        return restored

    def status(self) -> dict:
        result = _read_config(self.runner)
        if self.home is None:
            script = route_script_status()
        else:
            script = route_script_status(self.home)
        backup = Path(script["path"]).with_name("setup_routes.sh.adguard-vpn-desktop.bak")
        script["backup_available"] = False
        if backup.exists() or backup.is_symlink():
            try:
                backup_raw, backup_metadata = _load_route_script_backup(backup)
                backup_lines = tuple(
                    line.strip() for line in backup_raw.decode("utf-8").splitlines() if line.strip()
                )
                current_info, current_raw = _read_owned_regular(Path(script["path"]))
                current_lines = tuple(
                    line.strip() for line in current_raw.decode("utf-8").splitlines() if line.strip()
                )
                script["backup_available"] = (
                    backup_lines == _OFFICIAL_DEFAULT_ROUTE_SCRIPT
                    and current_lines == _SELECTED_APPS_ROUTE_SCRIPT
                )
                if script["backup_available"]:
                    script["original_mode"] = backup_metadata["original_mode"]
            except (OSError, CLISettingsError) as exc:
                script["backup_warning"] = str(exc)
        result["route_script"] = script
        result["vpn_connection"] = _vpn_connection_state(self.runner)
        try:
            dns_state = self.dns_client.status()
            result["temporary_dns_active"] = (
                dns_state.get("active") if isinstance(dns_state, dict)
                and isinstance(dns_state.get("active"), bool) else None
            )
        except Exception:
            result["temporary_dns_active"] = None
        return result

    def set_change_system_dns(self, enabled: bool) -> dict:
        """Change the official CLI DNS ownership setting from this page."""
        from modules.dns import DNSController
        return DNSController(client=self.dns_client, cli_runner=self.runner).set_system_dns(enabled)

    def prepare_auto_mode(self) -> dict:
        """Switch back to whole-system AUTO routing with automatic disconnect."""
        current = self.status()
        if current["routing_mode"] == "AUTO":
            return current
        connection = current.get("vpn_connection", "unknown")
        if connection == "unknown":
            raise CLISettingsError("Не удалось достоверно определить состояние VPN; режим AUTO не изменён.")
        if connection == "connected":
            code, output = disconnect_cli(runner=self.runner, timeout=45)
            if code:
                raise CLISettingsError(
                    "Не удалось отключить VPN; режим AUTO не изменён. "
                    + (output or f"код {code}")
                )
        _require_disconnected(self.runner)
        result = self.set_mode("AUTO")
        result["preparation"] = {"disconnected_vpn": connection == "connected", "mode": "AUTO"}
        return result

    def prepare_script_mode(self) -> dict:
        """Perform the complete, user-confirmed AUTO -> SCRIPT preparation.

        Preflight first, then disconnect, create the official route script if
        absent, transfer DNS ownership to the CLI, and finally switch mode.
        If the final mode change fails after DNS was changed, restore the
        previous CLI DNS setting when possible.
        """
        current = self.status()
        if current["vpn_mode"] != "TUN":
            raise CLISettingsError(
                "Для раздельной маршрутизации нужен VPN mode TUN. Сейчас выбран "
                + current["vpn_mode"] + ". Измените режим VPN на TUN в настройках CLI и повторите."
            )
        if current.get("temporary_dns_active") not in (True, False):
            raise CLISettingsError(
                "Не удалось достоверно определить состояние временного DNS оболочки; "
                "операция отменена без изменения настроек."
            )
        script = current["route_script"]
        script_missing = "не найден" in script["reason"].casefold()

        connection = current.get("vpn_connection", "unknown")
        if connection == "unknown":
            raise CLISettingsError("Не удалось достоверно определить состояние VPN; операция отменена.")
        if connection == "connected":
            code, output = disconnect_cli(runner=self.runner, timeout=45)
            if code:
                raise CLISettingsError(
                    "Не удалось отключить VPN; остальные настройки не менялись. "
                    + (output or f"код {code}")
                )
        _require_disconnected(self.runner)

        if script_missing:
            try:
                self.create_route_script()
            except Exception as exc:
                raise CLISettingsError(
                    "VPN отключён, но создать route script не удалось. "
                    "Настройки DNS и режим маршрутизации не менялись. " + str(exc)
                ) from exc

        try:
            script = prepare_selected_app_route_script(self.home)
        except Exception as exc:
            raise CLISettingsError(
                "Не удалось безопасно подготовить route script для режима «VPN только "
                "для выбранных приложений». Исходный пользовательский скрипт не изменялся, "
                "кроме точного штатного шаблона CLI с созданной резервной копией. "
                + str(exc)
            ) from exc

        dns_was_enabled = current["change_system_dns"]
        try:
            # set_system_dns(True) also restores a wrapper-owned temporary DNS
            # transaction, even if the CLI setting already reads ON.
            self.set_change_system_dns(True)
        except Exception as exc:
            raise CLISettingsError(
                "Route script подготовлен, но включить Change system DNS "
                "или восстановить временный DNS не удалось. Режим остался прежним. "
                + str(exc)
            ) from exc

        try:
            result = self.set_mode("SCRIPT")
        except Exception as exc:
            if not dns_was_enabled:
                try:
                    self.set_change_system_dns(False)
                except Exception as rollback_exc:
                    raise CLISettingsError(
                        "Не удалось переключить режим SCRIPT: " + str(exc)
                        + ". Также не удалось вернуть Change system DNS в OFF: "
                        + str(rollback_exc)
                    ) from exc
            raise CLISettingsError(
                "Подготовка остановлена: " + str(exc)
                + (" Change system DNS возвращён в исходное состояние." if not dns_was_enabled else "")
            ) from exc
        result["preparation"] = {
            "disconnected_vpn": connection == "connected",
            "created_route_script": script_missing,
            "adapted_route_script": bool(script.get("adapted_for_selected_apps")),
            "route_script_backup": script.get("backup_path"),
            "enabled_change_system_dns": not dns_was_enabled,
            "mode": "SCRIPT",
        }
        return result

    def set_mode(self, target: str) -> dict:
        target = (target or "").upper()
        if target not in {"AUTO", "SCRIPT"}:
            raise CLISettingsError("Поддерживаются только режимы AUTO и SCRIPT.")
        current = _read_config(self.runner)
        if current["routing_mode"] == target:
            return self.status()
        if target == "SCRIPT":
            if current["vpn_mode"] != "TUN":
                raise CLISettingsError("Для SCRIPT требуется режим VPN TUN; сначала измените режим VPN отдельно.")
            if not current["change_system_dns"]:
                raise CLISettingsError("Для защищённого запуска приложений требуется Change system DNS: on.")
            try:
                dns_state = self.dns_client.status()
            except Exception as exc:
                raise CLISettingsError(
                    "Не удалось проверить временный DNS оболочки; переход на SCRIPT заблокирован: " + str(exc)
                ) from exc
            if not isinstance(dns_state, dict) or dns_state.get("active") is not False:
                raise CLISettingsError(
                    "Временный DNS оболочки активен или его состояние неизвестно. "
                    "Сначала восстановите исходный DNS во вкладке «DNS и защита» "
                    "и повторите переключение."
                )
            script = route_script_status(self.home)
            if not script["ready"]:
                raise CLISettingsError(
                    script["reason"] + " Используйте кнопку «Подготовить SCRIPT» на вкладке «Приложения»: "
                    "она создаёт отсутствующий route script штатной командой CLI и проверяет его."
                )
        _require_disconnected(self.runner)
        code, output = self.runner(
            ["config", "set-tun-routing-mode", target], timeout=20
        )
        if code:
            raise CLISettingsError(
                f"CLI не смог установить режим {target}: " + (output or f"код {code}")
            )
        verified = self.status()
        if verified["routing_mode"] != target:
            raise CLISettingsError(
                f"Команда завершилась, но config show не подтвердил режим {target}; "
                f"обнаружен {verified['routing_mode']}."
            )
        return verified
