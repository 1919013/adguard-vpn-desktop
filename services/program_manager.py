"""Unprivileged AdGuard VPN CLI management operations used by the GTK tab."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
from pathlib import Path

from core.commands import ASKPASS_HELPER
from core.vpn import VPNService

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
        env = os.environ.copy()
        env["SUDO_ASKPASS"] = ASKPASS_HELPER
        result = subprocess.run(
            argv, text=True, stdin=subprocess.DEVNULL, env=env,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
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


def _vpn_service(executable: str) -> VPNService:
    """Build the same shared lifecycle used by the Connection tab."""
    def runner(args, timeout=25):
        return _run([executable, *args], timeout=timeout)
    return VPNService(runner=runner, cli_path=executable)


def connect() -> tuple[int, str]:
    """Launch VPN safely and confirm the resulting state through CLI status."""
    executable = locate_cli()
    if not executable:
        return 127, "AdGuard VPN CLI не установлен."
    return _vpn_service(executable).connect()


def disconnect() -> tuple[int, str]:
    """Disconnect through the shared lifecycle and verify the resulting state."""
    executable = locate_cli()
    if not executable:
        return 127, "AdGuard VPN CLI не установлен."
    return _vpn_service(executable).disconnect()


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


def _safe_backup_path(path: Path, *, directory: bool, private: bool = False) -> bool:
    """Accept only root-owned, non-writable metadata paths; archives stay root-only."""
    try:
        info = path.lstat()
    except OSError:
        return False
    expected_type = stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)
    if stat.S_ISLNK(info.st_mode) or not expected_type or info.st_uid != 0:
        return False
    if info.st_mode & 0o022:
        return False
    if private and info.st_mode & 0o077:
        return False
    return True


def list_backups_with_status() -> tuple[list[dict], str | None]:
    """Read public backup metadata without administrator authentication.

    Report malformed/unreadable metadata rather than silently presenting an
    empty list when backup records exist. Archives remain root-only.
    """
    directory = BACKUP_METADATA_DIR
    # Path.exists() may return False for permission-denied paths on supported
    # Python versions. That made an inaccessible root-owned directory look
    # exactly like an empty backup directory in the GUI.
    try:
        directory.lstat()
    except FileNotFoundError:
        return [], None
    except OSError as exc:
        return [], "Не удалось проверить каталог резервных копий: " + str(exc)

    # Check every directory traversed by the unprivileged reader. In
    # particular, a mode-0700 state directory must be reported as inaccessible
    # rather than silently treated as an empty list.
    for ancestor in (directory.parent.parent, directory.parent, directory):
        if not _safe_backup_path(ancestor, directory=True):
            return [], (
                "Каталог резервных копий или один из родительских каталогов "
                "имеет небезопасного владельца или права: " + str(ancestor)
            )

    results = []
    skipped = []
    try:
        entries = sorted(directory.glob("*.json"), reverse=True)
    except OSError as exc:
        return [], "Не удалось прочитать список резервных копий: " + str(exc)
    for metadata_path in entries:
        if not _safe_backup_path(metadata_path, directory=False):
            skipped.append(metadata_path.name + " (небезопасный тип, владелец или права)")
            continue
        try:
            if metadata_path.stat().st_size > 65536:
                skipped.append(metadata_path.name + " (слишком большой файл)")
                continue
            item = json.loads(metadata_path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError) as exc:
            skipped.append(metadata_path.name + " (" + str(exc) + ")")
            continue
        if not isinstance(item, dict):
            skipped.append(metadata_path.name + " (ожидался JSON-объект)")
            continue
        backup_id = item.get("id")
        version = item.get("version")
        created_utc = item.get("created_utc")
        archive_name = item.get("archive")
        if (
            not isinstance(backup_id, str)
            or not re.fullmatch(r"[0-9]{8}T[0-9]{12}Z-v[0-9A-Za-z.+_-]+", backup_id)
            or metadata_path.name != f"{backup_id}.json"
            or not isinstance(version, str)
            or not isinstance(created_utc, str)
            or archive_name != f"{backup_id}.tar.gz"
            or not isinstance(item.get("sha256"), str)
            or not re.fullmatch(r"[0-9a-f]{64}", item["sha256"])
        ):
            skipped.append(metadata_path.name + " (поля или идентификатор не соответствуют схеме)")
            continue
        archive = directory / archive_name
        available = _safe_backup_path(archive, directory=False, private=True)
        results.append({
            "id": backup_id, "version": version,
            "created_utc": created_utc, "available": available,
        })
    if not results and skipped:
        return [], "Найдены файлы описания резервных копий, но ни один не прошёл проверку: " + "; ".join(skipped[:5])
    return results, None

def list_backups() -> list[dict]:
    """Backward-compatible metadata listing; archives remain root-only."""
    return list_backups_with_status()[0]
