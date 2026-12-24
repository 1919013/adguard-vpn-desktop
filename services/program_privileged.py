"""Root-only backup, restore and update operations for AdGuard VPN CLI.

Only the vendor's default installation directory is managed. User credentials,
VPN configuration and XDG data are deliberately outside the backup scope.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import pwd
import re
import shutil
import stat
import subprocess
import tarfile
import tempfile
from pathlib import Path, PurePosixPath

INSTALL_DIR = Path("/opt/adguardvpn_cli")
BINARY_NAME = "adguardvpn-cli"
BACKUP_DIR = Path("/var/lib/adguard-vpn-desktop/program-backups")
BACKUP_ID_RE = re.compile(r"^\d{8}T\d{12}Z-v[0-9A-Za-z.+_-]+$")
VERSION_RE = re.compile(r"(?<![0-9])v?([0-9]+\.[0-9]+(?:\.[0-9]+)?(?:[-+][0-9A-Za-z.-]+)?)")


class ProgramHelperError(RuntimeError):
    """A safe program-management operation could not be completed."""


def _run(argv: list[str], *, timeout: int = 300, env: dict | None = None) -> tuple[int, str]:
    try:
        result = subprocess.run(
            argv, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            check=False, timeout=timeout, env=env,
        )
        return int(result.returncode), (result.stdout or "").strip()
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, str(exc)


def _require_root() -> None:
    if os.geteuid() != 0:
        raise ProgramHelperError("Операция требует подтверждения администратора (pkexec).")


def _version_from_output(output: str) -> str:
    match = VERSION_RE.search(output or "")
    return match.group(1) if match else "unknown"


def _check_installation() -> str:
    try:
        root = INSTALL_DIR.lstat()
        binary_path = INSTALL_DIR / BINARY_NAME
        binary = binary_path.lstat()
    except FileNotFoundError as exc:
        raise ProgramHelperError("Не найдена стандартная установка /opt/adguardvpn_cli.") from exc
    if stat.S_ISLNK(root.st_mode) or not stat.S_ISDIR(root.st_mode):
        raise ProgramHelperError("Каталог установки должен быть обычным каталогом, не ссылкой.")
    if stat.S_ISLNK(binary.st_mode) or not stat.S_ISREG(binary.st_mode) or not binary.st_mode & 0o111:
        raise ProgramHelperError("Исполняемый файл AdGuard VPN CLI отсутствует или имеет небезопасный тип.")
    code, output = _run([str(binary_path), "--version"], timeout=15)
    if code != 0:
        raise ProgramHelperError("Не удалось проверить установленный CLI: " + (output or f"код {code}"))
    return _version_from_output(output)


def _ensure_backup_dir() -> None:
    state_dir = BACKUP_DIR.parent
    state_dir.mkdir(mode=0o755, parents=True, exist_ok=True)
    state_metadata = state_dir.lstat()
    if (
        stat.S_ISLNK(state_metadata.st_mode) or not stat.S_ISDIR(state_metadata.st_mode)
        or state_metadata.st_uid != 0 or state_metadata.st_mode & 0o022
    ):
        raise ProgramHelperError("Системный каталог состояния имеет небезопасного владельца или права.")
    os.chmod(state_dir, 0o755)
    BACKUP_DIR.mkdir(mode=0o755, exist_ok=True)
    metadata = BACKUP_DIR.lstat()
    if (
        stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode)
        or metadata.st_uid != 0 or metadata.st_mode & 0o022
    ):
        raise ProgramHelperError("Каталог резервных копий имеет небезопасный тип или владельца.")
    os.chmod(BACKUP_DIR, 0o755)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _backup_current() -> dict:
    _require_root()
    version = _check_installation()
    _ensure_backup_dir()
    timestamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    safe_version = re.sub(r"[^0-9A-Za-z.+_-]", "_", version)
    backup_id = f"{timestamp}-v{safe_version}"
    archive = BACKUP_DIR / f"{backup_id}.tar.gz"
    metadata_path = BACKUP_DIR / f"{backup_id}.json"
    fd, temporary_name = tempfile.mkstemp(prefix=".backup-", suffix=".tar.gz", dir=BACKUP_DIR)
    os.close(fd)
    temporary = Path(temporary_name)
    try:
        with tarfile.open(temporary, "w:gz") as bundle:
            bundle.add(INSTALL_DIR, arcname="adguardvpn_cli", recursive=True)
        with tarfile.open(temporary, "r:gz") as bundle:
            members = bundle.getmembers()
            if not members or not _validate_members(members):
                raise ProgramHelperError("Созданный архив не прошёл проверку структуры.")
        checksum = _sha256(temporary)
        os.chmod(temporary, 0o600)
        os.replace(temporary, archive)
        metadata = {
            "id": backup_id, "version": version,
            "created_utc": timestamp, "sha256": checksum,
            "archive": archive.name, "schema": 1,
        }
        meta_tmp = metadata_path.with_suffix(".json.tmp")
        meta_tmp.write_text(json.dumps(metadata, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
        os.chmod(meta_tmp, 0o644)
        os.replace(meta_tmp, metadata_path)
        return metadata
    finally:
        temporary.unlink(missing_ok=True)


def _validate_members(members: list[tarfile.TarInfo]) -> bool:
    """Reject traversal, absolute paths, escaping links and special files."""
    for member in members:
        name = PurePosixPath(member.name)
        if name.is_absolute() or not name.parts or name.parts[0] != "adguardvpn_cli":
            return False
        if any(part in {"", ".", ".."} for part in name.parts):
            return False
        if not (member.isdir() or member.isfile() or member.issym()):
            return False
        if member.issym():
            target = PurePosixPath(member.linkname)
            if target.is_absolute():
                return False
            stack = list(name.parent.parts)
            for part in target.parts:
                if part in {"", "."}:
                    continue
                if part == "..":
                    if not stack:
                        return False
                    stack.pop()
                else:
                    stack.append(part)
            if not stack or stack[0] != "adguardvpn_cli":
                return False
    return True


def _list_backups() -> list[dict]:
    if not BACKUP_DIR.exists():
        return []
    metadata = BACKUP_DIR.lstat()
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
        raise ProgramHelperError("Каталог резервных копий имеет небезопасный тип.")
    results = []
    for item in sorted(BACKUP_DIR.glob("*.json"), reverse=True):
        try:
            if item.is_symlink() or not item.is_file():
                continue
            data = json.loads(item.read_text(encoding="utf-8"))
            backup_id = data.get("id")
            archive_name = data.get("archive")
            if (
                data.get("schema") != 1
                or not isinstance(backup_id, str) or not BACKUP_ID_RE.fullmatch(backup_id)
                or archive_name != f"{backup_id}.tar.gz"
                or item.name != f"{backup_id}.json"
                or not isinstance(data.get("version"), str)
                or not isinstance(data.get("sha256"), str)
                or not re.fullmatch(r"[0-9a-f]{64}", data["sha256"])
            ):
                continue
            archive = BACKUP_DIR / archive_name
            if archive.is_symlink() or not archive.is_file():
                data["available"] = False
            else:
                data["available"] = True
            results.append(data)
        except (OSError, ValueError, TypeError):
            continue
    return results


def _backup_path_is_safe(path: Path, *, directory: bool) -> bool:
    """Check root ownership, ordinary file type and non-writable public paths."""
    try:
        info = path.lstat()
    except OSError:
        return False
    expected = stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)
    if stat.S_ISLNK(info.st_mode) or not expected or info.st_uid != 0:
        return False
    if info.st_mode & 0o022:
        return False
    if not directory and path.name.endswith(".tar.gz") and info.st_mode & 0o077:
        return False
    return True


def _list_backup_metadata() -> dict:
    """Return a validated metadata-only view without exposing archive bytes.

    This operation is invoked through a dedicated Polkit action that permits
    active desktop users without an authentication prompt. It is deliberately
    read-only: unlike backup creation, it never repairs/chmods directories.
    """
    _require_root()
    # Check every path component without following symlinks. Missing storage is
    # a legitimate empty state; unsafe ownership/modes are reported explicitly.
    for directory in (Path("/var"), Path("/var/lib"), BACKUP_DIR.parent, BACKUP_DIR):
        try:
            directory.lstat()
        except FileNotFoundError:
            return {"backups": [], "warnings": []}
        except OSError as exc:
            raise ProgramHelperError(f"Не удалось проверить {directory}: {exc}") from exc
        if not _backup_path_is_safe(directory, directory=True):
            raise ProgramHelperError(
                f"Каталог {directory} имеет небезопасный тип, владельца или права."
            )

    visible = []
    warnings = []
    try:
        entries = sorted(BACKUP_DIR.iterdir(), key=lambda item: item.name, reverse=True)
    except OSError as exc:
        raise ProgramHelperError(f"Не удалось прочитать каталог резервных копий: {exc}") from exc

    for item in entries:
        if not item.name.endswith(".json"):
            continue
        try:
            metadata_stat = item.lstat()
            if (
                not _backup_path_is_safe(item, directory=False)
                or metadata_stat.st_size > 65536
            ):
                warnings.append(item.name + " (небезопасный файл метаданных)")
                continue
            data = json.loads(item.read_text(encoding="utf-8"))
            backup_id = data.get("id") if isinstance(data, dict) else None
            archive_name = data.get("archive") if isinstance(data, dict) else None
            if (
                not isinstance(backup_id, str) or not BACKUP_ID_RE.fullmatch(backup_id)
                or item.name != f"{backup_id}.json"
                or data.get("schema") != 1
                or archive_name != f"{backup_id}.tar.gz"
                or not isinstance(data.get("version"), str)
                or not isinstance(data.get("created_utc"), str)
                or not isinstance(data.get("sha256"), str)
                or not re.fullmatch(r"[0-9a-f]{64}", data["sha256"])
            ):
                warnings.append(item.name + " (некорректные поля метаданных)")
                continue
            archive = BACKUP_DIR / archive_name
            try:
                archive_stat = archive.lstat()
                available = _backup_path_is_safe(archive, directory=False)
            except FileNotFoundError:
                available = False
            visible.append({
                "id": backup_id,
                "version": data["version"],
                "created_utc": data["created_utc"],
                "available": available,
            })
        except (OSError, ValueError, TypeError) as exc:
            warnings.append(item.name + " (" + str(exc) + ")")
    return {"backups": visible, "warnings": warnings}


def _verify_archive(backup_id: str) -> tuple[Path, dict]:
    _ensure_backup_dir()
    if not isinstance(backup_id, str) or not BACKUP_ID_RE.fullmatch(backup_id):
        raise ProgramHelperError("Недопустимый идентификатор резервной копии.")
    metadata_path = BACKUP_DIR / f"{backup_id}.json"
    archive = BACKUP_DIR / f"{backup_id}.tar.gz"
    if metadata_path.is_symlink() or archive.is_symlink():
        raise ProgramHelperError("Резервная копия не должна быть символической ссылкой.")
    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ProgramHelperError("Не удалось прочитать описание резервной копии.") from exc
    if metadata.get("id") != backup_id or metadata.get("archive") != archive.name:
        raise ProgramHelperError("Описание резервной копии не соответствует её имени.")
    if not archive.is_file() or _sha256(archive) != metadata.get("sha256"):
        raise ProgramHelperError("Архив отсутствует или контрольная сумма не совпадает.")
    try:
        with tarfile.open(archive, "r:gz") as bundle:
            members = bundle.getmembers()
            if not members or not _validate_members(members):
                raise ProgramHelperError("Архив содержит небезопасные пути или типы файлов.")
            if not any(m.name == "adguardvpn_cli/adguardvpn-cli" and m.isfile() for m in members):
                raise ProgramHelperError("В архиве отсутствует исполняемый файл CLI.")
    except (tarfile.TarError, OSError) as exc:
        raise ProgramHelperError("Архив повреждён или не читается.") from exc
    return archive, metadata


def _active_cli_processes(proc_root: Path = Path("/proc")) -> list[str]:
    """Return unique PIDs whose executable or argv[0] is the vendor CLI."""
    found = set()
    try:
        entries = list(proc_root.iterdir())
    except OSError as exc:
        raise ProgramHelperError("Не удалось проверить процессы CLI: " + str(exc)) from exc
    for entry in entries:
        if not entry.name.isdigit():
            continue
        try:
            executable = os.readlink(entry / "exe")
        except OSError:
            executable = ""
        try:
            raw = (entry / "cmdline").read_bytes()
        except OSError:
            raw = b""
        argv = [part.decode("utf-8", "replace") for part in raw.split(b"\0") if part]
        argv0 = Path(argv[0]).name if argv else ""
        executable_name = Path(executable.removesuffix(" (deleted)")).name if executable else ""
        if executable_name == BINARY_NAME or argv0 == BINARY_NAME:
            found.add(entry.name)
    return sorted(found, key=int)


def _tun_interfaces() -> list[str]:
    code, output = _run(["ip", "-j", "link", "show"], timeout=8)
    if code:
        raise ProgramHelperError("Не удалось проверить сетевые интерфейсы: " + (output or str(code)))
    try:
        links = json.loads(output or "[]")
    except (ValueError, TypeError) as exc:
        raise ProgramHelperError("Команда ip вернула некорректный список интерфейсов.") from exc
    if not isinstance(links, list):
        raise ProgramHelperError("Команда ip вернула неожиданный список интерфейсов.")
    return sorted({
        str(item.get("ifname")) for item in links
        if isinstance(item, dict) and isinstance(item.get("ifname"), str)
        and item["ifname"].startswith("tun")
    })


def _routes_using_tun() -> list[str]:
    code, output = _run(["ip", "-j", "route", "show", "table", "all"], timeout=8)
    if code:
        raise ProgramHelperError("Не удалось проверить маршруты VPN: " + (output or str(code)))
    try:
        routes = json.loads(output or "[]")
    except (ValueError, TypeError) as exc:
        raise ProgramHelperError("Команда ip вернула некорректный список маршрутов.") from exc
    if not isinstance(routes, list):
        raise ProgramHelperError("Команда ip вернула неожиданный список маршрутов.")
    # Many IPv4/IPv6 routes may share one TUN device; report each interface once.
    return sorted({
        str(route.get("dev")) for route in routes
        if isinstance(route, dict) and isinstance(route.get("dev"), str)
        and route["dev"].startswith("tun")
    })


def _cli_status_as_requesting_user() -> tuple[int, str]:
    """Read the VPN status in the desktop user's CLI context, not root's."""
    uid_text = os.environ.get("PKEXEC_UID", "")
    if not uid_text.isdigit():
        return 1, "Polkit не передал UID пользователя; состояние VPN неизвестно."
    uid = int(uid_text)
    try:
        account = pwd.getpwuid(uid)
    except KeyError:
        return 1, "Не удалось определить учётную запись пользователя, запросившего операцию."
    executable = str(INSTALL_DIR / BINARY_NAME)
    if uid == 0:
        return _run([executable, "status"], timeout=15)
    runuser = shutil.which("runuser")
    if not runuser:
        return 127, "Не найдена runuser; невозможно проверить VPN в пользовательском контексте."
    runtime_dir = f"/run/user/{uid}"
    command = [
        runuser, "-u", account.pw_name, "--", "env",
        f"HOME={account.pw_dir}",
        f"XDG_DATA_HOME={account.pw_dir}/.local/share",
        f"XDG_RUNTIME_DIR={runtime_dir}",
        f"DBUS_SESSION_BUS_ADDRESS=unix:path={runtime_dir}/bus",
        "PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
        executable, "status",
    ]
    return _run(command, timeout=15)


def _require_disconnected() -> None:
    code, status = _cli_status_as_requesting_user()
    clean = (status or "").strip()
    if code == 0 and clean:
        if re.search(r"(?im)^\s*connected\s+to\b", clean):
            raise ProgramHelperError("Сначала отключите VPN через вкладку «Подключение», затем повторите операцию.")
        if re.search(r"(?i)\b(disconnected|not connected)\b", clean):
            return
        if not re.search(r"(?i)not logged in|you are not logged in", clean):
            raise ProgramHelperError(
                "CLI вернул неизвестное состояние VPN; обновление или восстановление отменено: " + clean
            )
    elif not re.search(r"(?i)not logged in|you are not logged in", clean):
        raise ProgramHelperError(
            "Не удалось достоверно проверить состояние VPN; обновление или восстановление отменено. "
            + (clean or f"Код CLI: {code}")
        )

    # A logged-out CLI cannot answer status. Prove the runtime is absent independently.
    processes = _active_cli_processes()
    interfaces = _tun_interfaces()
    routes = _routes_using_tun()
    if processes or interfaces or routes:
        evidence = []
        if processes:
            evidence.append("процессы CLI: " + ", ".join(processes))
        if interfaces:
            evidence.append("TUN-интерфейсы: " + ", ".join(interfaces))
        if routes:
            evidence.append("маршруты через TUN: " + ", ".join(routes))
        raise ProgramHelperError(
            "Состояние VPN нельзя считать отключённым: обнаружены " + "; ".join(evidence)
            + ". Отключите VPN и повторите операцию."
        )


def _restore(backup_id: str) -> dict:
    _require_root()
    archive, metadata = _verify_archive(backup_id)
    if not INSTALL_DIR.exists():
        raise ProgramHelperError("Текущая установка отсутствует; автоматическое восстановление в пустой каталог запрещено.")
    current_version = _check_installation()
    # Fail closed if the CLI cannot prove that the VPN is disconnected.
    _require_disconnected()
    _ensure_backup_dir()
    # Preserve the current installation as an automatic rollback point.
    rollback = _backup_current()
    with tempfile.TemporaryDirectory(prefix=".restore-", dir=str(INSTALL_DIR.parent)) as temp_name:
        temp_root = Path(temp_name)
        try:
            with tarfile.open(archive, "r:gz") as bundle:
                members = bundle.getmembers()
                if not _validate_members(members):
                    raise ProgramHelperError("Архив не прошёл повторную проверку структуры.")
                bundle.extractall(temp_root, members=members, filter="data")
            candidate = temp_root / "adguardvpn_cli"
            binary = candidate / BINARY_NAME
            if candidate.is_symlink() or not candidate.is_dir() or binary.is_symlink() or not binary.is_file():
                raise ProgramHelperError("Восстановленная структура установки некорректна.")
            if not binary.stat().st_mode & 0o111:
                raise ProgramHelperError("В архиве CLI не имеет права на исполнение.")
            code, output = _run([str(binary), "--version"], timeout=15)
            if code != 0:
                raise ProgramHelperError("Восстановленная версия не запускается: " + (output or str(code)))
            restored_version = _version_from_output(output)
            if restored_version != metadata.get("version"):
                raise ProgramHelperError("Версия в архиве не совпадает с метаданными резервной копии.")
            displaced = INSTALL_DIR.parent / f".{INSTALL_DIR.name}.previous-{os.getpid()}"
            if displaced.exists() or displaced.is_symlink():
                raise ProgramHelperError("Найдена незавершённая предыдущая операция восстановления; автоматическая замена отменена.")
            os.replace(INSTALL_DIR, displaced)
            try:
                os.replace(candidate, INSTALL_DIR)
                code, output = _run([str(INSTALL_DIR / BINARY_NAME), "--version"], timeout=15)
                if code != 0 or _version_from_output(output) != restored_version:
                    raise ProgramHelperError("Проверка после установки восстановленной версии не пройдена.")
            except Exception:
                if INSTALL_DIR.exists():
                    shutil.rmtree(INSTALL_DIR)
                os.replace(displaced, INSTALL_DIR)
                raise
            shutil.rmtree(displaced)
            return {
                "restored": True, "version": restored_version,
                "previous_version": current_version, "rollback_backup": rollback["id"],
            }
        except (tarfile.TarError, OSError) as exc:
            raise ProgramHelperError(f"Не удалось безопасно восстановить резервную копию: {exc}") from exc


def _update() -> dict:
    _require_root()
    _check_installation()
    _require_disconnected()
    # Keep a known-good copy before the vendor updater replaces installation files.
    backup_before_update = _backup_current()
    uid_text = os.environ.get("PKEXEC_UID", "")
    if not uid_text.isdigit():
        raise ProgramHelperError("Не удалось определить пользователя, запустившего pkexec.")
    try:
        account = pwd.getpwuid(int(uid_text))
    except KeyError as exc:
        raise ProgramHelperError("Учётная запись пользователя не найдена.") from exc
    env = os.environ.copy()
    env.update({"HOME": account.pw_dir, "USER": account.pw_name, "LOGNAME": account.pw_name})
    code, output = _run([str(INSTALL_DIR / BINARY_NAME), "update", "-y"], timeout=900, env=env)
    if code != 0:
        raise ProgramHelperError(output or f"Обновление завершилось с кодом {code}.")
    version = _check_installation()
    return {
        "updated": version != backup_before_update["version"],
        "version": version, "previous_version": backup_before_update["version"], "output": output,
        "backup_before_update": backup_before_update["id"],
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="adguard-vpn-desktop-program-helper")
    sub = parser.add_subparsers(dest="operation", required=True)
    sub.add_parser("prepare")
    sub.add_parser("list")
    sub.add_parser("backup")
    sub.add_parser("update")
    restore = sub.add_parser("restore")
    restore.add_argument("--id", required=True)
    args = parser.parse_args(argv)
    try:
        if args.operation == "prepare":
            _require_root()
            _ensure_backup_dir()
            result = {"prepared": True, "backup_directory": str(BACKUP_DIR)}
        elif args.operation == "list":
            result = _list_backup_metadata()
        elif args.operation == "backup":
            result = _backup_current()
        elif args.operation == "update":
            result = _update()
        else:
            result = _restore(args.id)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0
    except ProgramHelperError as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
