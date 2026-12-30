"""Shared, root-owned helper for concurrent per-application split-tunnel scopes.

All protected scopes share one nftables output chain, fwmark, policy-routing
rule and durable state file. The installed pkexec entry point invokes this
module's fixed CLI; it never accepts arbitrary shell commands.
"""
from __future__ import annotations

import argparse
import fcntl
import ipaddress
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import threading
from contextlib import contextmanager
from functools import wraps
from pathlib import Path
from typing import Callable

STATE_DIR = Path("/var/lib/adguard-vpn-desktop")
STATE_FILE = STATE_DIR / "split-tunnel.json"
NFT_TABLE = "adguard_vpn_desktop"
NFT_CHAIN = "app_output"
SCOPE_RE = re.compile(r"^[A-Za-z0-9_.@:-]+\.scope$")
DEFAULT_MARK = 0xAD61


class HelperError(RuntimeError):
    """A safe split-tunnel operation could not be completed."""


def _run(argv: list[str], *, input_text: str | None = None,
         runner: Callable = subprocess.run) -> tuple[int, str]:
    try:
        result = runner(
            argv, input=input_text, text=True, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, check=False, timeout=10,
        )
        return int(result.returncode), (result.stdout or "").strip()
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, str(exc)


def _validate_cgroup_path(cgroup_path: str, scope: str, level: int) -> tuple[str, ...]:
    if not isinstance(cgroup_path, str) or not cgroup_path.startswith("/") or len(cgroup_path) > 4096:
        raise HelperError("Недопустимый абсолютный путь cgroup v2.")
    parts = tuple(part for part in cgroup_path.split("/") if part)
    if (
        len(parts) != level or not parts or parts[0] != "user.slice"
        or parts[-1] != scope or any(part in {".", ".."} for part in parts)
    ):
        raise HelperError("Путь cgroup v2 не соответствует уровню и имени scope.")
    if any(not re.fullmatch(r"[A-Za-z0-9_.@:-]+", part) for part in parts):
        raise HelperError("Путь cgroup v2 содержит недопустимые компоненты.")
    return parts


def _cgroup_has_processes(cgroup_path: str, cgroup_root: Path = Path("/sys/fs/cgroup")) -> bool:
    root = Path(cgroup_root)
    target = root.joinpath(*_validate_cgroup_path(
        cgroup_path, Path(cgroup_path).name, len([p for p in cgroup_path.split("/") if p])
    ))
    try:
        if not target.exists():
            return False
        if target.is_symlink() or not target.is_dir():
            raise HelperError("Каталог cgroup scope имеет небезопасный тип.")
        process_files = list(target.rglob("cgroup.procs"))
        if not process_files:
            raise HelperError("Не удалось обнаружить cgroup.procs; правила оставлены для безопасности.")
        for process_file in process_files:
            try:
                if any(line.strip().isdigit() for line in process_file.read_text(encoding="ascii").splitlines()):
                    return True
            except OSError as exc:
                raise HelperError(f"Не удалось проверить активность cgroup: {exc}") from exc
        return False
    except OSError as exc:
        raise HelperError(f"Не удалось проверить каталог cgroup: {exc}") from exc


def _validate(scope: str, level: int, table: int, mark: int, priority: int) -> None:
    if not isinstance(scope, str) or not SCOPE_RE.fullmatch(scope):
        raise HelperError("Недопустимое имя systemd scope.")
    if not isinstance(level, int) or not 1 <= level <= 32:
        raise HelperError("Недопустимый уровень cgroup v2.")
    if not isinstance(table, int) or not 1 <= table <= 2**31 - 1:
        raise HelperError("Недопустимая таблица маршрутизации.")
    if not isinstance(mark, int) or not 0 < mark <= 0xFFFFFFFF:
        raise HelperError("Недопустимая метка пакета.")
    if not isinstance(priority, int) or not 1 <= priority <= 2**31 - 1:
        raise HelperError("Недопустимый приоритет ip rule.")




def _serialized(method):
    """Serialize helper operations across threads and separate pkexec processes."""
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        with self._operation_lock():
            return method(self, *args, **kwargs)
    return wrapped


def _normalise_state(state: dict) -> dict:
    """Read both v1 single-scope state and the v2 multi-scope format."""
    if not isinstance(state, dict) or state.get("owner") != "adguard-vpn-desktop":
        raise HelperError("Файл состояния не принадлежит ADGuard VPN Desktop.")
    if state.get("version") == 2:
        scopes = state.get("scopes")
        if not isinstance(scopes, list) or not scopes:
            raise HelperError("Список scopes в состоянии повреждён или пуст.")
        seen = set()
        for item in scopes:
            if not isinstance(item, dict):
                raise HelperError("Запись scope в состоянии имеет неверный формат.")
            _validate(item.get("scope"), item.get("level"), state.get("table"), state.get("mark"), state.get("priority"))
            _validate_cgroup_path(item.get("cgroup_path"), item["scope"], item["level"])
            if item["scope"] in seen:
                raise HelperError("В состоянии обнаружены повторяющиеся scopes.")
            seen.add(item["scope"])
        return state
    legacy = dict(state)
    scope, level, cgroup_path = legacy.get("scope"), legacy.get("level"), legacy.get("cgroup_path")
    _validate(scope, level, legacy.get("table"), legacy.get("mark"), legacy.get("priority"))
    _validate_cgroup_path(cgroup_path, scope, level)
    legacy["version"] = 2
    legacy["scopes"] = [{"scope": scope, "level": level, "cgroup_path": cgroup_path}]
    legacy.pop("scope", None)
    legacy.pop("level", None)
    legacy.pop("cgroup_path", None)
    return legacy


class SplitTunnelPrivilegedHelper:
    """Apply/remove only helper-owned objects, with rollback on partial failure."""

    def __init__(self, state_file: Path = STATE_FILE, runner: Callable = subprocess.run,
                 euid: Callable[[], int] = os.geteuid,
                 which: Callable[[str], str | None] = shutil.which,
                 cgroup_root: Path = Path("/sys/fs/cgroup")):
        self.state_file = Path(state_file)
        self.runner = runner
        self.euid = euid
        self.which = which
        self.cgroup_root = Path(cgroup_root)
        self.expected_uid: int | None = None
        self._mutex = threading.RLock()
        self._lock_local = threading.local()


    @contextmanager
    def _operation_lock(self):
        """Use flock as the cross-process lock; RLock makes nested helper calls safe."""
        with self._mutex:
            depth = getattr(self._lock_local, "depth", 0)
            if depth:
                self._lock_local.depth = depth + 1
                try:
                    yield
                finally:
                    self._lock_local.depth -= 1
                return
            self.state_file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            try:
                parent_info = self.state_file.parent.lstat()
            except OSError as exc:
                raise HelperError(f"Не удалось проверить каталог блокировки: {exc}") from exc
            if not stat.S_ISDIR(parent_info.st_mode) or stat.S_ISLNK(parent_info.st_mode) or parent_info.st_mode & 0o077:
                raise HelperError("Каталог блокировки должен быть обычным закрытым каталогом с правами 0700.")
            if self.expected_uid is not None and os.geteuid() == 0 and parent_info.st_uid != 0:
                raise HelperError("Каталог состояния должен принадлежать root.")
            lock_path = self.state_file.with_name(self.state_file.name + ".lock")
            flags = os.O_CREAT | os.O_RDWR
            if hasattr(os, "O_NOFOLLOW"):
                flags |= os.O_NOFOLLOW
            try:
                fd = os.open(lock_path, flags, 0o600)
                lock_info = os.fstat(fd)
                if not stat.S_ISREG(lock_info.st_mode):
                    raise HelperError("Файл блокировки имеет небезопасный тип.")
                os.fchmod(fd, 0o600)
                fcntl.flock(fd, fcntl.LOCK_EX)
            except OSError as exc:
                raise HelperError(f"Не удалось заблокировать состояние маршрутизации: {exc}") from exc
            self._lock_local.depth = 1
            try:
                yield
            finally:
                self._lock_local.depth = 0
                try:
                    fcntl.flock(fd, fcntl.LOCK_UN)
                finally:
                    os.close(fd)

    def _validate_requested_owner(self, cgroup_path: str, *, require_exists: bool = True) -> None:
        """Bind pkexec requests to the invoking user's systemd cgroup tree."""
        if self.expected_uid is None:
            return
        uid = str(self.expected_uid)
        parts = _validate_cgroup_path(cgroup_path, Path(cgroup_path).name, len([p for p in cgroup_path.split("/") if p]))
        if f"user-{uid}.slice" not in parts or f"user@{uid}.service" not in parts:
            raise HelperError("Запрошенный cgroup не принадлежит пользовательской сессии, запросившей действие.")
        target = self.cgroup_root.joinpath(*parts)
        current = self.cgroup_root
        try:
            for part in parts:
                current = current / part
                try:
                    info = current.lstat()
                except FileNotFoundError:
                    if require_exists:
                        raise HelperError("Запрошенный cgroup scope больше не существует.")
                    return
                if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
                    raise HelperError("Путь cgroup содержит небезопасный компонент.")
        except OSError as exc:
            raise HelperError(f"Не удалось проверить cgroup пользовательской сессии: {exc}") from exc
        if require_exists and not target.exists():
            raise HelperError("Запрошенный cgroup scope больше не существует.")

    def _cleanup_legacy_scopes(self) -> None:
        """Safely retire per-app tables left by the 0.2.29 helper before shared-policy use."""
        legacy_dir = self.state_file.parent / "split-tunnel-apps"
        try:
            directory_info = legacy_dir.lstat()
        except FileNotFoundError:
            directory_info = None
        except OSError as exc:
            raise HelperError(f"Не удалось проверить каталог старых split-tunnel состояний: {exc}") from exc

        state_files = []
        if directory_info is not None:
            if (not stat.S_ISDIR(directory_info.st_mode) or stat.S_ISLNK(directory_info.st_mode)
                    or directory_info.st_uid != self.euid() or directory_info.st_mode & 0o077):
                raise HelperError("Каталог старых split-tunnel состояний имеет небезопасного владельца или права.")
            if self.expected_uid is None:
                raise HelperError("Для миграции старых scope требуется проверенный PKEXEC_UID.")

            from services.multi_app_split_tunnel_privileged import (
                MultiApplicationSplitTunnelHelper, state_path_for_scope,
            )

            legacy = MultiApplicationSplitTunnelHelper(
                state_dir=legacy_dir, runner=self.runner, euid=self.euid,
                owner_uid=self.euid, caller_uid=lambda: int(self.expected_uid),
                which=self.which, cgroup_root=self.cgroup_root,
            )
            state_files = sorted(legacy_dir.glob("*.json"))
        for state_path in state_files:
            try:
                metadata = state_path.lstat()
            except OSError as exc:
                raise HelperError(f"Не удалось проверить старое состояние {state_path.name}: {exc}") from exc
            if (not stat.S_ISREG(metadata.st_mode) or stat.S_ISLNK(metadata.st_mode)
                    or metadata.st_uid != self.euid() or metadata.st_mode & 0o077):
                raise HelperError("Старый файл split-tunnel состояния имеет небезопасный тип, владельца или права.")
            try:
                payload = json.loads(state_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise HelperError(f"Старое split-tunnel состояние повреждено: {exc}") from exc
            if (not isinstance(payload, dict)
                    or payload.get("owner") != "adguard-vpn-desktop"
                    or payload.get("uid") != self.expected_uid
                    or not isinstance(payload.get("scope"), str)):
                raise HelperError("Старое split-tunnel состояние не прошло проверку владельца и scope.")
            scope = payload["scope"]
            expected_path = state_path_for_scope(scope, legacy_dir, self.expected_uid)
            if state_path != expected_path:
                raise HelperError("Имя старого файла состояния не соответствует UID и systemd scope.")
            try:
                result = legacy.remove(scope=scope, allow_running=False)
            except Exception as exc:
                raise HelperError(
                    f"Найден старый защищённый scope {scope}. Закройте соответствующее приложение "
                    f"и повторите запуск; старые правила не изменены: {exc}"
                ) from exc
            if not isinstance(result, dict) or result.get("removed") is not True:
                raise HelperError(f"Не подтверждено удаление старого scope {scope}.")

        code, output = _run(["nft", "list", "tables"], runner=self.runner)
        if code:
            raise HelperError("Не удалось проверить оставшиеся старые nftables-таблицы: " + (output or "ошибка nft"))
        orphaned = [
            line.strip() for line in output.splitlines()
            if re.fullmatch(r"table inet adguard_app_[A-Za-z0-9]+", line.strip())
        ]
        if orphaned:
            raise HelperError(
                "Обнаружены старые per-app nftables-таблицы без проверенного файла состояния; "
                "они не изменены: " + ", ".join(orphaned[:5])
            )

    def _exec(self, argv: list[str], input_text: str | None = None) -> None:
        code, output = _run(argv, input_text=input_text, runner=self.runner)
        if code:
            raise HelperError(output or f"Команда завершилась с кодом {code}: {argv[0]}")

    def _read_state(self) -> dict | None:
        try:
            metadata = self.state_file.lstat()
        except FileNotFoundError:
            return None
        except OSError as exc:
            raise HelperError(f"Не удалось проверить файл состояния: {exc}") from exc
        if not stat.S_ISREG(metadata.st_mode) or stat.S_ISLNK(metadata.st_mode):
            raise HelperError("Файл состояния должен быть обычным файлом, не ссылкой.")
        if metadata.st_mode & 0o077:
            raise HelperError("Права файла состояния слишком широкие; ожидается доступ только владельцу.")
        try:
            data = json.loads(self.state_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise HelperError(f"Файл состояния повреждён: {exc}") from exc
        if not isinstance(data, dict) or data.get("owner") != "adguard-vpn-desktop":
            raise HelperError("Файл состояния не принадлежит ADGuard VPN Desktop.")
        return data

    def _write_state(self, data: dict) -> None:
        self.state_file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        try:
            directory = self.state_file.parent.lstat()
        except OSError as exc:
            raise HelperError(f"Не удалось проверить каталог состояния: {exc}") from exc
        if not stat.S_ISDIR(directory.st_mode) or stat.S_ISLNK(directory.st_mode):
            raise HelperError("Каталог состояния не должен быть символической ссылкой.")
        if directory.st_mode & 0o077:
            raise HelperError("Каталог состояния доступен посторонним; требуются права 0700.")
        fd, temporary = tempfile.mkstemp(prefix=".split-tunnel-", dir=self.state_file.parent)
        try:
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(data, stream, ensure_ascii=False, sort_keys=True)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.state_file)
            os.chmod(self.state_file, 0o600)
        finally:
            try:
                os.unlink(temporary)
            except FileNotFoundError:
                pass

    @_serialized
    def apply(self, *, scope: str, level: int, table: int, cgroup_path: str,
              tunnel_interface: str, dns_servers: list[str] | tuple[str, ...],
              mark: int = DEFAULT_MARK, priority: int = 1061) -> dict:
        if self.euid() != 0:
            raise HelperError("Для изменения nftables и ip rule нужны права root.")
        _validate(scope, level, table, mark, priority)
        _validate_cgroup_path(cgroup_path, scope, level)
        self._validate_requested_owner(cgroup_path)
        if not isinstance(tunnel_interface, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,15}", tunnel_interface):
            raise HelperError("Недопустимое имя TUN-интерфейса.")
        try:
            dns_servers = sorted({str(ipaddress.ip_address(item)) for item in dns_servers})
        except (TypeError, ValueError) as exc:
            raise HelperError("Список DNS-серверов содержит некорректный IP-адрес.") from exc
        if not dns_servers:
            raise HelperError("Для DNS-защиты требуется хотя бы один проверенный DNS-сервер.")
        existing_state = self._read_state()
        if existing_state is not None:
            # Recover only stale helper-owned state. Active scopes make remove()
            # fail closed, so a second GUI process cannot tear down live routing.
            self.remove()
            if self._read_state() is not None:
                raise HelperError("Предыдущее состояние маршрутизации не удалось безопасно очистить.")
        else:
            self._cleanup_legacy_scopes()
        # Refuse to adopt or overwrite any pre-existing nft table.
        if not self.which("nft"):
            raise HelperError("Команда nft не установлена или недоступна.")
        code, output = _run(["nft", "list", "tables"], runner=self.runner)
        if code:
            raise HelperError("Не удалось проверить таблицы nftables: " + (output or "ошибка nft"))
        if any(line.strip() == f"table inet {NFT_TABLE}" for line in output.splitlines()):
            raise HelperError("Таблица nftables уже существует; helper не будет её изменять.")
        # Refuse an occupied priority or an existing identical fwmark rule.
        code, rules = _run(["ip", "-j", "rule", "show"], runner=self.runner)
        if code:
            raise HelperError("Не удалось проверить существующие правила ip.")
        try:
            parsed = json.loads(rules or "[]")
        except json.JSONDecodeError as exc:
            raise HelperError("ip rule вернул некорректный JSON.") from exc
        if not isinstance(parsed, list):
            raise HelperError("Неожиданный формат ip rule.")
        for rule in parsed:
            if not isinstance(rule, dict):
                raise HelperError("Неожиданный элемент ip rule.")
            if str(rule.get("priority")) == str(priority):
                raise HelperError("Выбранный приоритет ip rule уже занят.")
            raw = rule.get("fwmark")
            if raw is not None:
                try:
                    value_text, _, mask_text = str(raw).partition("/")
                    value = int(value_text, 0)
                    mask = int(mask_text, 0) if mask_text else 0xFFFFFFFF
                except ValueError:
                    raise HelperError("Не удалось безопасно разобрать существующий fwmark.")
                if (mark & mask) == (value & mask):
                    raise HelperError("Выбранная метка конфликтует с существующим ip rule.")

        nft_lines = [
            f'add table inet {NFT_TABLE} {{ comment "Owned by ADGuard VPN Desktop"; }}',
            f"add chain inet {NFT_TABLE} {NFT_CHAIN} {{ type route hook output priority mangle; policy accept; }}",
            f"add rule inet {NFT_TABLE} {NFT_CHAIN} socket cgroupv2 level {level} {scope} meta mark set {hex(mark)}",
            f"add chain inet {NFT_TABLE} app_guard {{ type filter hook output priority filter; policy accept; }}",
            f'add rule inet {NFT_TABLE} app_guard meta mark {hex(mark)} oifname != "{tunnel_interface}" drop',
        ]
        for server in dns_servers:
            family = "ip6" if ":" in server else "ip"
            for protocol in ("udp", "tcp"):
                nft_lines.insert(
                    3,
                    f"add rule inet {NFT_TABLE} {NFT_CHAIN} {family} daddr {server} {protocol} dport 53 meta mark set {hex(mark)}"
                )
                nft_lines.append(
                    f'add rule inet {NFT_TABLE} app_guard {family} daddr {server} {protocol} dport 53 oifname != "{tunnel_interface}" drop'
                )
        nft_batch = "\n".join(nft_lines) + "\n"
        ip_add = ["ip", "rule", "add", "priority", str(priority),
                  "fwmark", hex(mark), "lookup", str(table)]
        # Record intent first. If the process is interrupted, remove can still
        # clean only this exact table/rule, never unrelated administrator rules.
        state = {
            "owner": "adguard-vpn-desktop", "version": 2,
            "owner_uid": self.expected_uid,
            "table": table, "mark": mark, "priority": priority,
            "tunnel_interface": tunnel_interface, "dns_servers": dns_servers,
            "ip_rule": ip_add,
            "scopes": [{"scope": scope, "level": level, "cgroup_path": cgroup_path}],
            "phase": "intent",
        }
        self._write_state(state)
        try:
            self._exec(["nft", "-f", "-"], nft_batch)
            state["phase"] = "nft-created"
            self._write_state(state)
            self._exec(ip_add)
            state["phase"] = "active"
            self._write_state(state)
        except Exception as exc:
            # A failed command may have changed kernel state before returning
            # an error (or the process may have been interrupted between
            # operations). Reconcile against live state through the same
            # ownership-checked remove path. Never discard the recovery record
            # unless both the policy rule and nftables table are verified gone.
            try:
                # The launch gate has not released the target application yet;
                # its bootstrap worker may still occupy the scope. Roll back
                # this exact, newly-created session without waiting for that
                # worker to exit.
                self._remove_session_objects(state, allow_processes=True)
            except Exception as cleanup_exc:
                raise HelperError(
                    "Не удалось завершить транзакцию и полностью выполнить откат. "
                    f"Состояние восстановления сохранено в {self.state_file}: {cleanup_exc}"
                ) from exc
            if isinstance(exc, HelperError):
                raise
            raise HelperError(f"Транзакция не выполнена; откат проверен: {exc}") from exc
        return {"active": True, "scope": scope, "table": table, "mark": hex(mark), "priority": priority}


    @_serialized
    def verify_active(self, *, scope: str, level: int, table: int, cgroup_path: str,
                      tunnel_interface: str, dns_servers: list[str] | tuple[str, ...],
                      mark: int = DEFAULT_MARK, priority: int = 1061) -> bool:
        """Independently verify the exact live nftables and ip rule objects."""
        if self.euid() != 0:
            raise HelperError("Проверка привилегированных правил выполняется через root helper.")
        _validate(scope, level, table, mark, priority)
        _validate_cgroup_path(cgroup_path, scope, level)
        state = self._read_state()
        try:
            dns_servers = sorted({str(ipaddress.ip_address(item)) for item in dns_servers})
        except (TypeError, ValueError):
            return False
        if state is None:
            return False
        try:
            state = _normalise_state(state)
        except HelperError:
            return False
        if state.get("phase") != "active":
            return False
        expected = {
            "table": table, "mark": mark, "priority": priority,
            "tunnel_interface": tunnel_interface, "dns_servers": dns_servers,
        }
        if any(state.get(key) != value for key, value in expected.items()):
            return False
        if not any(item["scope"] == scope and item["level"] == level and item["cgroup_path"] == cgroup_path for item in state["scopes"]):
            return False

        code, nft_text = _run(
            ["nft", "list", "chain", "inet", NFT_TABLE, NFT_CHAIN],
            runner=self.runner,
        )
        if code:
            return False
        compact_output = " ".join(nft_text.split()).replace(f'"{scope}"', scope)
        mark_pattern = rf"0x0*{mark:x}"
        expected_rules = [
            rf"socket cgroupv2 level {item['level']} {re.escape(item['scope'])} meta mark set {mark_pattern}"
            for item in state["scopes"]
        ]
        if any(not re.search(pattern, compact_output) for pattern in expected_rules):
            return False
        for server in dns_servers:
            family = "ip6" if ":" in server else "ip"
            if any(
                not re.search(
                    rf"{family} daddr {re.escape(server)} {protocol} dport 53 meta mark set {mark_pattern}",
                    compact_output,
                )
                for protocol in ("udp", "tcp")
            ):
                return False

        code, guard_text = _run(
            ["nft", "list", "chain", "inet", NFT_TABLE, "app_guard"],
            runner=self.runner,
        )
        if code:
            return False
        compact_guard = " ".join(guard_text.split())
        if not re.search(
            rf'meta mark {mark_pattern} oifname != "{re.escape(tunnel_interface)}" drop',
            compact_guard,
        ):
            return False
        for server in dns_servers:
            family = "ip6" if ":" in server else "ip"
            if any(
                not re.search(
                    rf'{family} daddr {re.escape(server)} {protocol} dport 53 oifname != "{re.escape(tunnel_interface)}" drop',
                    compact_guard,
                )
                for protocol in ("udp", "tcp")
            ):
                return False

        code, rules_text = _run(["ip", "-j", "rule", "show"], runner=self.runner)
        if code:
            return False
        try:
            rules = json.loads(rules_text or "[]")
        except json.JSONDecodeError:
            return False
        if not isinstance(rules, list):
            return False
        for rule in rules:
            if not isinstance(rule, dict):
                continue
            try:
                raw_mark = str(rule.get("fwmark", ""))
                mark_text, _, mask_text = raw_mark.partition("/")
                rule_mark = int(mark_text, 0)
                rule_mask = int(mask_text, 0) if mask_text else 0xFFFFFFFF
                rule_table = str(rule.get("table", rule.get("lookup", "")))
                if (
                    str(rule.get("priority", "")) == str(priority)
                    and rule_mark == mark
                    and rule_mask == 0xFFFFFFFF
                    and rule_table == str(table)
                ):
                    return True
            except (TypeError, ValueError):
                continue
        return False


    def _reconcile_state(self, state: dict) -> dict:
        """Complete an interrupted scope-chain transaction from durable intent."""
        state = _normalise_state(state)
        if state.get("phase") == "updating":
            self._exec(["nft", "-f", "-"], self._render_output_chain(state, state["scopes"]))
            state["phase"] = "active"
            self._write_state(state)
        return state

    def _render_output_chain(self, state: dict, scopes: list[dict]) -> str:
        lines = [f"flush chain inet {NFT_TABLE} {NFT_CHAIN}"]
        mark = hex(state["mark"])
        for server in state["dns_servers"]:
            family = "ip6" if ":" in server else "ip"
            for protocol in ("udp", "tcp"):
                lines.append(f"add rule inet {NFT_TABLE} {NFT_CHAIN} {family} daddr {server} {protocol} dport 53 meta mark set {mark}")
        for item in scopes:
            lines.append(f"add rule inet {NFT_TABLE} {NFT_CHAIN} socket cgroupv2 level {item['level']} {item['scope']} meta mark set {mark}")
        return "\n".join(lines) + "\n"

    def _delete_policy_rule(self, state: dict) -> None:
        priority, mark, table = state["priority"], state["mark"], state["table"]
        code, rules_text = _run(["ip", "-j", "rule", "show"], runner=self.runner)
        if code:
            raise HelperError("Не удалось проверить ip rule перед удалением: " + (rules_text or "ошибка ip"))
        try:
            rules = json.loads(rules_text or "[]")
        except json.JSONDecodeError as exc:
            raise HelperError("ip rule вернул некорректный JSON при удалении.") from exc
        if not isinstance(rules, list) or any(not isinstance(item, dict) for item in rules):
            raise HelperError("Неожиданный формат ip rule при удалении.")
        def ours(rule):
            try:
                raw = str(rule.get("fwmark", ""))
                mark_text, _, mask_text = raw.partition("/")
                return (str(rule.get("priority")) == str(priority)
                        and int(mark_text, 0) == mark
                        and (int(mask_text, 0) if mask_text else 0xFFFFFFFF) == 0xFFFFFFFF
                        and str(rule.get("table", rule.get("lookup", ""))) == str(table))
            except (TypeError, ValueError):
                return False
        if any(ours(rule) for rule in rules):
            self._exec(["ip", "rule", "del", "priority", str(priority), "fwmark", hex(mark), "lookup", str(table)])
            code, verify_text = _run(["ip", "-j", "rule", "show"], runner=self.runner)
            if code:
                raise HelperError("Не удалось проверить удаление ip rule: " + (verify_text or "ошибка ip"))
            try:
                remaining = json.loads(verify_text or "[]")
            except json.JSONDecodeError as exc:
                raise HelperError("ip rule вернул некорректный JSON после удаления.") from exc
            if not isinstance(remaining, list) or any(not isinstance(item, dict) for item in remaining) or any(ours(rule) for rule in remaining):
                raise HelperError("Правило ip rule осталось в системе; состояние сохранено для повторной очистки.")

    def _remove_session_objects(self, state: dict, *, allow_processes: bool) -> dict:
        state = _normalise_state(state)
        if not allow_processes:
            for item in state["scopes"]:
                if _cgroup_has_processes(item["cgroup_path"], self.cgroup_root):
                    raise HelperError("Защищённый scope ещё содержит процессы; полная очистка отменена.")
        self._delete_policy_rule(state)
        code, table_text = _run(["nft", "list", "table", "inet", NFT_TABLE], runner=self.runner)
        if code == 0:
            if 'comment "Owned by ADGuard VPN Desktop"' not in table_text:
                raise HelperError("Таблица существует, но маркер владения отсутствует; удаление отменено.")
            self._exec(["nft", "delete", "table", "inet", NFT_TABLE])
        elif "No such file" not in table_text and "does not exist" not in table_text:
            raise HelperError("Не удалось проверить таблицу nftables перед удалением: " + (table_text or "ошибка nft"))
        code, verify_table = _run(["nft", "list", "table", "inet", NFT_TABLE], runner=self.runner)
        if code == 0 or ("No such file" not in verify_table and "does not exist" not in verify_table):
            raise HelperError("Таблица nftables не подтверждена как удалённая; состояние сохранено.")
        self.state_file.unlink(missing_ok=True)
        return {"active": False, "removed": True, "count": 0}

    @_serialized
    def add_scope(self, *, scope: str, level: int, cgroup_path: str,
                  tunnel_interface: str, dns_servers: list[str] | tuple[str, ...]) -> dict:
        if self.euid() != 0:
            raise HelperError("Для изменения nftables нужны права root.")
        state_raw = self._read_state()
        if state_raw is None:
            raise HelperError("Общая split-tunnel сессия ещё не создана.")
        state = self._reconcile_state(state_raw)
        if state.get("phase") != "active":
            raise HelperError("Общая split-tunnel сессия находится в незавершённом состоянии.")
        _validate(scope, level, state["table"], state["mark"], state["priority"])
        _validate_cgroup_path(cgroup_path, scope, level)
        self._validate_requested_owner(cgroup_path)
        try:
            canonical_dns = sorted({str(ipaddress.ip_address(item)) for item in dns_servers})
        except (TypeError, ValueError) as exc:
            raise HelperError("Список DNS-серверов содержит некорректный IP-адрес.") from exc
        if state["tunnel_interface"] != tunnel_interface or state["dns_servers"] != canonical_dns:
            raise HelperError("Новый scope использует другой TUN или набор DNS-серверов.")
        if self.expected_uid is not None:
            if state.get("owner_uid") not in (None, self.expected_uid):
                raise HelperError("Общая сессия принадлежит другой пользовательской сессии.")
            if state.get("owner_uid") is None:
                for existing in state["scopes"]:
                    self._validate_requested_owner(existing["cgroup_path"], require_exists=False)
                state["owner_uid"] = self.expected_uid
        if any(item["scope"] == scope for item in state["scopes"]):
            raise HelperError("Этот systemd scope уже зарегистрирован.")
        new_scopes = state["scopes"] + [{"scope": scope, "level": level, "cgroup_path": cgroup_path}]
        pending = dict(state, scopes=new_scopes, phase="updating")
        self._write_state(pending)
        try:
            self._exec(["nft", "-f", "-"], self._render_output_chain(state, new_scopes))
            pending["phase"] = "active"
            self._write_state(pending)
        except Exception as exc:
            try:
                self._exec(["nft", "-f", "-"], self._render_output_chain(state, state["scopes"]))
                self._write_state(state)
            except Exception as rollback_exc:
                raise HelperError(f"Не удалось добавить scope и восстановить прежнюю цепочку; состояние сохранено: {rollback_exc}") from exc
            raise HelperError(f"Не удалось добавить scope; прежняя маршрутизация восстановлена: {exc}") from exc
        return {"added": True, "scope": scope, "count": len(new_scopes)}

    @_serialized
    def remove_scope(self, *, scope: str, level: int, cgroup_path: str) -> dict:
        if self.euid() != 0:
            raise HelperError("Для изменения nftables нужны права root.")
        state_raw = self._read_state()
        if state_raw is None:
            return {"removed": False, "count": 0}
        was_updating = state_raw.get("phase") == "updating"
        state = self._reconcile_state(state_raw)
        if state.get("phase") != "active":
            raise HelperError("Нельзя менять scope: общая сессия находится в незавершённом состоянии.")
        _validate(scope, level, state["table"], state["mark"], state["priority"])
        _validate_cgroup_path(cgroup_path, scope, level)
        self._validate_requested_owner(cgroup_path, require_exists=False)
        if self.expected_uid is not None:
            if state.get("owner_uid") not in (None, self.expected_uid):
                raise HelperError("Состояние split-tunnel принадлежит другой пользовательской сессии.")
            if state.get("owner_uid") is None:
                for existing in state["scopes"]:
                    self._validate_requested_owner(existing["cgroup_path"], require_exists=False)
                state["owner_uid"] = self.expected_uid
        target = next((item for item in state["scopes"] if item["scope"] == scope), None)
        if target is None:
            return {"removed": was_updating, "scope": scope, "count": len(state["scopes"])}
        if target["level"] != level or target["cgroup_path"] != cgroup_path:
            raise HelperError("Параметры удаляемого scope не совпадают с сохранённым состоянием.")
        remaining = [item for item in state["scopes"] if item["scope"] != scope]
        if not remaining:
            return dict(self._remove_session_objects(state, allow_processes=True), scope=scope)
        pending = dict(state, scopes=remaining, phase="updating")
        self._write_state(pending)
        try:
            self._exec(["nft", "-f", "-"], self._render_output_chain(state, remaining))
            pending["phase"] = "active"
            self._write_state(pending)
        except Exception as exc:
            try:
                self._exec(["nft", "-f", "-"], self._render_output_chain(state, state["scopes"]))
                self._write_state(state)
            except Exception as rollback_exc:
                raise HelperError(f"Не удалось удалить scope и восстановить прежнюю цепочку; состояние сохранено: {rollback_exc}") from exc
            raise HelperError(f"Не удалось удалить scope; прежняя маршрутизация восстановлена: {exc}") from exc
        return {"removed": True, "scope": scope, "count": len(remaining)}

    @_serialized
    def remove(self) -> dict:
        if self.euid() != 0:
            raise HelperError("Для изменения nftables и ip rule нужны права root.")
        self._cleanup_legacy_scopes()
        state = self._read_state()
        if state is None:
            return {"active": False, "removed": False}
        state = _normalise_state(state)
        if self.expected_uid is not None:
            if state.get("owner_uid") not in (None, self.expected_uid):
                raise HelperError("Состояние split-tunnel принадлежит другой пользовательской сессии.")
            for item in state["scopes"]:
                self._validate_requested_owner(item["cgroup_path"], require_exists=False)
        return self._remove_session_objects(state, allow_processes=False)


def main(argv=None) -> int:
    """Command-line entry point used only by the fixed pkexec helper."""
    parser = argparse.ArgumentParser(prog="adguard-vpn-desktop-helper")
    sub = parser.add_subparsers(dest="operation", required=True)
    for operation in ("apply", "verify"):
        command = sub.add_parser(operation)
        command.add_argument("--scope", required=True)
        command.add_argument("--level", required=True, type=int)
        command.add_argument("--table", required=True, type=int)
        command.add_argument("--cgroup", required=True)
        command.add_argument("--tunnel", required=True)
        command.add_argument("--dns-server", action="append", required=True)
        command.add_argument("--priority", type=int, default=1061)
    add = sub.add_parser("add-scope")
    add.add_argument("--scope", required=True)
    add.add_argument("--level", required=True, type=int)
    add.add_argument("--cgroup", required=True)
    add.add_argument("--tunnel", required=True)
    add.add_argument("--dns-server", action="append", required=True)
    remove_scope = sub.add_parser("remove-scope")
    remove_scope.add_argument("--scope", required=True)
    remove_scope.add_argument("--level", required=True, type=int)
    remove_scope.add_argument("--cgroup", required=True)
    sub.add_parser("remove")
    args = parser.parse_args(argv)
    helper = SplitTunnelPrivilegedHelper()
    pkexec_uid = os.environ.get("PKEXEC_UID")
    if pkexec_uid is not None:
        try:
            helper.expected_uid = int(pkexec_uid)
        except ValueError:
            print(json.dumps({"error": "Некорректный PKEXEC_UID."}, ensure_ascii=False))
            return 1
    elif args.operation in ("apply", "verify", "add-scope", "remove-scope", "remove"):
        print(json.dumps({"error": "Helper должен запускаться через pkexec с проверенным PKEXEC_UID."}, ensure_ascii=False))
        return 1
    try:
        if args.operation == "apply":
            result = helper.apply(
                scope=args.scope, level=args.level, table=args.table, cgroup_path=args.cgroup,
                tunnel_interface=args.tunnel, dns_servers=args.dns_server,
                priority=args.priority,
            )
        elif args.operation == "verify":
            result = {
                "ready": helper.verify_active(
                    scope=args.scope, level=args.level, table=args.table, cgroup_path=args.cgroup,
                    tunnel_interface=args.tunnel, dns_servers=args.dns_server,
                    priority=args.priority,
                )
            }
        elif args.operation == "add-scope":
            result = helper.add_scope(
                scope=args.scope, level=args.level, cgroup_path=args.cgroup,
                tunnel_interface=args.tunnel, dns_servers=args.dns_server,
            )
        elif args.operation == "remove-scope":
            result = helper.remove_scope(scope=args.scope, level=args.level, cgroup_path=args.cgroup)
        else:
            result = helper.remove()
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0
    except HelperError as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
