"""Safely migrate the known legacy per-user Cinnamon launcher override."""
from __future__ import annotations

import configparser
import os
import pwd
import shutil
import subprocess
import stat
from pathlib import Path
from typing import Iterable

LEGACY_NAME = "adguard-vpn-desktop.desktop"
BACKUP_NAME = "adguard-vpn-desktop.desktop.legacy.bak"
MAX_DESKTOP_BYTES = 256 * 1024
_DIRECTORY_FLAGS = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
_FILE_FLAGS = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)


def _open_user_applications(home: str, uid: int) -> tuple[int, str] | tuple[None, str]:
    """Open the applications directory through no-follow directory descriptors."""
    if (
        not os.path.isabs(home) or ".." in Path(home).parts
        or os.path.realpath(home) != os.path.normpath(home)
    ):
        return None, "invalid-or-symlink-home-path"
    try:
        home_fd = os.open(home, _DIRECTORY_FLAGS)
    except OSError:
        return None, "unsafe-or-missing-home"
    opened = []
    try:
        if os.fstat(home_fd).st_uid != uid:
            return None, "home-owner-mismatch"
        current = home_fd
        for component in (".local", "share", "applications"):
            try:
                next_fd = os.open(component, _DIRECTORY_FLAGS, dir_fd=current)
            except OSError:
                return None, "missing-or-symlink-directory"
            if os.fstat(next_fd).st_uid != uid:
                os.close(next_fd)
                return None, "directory-owner-mismatch"
            opened.append(next_fd)
            current = next_fd
        final_fd = opened[-1]
        for descriptor in opened[:-1]:
            os.close(descriptor)
        opened = []
        return final_fd, "ok"
    finally:
        for descriptor in opened:
            try:
                os.close(descriptor)
            except OSError:
                pass
        os.close(home_fd)


def _is_legacy_conflict(text: str) -> bool:
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        parser.read_string(text)
        entry = parser["Desktop Entry"]
    except (configparser.Error, KeyError):
        return False
    name = entry.get("Name", "").strip().casefold()
    terminal = entry.get("Terminal", "false").strip().casefold()
    command = entry.get("Exec", "").strip().split()
    executable = Path(command[0]).name if command else ""
    return (
        name in {"adguard vpn desktop", "adguard vpn"}
        and executable in {"adguard-vpn-desktop", "python3"}
        and terminal in {"true", "1", "yes"}
    )


def _migrate_one_user(user, *, update_database: bool) -> dict:
    home = user.pw_dir
    uid = user.pw_uid
    if not home or home in {"/", "/nonexistent"}:
        return {"user": user.pw_name, "status": "skipped-invalid-home"}
    directory_fd, reason = _open_user_applications(home, uid)
    if directory_fd is None:
        return {"user": user.pw_name, "status": "skipped-" + reason}
    try:
        try:
            file_fd = os.open(LEGACY_NAME, _FILE_FLAGS, dir_fd=directory_fd)
        except FileNotFoundError:
            return {"user": user.pw_name, "status": "no-legacy-launcher"}
        except OSError:
            return {"user": user.pw_name, "status": "skipped-symlink-or-unreadable-launcher"}
        try:
            metadata = os.fstat(file_fd)
            if not stat.S_ISREG(metadata.st_mode) or metadata.st_uid != uid:
                return {"user": user.pw_name, "status": "skipped-unsafe-launcher"}
            if metadata.st_size > MAX_DESKTOP_BYTES:
                return {"user": user.pw_name, "status": "skipped-oversized-launcher"}
            chunks = []
            remaining = MAX_DESKTOP_BYTES + 1
            while remaining:
                chunk = os.read(file_fd, min(65536, remaining))
                if not chunk:
                    break
                chunks.append(chunk)
                remaining -= len(chunk)
            try:
                content = b"".join(chunks).decode("utf-8")
            except UnicodeDecodeError:
                return {"user": user.pw_name, "status": "skipped-invalid-encoding"}
        finally:
            os.close(file_fd)

        if not _is_legacy_conflict(content):
            return {"user": user.pw_name, "status": "unrelated-or-already-correct"}
        try:
            os.stat(BACKUP_NAME, dir_fd=directory_fd, follow_symlinks=False)
            return {"user": user.pw_name, "status": "backup-exists-conflict-left-in-place"}
        except FileNotFoundError:
            pass
        try:
            os.rename(
                LEGACY_NAME, BACKUP_NAME,
                src_dir_fd=directory_fd, dst_dir_fd=directory_fd,
            )
        except OSError as exc:
            return {"user": user.pw_name, "status": "migration-failed", "detail": str(exc)}

        result = {"user": user.pw_name, "status": "migrated", "backup": str(Path(home) / ".local/share/applications" / BACKUP_NAME)}
        if update_database and shutil.which("update-desktop-database") and shutil.which("runuser"):
            database = subprocess.run(
                ["runuser", "-u", user.pw_name, "--", "update-desktop-database",
                 str(Path(home) / ".local/share/applications")],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                timeout=10, check=False,
            )
            if database.returncode:
                result["database_warning"] = (database.stdout or "update-desktop-database failed").strip()
        return result
    finally:
        os.close(directory_fd)


def migrate_user_launchers(users: Iterable | None = None, *, update_database: bool = True) -> list[dict]:
    """Migrate only known Terminal=true ADGuard overrides for local desktop users."""
    if users is None:
        local_names = set()
        try:
            for line in Path("/etc/passwd").read_text(encoding="utf-8").splitlines():
                fields = line.split(":")
                if fields and fields[0]:
                    local_names.add(fields[0])
        except OSError:
            return [{"status": "cannot-read-local-passwd"}]
        users = [user for user in pwd.getpwall() if user.pw_name in local_names]
    results = []
    for user in users:
        if getattr(user, "pw_uid", 0) < 1000:
            continue
        result = _migrate_one_user(user, update_database=update_database)
        if result["status"] != "no-legacy-launcher":
            results.append(result)
    return results
