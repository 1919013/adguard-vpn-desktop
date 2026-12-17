"""Unprivileged AdGuard VPN CLI management operations used by the GTK tab."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

CLI_NAME = "adguardvpn-cli"
PROGRAM_HELPER = "/usr/libexec/adguard-vpn-desktop-program-helper"
BACKUP_METADATA_DIR = Path("/var/lib/adguard-vpn-desktop/program-backups")
VERSION_RE = re.compile(r"(?<![0-9])v?([0-9]+\.[0-9]+(?:\.[0-9]+)?(?:[-+][0-9A-Za-z.-]+)?)")

BUILD_ID_RE = re.compile(r"\b[0-9]{8}T[0-9]{12}Z-v[0-9A-Za-z.+_-]+\b")


def _sha256_file(path: str) -> str | None:
    """Return the SHA-256 digest of the installed CLI executable."""
    digest = hashlib.sha256()
    try:
        with open(path, "rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
    except OSError:
        return None
    return digest.hexdigest()


class ProgramManagerError(RuntimeError):
    """A CLI management operation failed."""


def _run(argv: list[str], timeout: int = 30) -> tuple[int, str]:
    try:
        result = subprocess.run(
            argv, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            check=False, timeout=timeout,
        )
        return result.returncode, (result.stdout or "").strip()
    except FileNotFoundError:
        return 127, "Не найдена команда: " + argv[0]
    except subprocess.TimeoutExpired:
        return 124, "Время ожидания команды истекло."
    except OSError as exc:
        return 1, str(exc)


def locate_cli() -> str | None:
    """Return the resolved official CLI executable, if it is installed."""
    found = shutil.which(CLI_NAME)
    if not found:
        candidate = Path("/opt/adguardvpn_cli") / CLI_NAME
        if candidate.is_file() and os.access(candidate, os.X_OK):
            found = str(candidate)
    if not found:
        return None
    try:
        resolved = Path(found).resolve(strict=True)
    except OSError:
        return None
    if not resolved.is_file() or not os.access(resolved, os.X_OK):
        return None
    return str(resolved)


def inspect_installation() -> dict:
    executable = locate_cli()
    if not executable:
        return {"installed": False, "version": None, "path": None, "message": "AdGuard VPN CLI не найден."}
    code, output = _run([executable, "--version"], timeout=15)
    version_match = VERSION_RE.search(output or "")
    build_id_match = BUILD_ID_RE.search(output or "")
    sha256 = _sha256_file(executable)
    if code != 0:
        return {
            "installed": True, "version": None,
            "build_id": build_id_match.group(0) if build_id_match else None,
            "sha256": sha256, "path": executable,
            "message": "Файл найден, но версию определить не удалось: " + (output or str(code)),
        }
    return {
        "installed": True,
        "version": version_match.group(1) if version_match else "не распознана",
        "build_id": build_id_match.group(0) if build_id_match else None,
        "sha256": sha256,
        "path": executable, "message": output or "AdGuard VPN CLI установлен.",
    }


def get_status() -> tuple[int, str]:
    executable = locate_cli()
    if not executable:
        return 127, "AdGuard VPN CLI не установлен."
    return _run([executable, "status"], timeout=20)


def check_updates() -> tuple[int, str]:
    executable = locate_cli()
    if not executable:
        return 127, "AdGuard VPN CLI не установлен."
    return _run([executable, "check-update"], timeout=90)


def _status_is_connected(output: str) -> bool:
    return bool(re.search(r"(?im)^\s*connected\s+to\b", output or ""))


def _status_is_disconnected(output: str) -> bool:
    return bool(re.search(r"(?i)\b(disconnected|not connected|you are not logged in)\b", output or ""))


def connect() -> tuple[int, str]:
    """Connect non-interactively and report success only after status confirms VPN."""
    executable = locate_cli()
    if not executable:
        return 127, "AdGuard VPN CLI не установлен."
    code, output = _run([executable, "connect", "-y"], timeout=120)
    status_code, status = _run([executable, "status"], timeout=20)
    if status_code == 0 and _status_is_connected(status):
        return 0, "\n".join(part for part in (output, "Проверка состояния: " + status) if part)
    detail = status or "CLI не вернул состояние VPN."
    if code != 0:
        return code, "\n".join(part for part in (output, "Проверка состояния: " + detail) if part)
    return 1, (output + "\n" if output else "") + (
        "Команда connect завершилась, но подключение не подтверждено командой status: " + detail
    )


def disconnect() -> tuple[int, str]:
    """Disconnect and verify that the CLI reports a disconnected state."""
    executable = locate_cli()
    if not executable:
        return 127, "AdGuard VPN CLI не установлен."
    code, output = _run([executable, "disconnect"], timeout=60)
    status_code, status = _run([executable, "status"], timeout=20)
    if status_code == 0 and _status_is_disconnected(status):
        return 0, "\n".join(part for part in (output, "Проверка состояния: " + status) if part)
    if code != 0:
        return code, "\n".join(part for part in (output, status) if part)
    return 1, (output + "\n" if output else "") + (
        "Команда disconnect завершилась, но CLI не подтвердил отключение: "
        + (status or "состояние VPN неизвестно")
    )


def _run_privileged(operation: str, backup_id: str | None = None) -> tuple[int, str]:
    argv = ["pkexec", PROGRAM_HELPER, operation]
    if backup_id is not None:
        if not re.fullmatch(r"[0-9]{8}T[0-9]{12}Z-v[0-9A-Za-z.+_-]+", backup_id):
            return 2, "Недопустимый идентификатор резервной копии."
        argv.extend(["--id", backup_id])
    return _run(argv, timeout=960)


def create_backup() -> tuple[int, str]:
    return _run_privileged("backup")


def restore_backup(backup_id: str) -> tuple[int, str]:
    return _run_privileged("restore", backup_id)


def install_update() -> tuple[int, str]:
    return _run_privileged("update")


def list_backups_with_status() -> tuple[list[dict], str | None]:
    """Request backup metadata through pkexec; never read the protected directory as the GUI user."""
    code, output = _run_privileged("list")
    if code != 0:
        detail = output or "Авторизация отменена или helper завершился с ошибкой."
        try:
            payload = json.loads(output)
            detail = payload.get("error", detail) if isinstance(payload, dict) else detail
        except (ValueError, TypeError):
            pass
        return [], detail
    try:
        payload = json.loads(output)
    except json.JSONDecodeError:
        return [], "Привилегированный helper вернул некорректный список резервных копий."
    if not isinstance(payload, dict) or not isinstance(payload.get("backups"), list):
        return [], "Привилегированный helper вернул неожиданный формат списка резервных копий."
    results = []
    for item in payload["backups"]:
        if not isinstance(item, dict):
            continue
        backup_id = item.get("id")
        if (
            not isinstance(backup_id, str)
            or not re.fullmatch(r"[0-9]{8}T[0-9]{12}Z-v[0-9A-Za-z.+_-]+", backup_id)
            or not isinstance(item.get("version"), str)
            or not isinstance(item.get("created_utc"), str)
            or not isinstance(item.get("available"), bool)
        ):
            continue
        results.append({
            "id": backup_id, "version": item["version"],
            "created_utc": item["created_utc"], "available": item["available"],
        })
    return results, None


def list_backups() -> list[dict]:
    """Backward-compatible metadata listing; archives remain root-only."""
    return list_backups_with_status()[0]
