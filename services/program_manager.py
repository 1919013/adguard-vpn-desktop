"""Unprivileged AdGuard VPN CLI management operations used by the GTK tab."""
from __future__ import annotations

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
    if code != 0:
        return {
            "installed": True, "version": None, "path": executable,
            "message": "Файл найден, но версию определить не удалось: " + (output or str(code)),
        }
    match = VERSION_RE.search(output)
    return {
        "installed": True, "version": match.group(1) if match else "не распознана",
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


def connect() -> tuple[int, str]:
    executable = locate_cli()
    if not executable:
        return 127, "AdGuard VPN CLI не установлен."
    return _run([executable, "connect"], timeout=120)


def disconnect() -> tuple[int, str]:
    executable = locate_cli()
    if not executable:
        return 127, "AdGuard VPN CLI не установлен."
    return _run([executable, "disconnect"], timeout=60)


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
    """Read public metadata without allowing filesystem permissions to crash the GUI."""
    try:
        metadata = BACKUP_METADATA_DIR.lstat()
    except FileNotFoundError:
        return [], None
    except OSError as exc:
        return [], f"Нет доступа к каталогу резервных копий: {exc}"

    try:
        if BACKUP_METADATA_DIR.is_symlink() or not BACKUP_METADATA_DIR.is_dir():
            return [], "Каталог резервных копий имеет небезопасный тип."
        results = []
        for path in sorted(BACKUP_METADATA_DIR.glob("*.json"), reverse=True):
            try:
                if path.is_symlink() or not path.is_file():
                    continue
                data = json.loads(path.read_text(encoding="utf-8"))
                backup_id = data.get("id")
                if (
                    data.get("schema") != 1
                    or not isinstance(backup_id, str)
                    or path.name != backup_id + ".json"
                    or data.get("archive") != backup_id + ".tar.gz"
                    or not re.fullmatch(r"[0-9]{8}T[0-9]{12}Z-v[0-9A-Za-z.+_-]+", backup_id)
                ):
                    continue
                archive = BACKUP_METADATA_DIR / data["archive"]
                data["available"] = archive.is_file() and not archive.is_symlink()
                results.append(data)
            except (OSError, ValueError, TypeError):
                continue
        return results, None
    except OSError as exc:
        return [], f"Не удалось прочитать список резервных копий: {exc}"


def list_backups() -> list[dict]:
    """Backward-compatible metadata listing; archives remain root-only."""
    return list_backups_with_status()[0]
