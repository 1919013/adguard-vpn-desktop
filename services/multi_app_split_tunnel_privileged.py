"""Per-application fail-closed privileged routing helper.

Each protected application gets an independently-owned nftables table, fwmark,
ip rule and root-owned state file. This permits several application cgroups to
be routed concurrently without one application's cleanup touching another.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import ipaddress
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
from pathlib import Path
from typing import Callable
from contextlib import contextmanager

from services.split_tunnel_privileged import (
    HelperError, _cgroup_has_processes, _validate, _validate_cgroup_path,
)

STATE_DIR = Path("/var/lib/adguard-vpn-desktop/split-tunnel-apps")
NFT_PREFIX = "adguard_app_"
SCOPE_RE = re.compile(r"^[A-Za-z0-9_.@:-]+\.scope$")


def _identity(scope: str, uid: int) -> str:
    if not isinstance(scope, str) or not SCOPE_RE.fullmatch(scope):
        raise HelperError("Недопустимое имя systemd scope.")
    if not isinstance(uid, int) or uid < 0:
        raise HelperError("Не удалось определить UID пользователя, запросившего действие.")
    return hashlib.sha256(f"{uid}:{scope}".encode("utf-8")).hexdigest()[:12]


def table_for_scope(scope: str, uid: int) -> str:
    return NFT_PREFIX + _identity(scope, uid)


def state_path_for_scope(scope: str, state_dir: Path = STATE_DIR, uid: int = -1) -> Path:
    return Path(state_dir) / (_identity(scope, uid) + ".json")


def _validate_caller_cgroup(cgroup_path: str, uid: int) -> None:
    parts = tuple(part for part in cgroup_path.split("/") if part)
    if f"user-{uid}.slice" not in parts or f"user@{uid}.service" not in parts:
        raise HelperError("Защищённое приложение должно находиться в cgroup текущего пользователя.")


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


class MultiApplicationSplitTunnelHelper:
    """Apply and remove one application's exact routing objects."""

    def __init__(self, state_dir: Path = STATE_DIR, runner: Callable = subprocess.run,
                 euid: Callable[[], int] = os.geteuid,
                 owner_uid: Callable[[], int] = os.geteuid,
                 caller_uid: Callable[[], int] = lambda: int(os.environ.get("PKEXEC_UID", "-1")),
                 which: Callable[[str], str | None] = shutil.which,
                 cgroup_root: Path = Path("/sys/fs/cgroup")):
        self.state_dir = Path(state_dir)
        self.runner = runner
        self.euid = euid
        self.owner_uid = owner_uid
        self.caller_uid = caller_uid
        self.which = which
        self.cgroup_root = Path(cgroup_root)

    def _exec(self, argv: list[str], input_text: str | None = None) -> None:
        code, output = _run(argv, input_text=input_text, runner=self.runner)
        if code:
            raise HelperError(output or f"Команда завершилась с кодом {code}: {argv[0]}")

    def _requesting_uid(self) -> int:
        try:
            uid = int(self.caller_uid())
        except (TypeError, ValueError) as exc:
            raise HelperError("Не удалось определить UID пользователя, запросившего действие.") from exc
        if uid < 0:
            raise HelperError("pkexec не передал UID исходного пользователя (PKEXEC_UID).")
        return uid

    def _state_path(self, scope: str, uid: int | None = None) -> Path:
        user_id = self._requesting_uid() if uid is None else uid
        return state_path_for_scope(scope, self.state_dir, user_id)

    def _read_state(self, scope: str) -> dict | None:
        path = self._state_path(scope)
        try:
            metadata = path.lstat()
        except FileNotFoundError:
            return None
        except OSError as exc:
            raise HelperError(f"Не удалось проверить состояние приложения: {exc}") from exc
        if not stat.S_ISREG(metadata.st_mode) or stat.S_ISLNK(metadata.st_mode):
            raise HelperError("Файл состояния приложения должен быть обычным файлом.")
        if metadata.st_uid != self.owner_uid() or metadata.st_mode & 0o077:
            raise HelperError("Файл состояния приложения должен принадлежать root и иметь права 0600.")
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise HelperError(f"Файл состояния приложения повреждён: {exc}") from exc
        uid = self._requesting_uid()
        if (not isinstance(data, dict) or data.get("owner") != "adguard-vpn-desktop"
                or data.get("scope") != scope or data.get("uid") != uid
                or data.get("nft_table") != table_for_scope(scope, uid)
                or data.get("phase") not in {"active", "intent"}):
            raise HelperError("Состояние приложения не прошло проверку владельца, scope или фазы.")
        return data

    @contextmanager
    def _exclusive(self):
        """Serialize apply/remove so concurrent app launches cannot race for ip-rule priorities."""
        self.state_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        info = self.state_dir.lstat()
        if (not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode)
                or info.st_uid != self.owner_uid() or info.st_mode & 0o077):
            raise HelperError("Каталог состояния приложений небезопасен для блокировки.")
        lock_path = self.state_dir / ".lock"
        fd = os.open(lock_path, os.O_CREAT | os.O_RDWR | getattr(os, "O_CLOEXEC", 0), 0o600)
        try:
            lock_info = os.fstat(fd)
            if (not stat.S_ISREG(lock_info.st_mode) or lock_info.st_uid != self.owner_uid()
                    or lock_info.st_mode & 0o077):
                raise HelperError("Файл блокировки split tunneling небезопасен.")
            fcntl.flock(fd, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)

    def _write_state(self, scope: str, data: dict) -> None:
        self.state_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        info = self.state_dir.lstat()
        if not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode):
            raise HelperError("Каталог состояния приложений должен быть обычным каталогом.")
        if info.st_uid != self.owner_uid() or info.st_mode & 0o077:
            raise HelperError("Каталог состояния приложений должен принадлежать root и иметь права 0700.")
        fd, temporary = tempfile.mkstemp(prefix=".app-", dir=self.state_dir)
        try:
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(data, stream, ensure_ascii=False, sort_keys=True)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            target = self._state_path(scope, int(data["uid"]))
            os.replace(temporary, target)
            os.chmod(target, 0o600)
        finally:
            try:
                os.unlink(temporary)
            except FileNotFoundError:
                pass

    def apply(self, *, scope: str, level: int, table: int, cgroup_path: str,
              tunnel_interface: str, dns_servers: list[str] | tuple[str, ...],
              mark: int, priority: int) -> dict:
        if self.euid() != 0:
            raise HelperError("Для изменения nftables и ip rule нужны права root.")
        with self._exclusive():
            return self._apply_locked(
                scope=scope, level=level, table=table, cgroup_path=cgroup_path,
                tunnel_interface=tunnel_interface, dns_servers=dns_servers,
                mark=mark, priority=priority,
            )

    def _apply_locked(self, *, scope: str, level: int, table: int, cgroup_path: str,
                      tunnel_interface: str, dns_servers: list[str] | tuple[str, ...],
                      mark: int, priority: int) -> dict:
        if self.euid() != 0:
            raise HelperError("Для изменения nftables и ip rule нужны права root.")
        _validate(scope, level, table, mark, priority)
        _validate_cgroup_path(cgroup_path, scope, level)
        uid = self._requesting_uid()
        _validate_caller_cgroup(cgroup_path, uid)
        if not isinstance(tunnel_interface, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,15}", tunnel_interface):
            raise HelperError("Недопустимое имя TUN-интерфейса.")
        try:
            dns_servers = sorted({str(ipaddress.ip_address(item)) for item in dns_servers})
        except (TypeError, ValueError) as exc:
            raise HelperError("Список DNS-серверов содержит некорректный IP-адрес.") from exc
        if not dns_servers:
            raise HelperError("Для DNS-защиты требуется хотя бы один проверенный DNS-сервер.")
        if self._read_state(scope) is not None:
            raise HelperError("Для этого приложения уже существуют правила VPN-маршрутизации.")
        if not self.which("nft"):
            raise HelperError("Команда nft не установлена или недоступна.")

        nft_table = table_for_scope(scope, uid)
        code, output = _run(["nft", "list", "tables"], runner=self.runner)
        if code:
            raise HelperError("Не удалось проверить таблицы nftables: " + (output or "ошибка nft"))
        if any(line.strip() == f"table inet {nft_table}" for line in output.splitlines()):
            raise HelperError("Таблица этого приложения уже существует без подтверждённого состояния; она не изменена.")

        code, rules_text = _run(["ip", "-j", "rule", "show"], runner=self.runner)
        if code:
            raise HelperError("Не удалось проверить существующие правила ip.")
        try:
            rules = json.loads(rules_text or "[]")
        except json.JSONDecodeError as exc:
            raise HelperError("ip rule вернул некорректный JSON.") from exc
        if not isinstance(rules, list) or any(not isinstance(item, dict) for item in rules):
            raise HelperError("Неожиданный формат ip rule.")
        used_priorities = set()
        for rule in rules:
            try:
                used_priorities.add(int(rule.get("priority")))
            except (TypeError, ValueError):
                pass
            raw = rule.get("fwmark")
            if raw is not None:
                try:
                    value_text, _, mask_text = str(raw).partition("/")
                    value = int(value_text, 0)
                    mask = int(mask_text, 0) if mask_text else 0xFFFFFFFF
                except ValueError as exc:
                    raise HelperError("Не удалось безопасно разобрать существующий fwmark.") from exc
                if (mark & mask) == (value & mask):
                    raise HelperError("Метка этого приложения конфликтует с существующим ip rule.")
        while priority in used_priorities and priority < 32000:
            priority += 1
        if priority in used_priorities or priority >= 32000:
            raise HelperError("Не удалось выбрать свободный приоритет ip rule для приложения.")

        state = {
            "owner": "adguard-vpn-desktop", "scope": scope, "uid": uid, "level": level,
            "table": table, "mark": mark, "priority": priority,
            "cgroup_path": cgroup_path, "nft_table": nft_table,
            "tunnel_interface": tunnel_interface, "dns_servers": dns_servers,
            "phase": "intent",
        }
        self._write_state(scope, state)
        nft_batch = "\n".join([
            f'add table inet {nft_table} {{ comment "Owned by ADGuard VPN Desktop: {_identity(scope, uid)}"; }}',
            f"add chain inet {nft_table} app_output {{ type route hook output priority mangle; policy accept; }}",
            f"add rule inet {nft_table} app_output socket cgroupv2 level {level} {scope} meta mark set {hex(mark)}",
            f"add chain inet {nft_table} app_guard {{ type filter hook output priority filter; policy accept; }}",
            # Local DNS stubs would forward outside this cgroup. Block the
            # standard DNS and DoT/DoQ ports on loopback before allowing other
            # local IPC/services.
            f'add rule inet {nft_table} app_guard meta mark {hex(mark)} oifname "lo" udp dport 53 drop',
            f'add rule inet {nft_table} app_guard meta mark {hex(mark)} oifname "lo" tcp dport 53 drop',
            f'add rule inet {nft_table} app_guard meta mark {hex(mark)} oifname "lo" udp dport 853 drop',
            f'add rule inet {nft_table} app_guard meta mark {hex(mark)} oifname "lo" tcp dport 853 drop',
            # Loopback is local IPC, not a VPN bypass.
            f'add rule inet {nft_table} app_guard meta mark {hex(mark)} oifname "lo" accept',
            f'add rule inet {nft_table} app_guard meta mark {hex(mark)} oifname != "{tunnel_interface}" drop',
            "",
        ])
        ip_add = ["ip", "rule", "add", "priority", str(priority),
                  "fwmark", hex(mark), "lookup", str(table)]
        try:
            self._exec(["nft", "-f", "-"], nft_batch)
            self._exec(ip_add)
            state["phase"] = "active"
            self._write_state(scope, state)
        except Exception as exc:
            cleanup_errors = []
            code, rules_now = _run(["ip", "-j", "rule", "show"], runner=self.runner)
            if code == 0:
                try:
                    current = json.loads(rules_now or "[]")
                    if any(str(x.get("priority")) == str(priority)
                           and str(x.get("fwmark", "")).split("/")[0].lower() == hex(mark)
                           and str(x.get("table", x.get("lookup", ""))) == str(table)
                           for x in current if isinstance(x, dict)):
                        self._exec(["ip", "rule", "del", "priority", str(priority),
                                    "fwmark", hex(mark), "lookup", str(table)])
                except Exception as cleanup_exc:
                    cleanup_errors.append(str(cleanup_exc))
            else:
                cleanup_errors.append(rules_now)
            code, table_text = _run(["nft", "list", "table", "inet", nft_table], runner=self.runner)
            if code == 0 and f'comment "Owned by ADGuard VPN Desktop: {_identity(scope, uid)}"' in table_text:
                try:
                    self._exec(["nft", "delete", "table", "inet", nft_table])
                except Exception as cleanup_exc:
                    cleanup_errors.append(str(cleanup_exc))
            elif code != 0 and "No such file" not in table_text and "does not exist" not in table_text:
                cleanup_errors.append(table_text)
            if cleanup_errors:
                raise HelperError("Транзакция не завершена; состояние сохранено для восстановления: " + "; ".join(cleanup_errors)) from exc
            self._state_path(scope).unlink(missing_ok=True)
            if isinstance(exc, HelperError):
                raise
            raise HelperError(f"Транзакция маршрутизации не выполнена: {exc}") from exc
        return {"active": True, "scope": scope, "table": table,
                "mark": hex(mark), "priority": priority, "nft_table": nft_table}

    def verify_active(self, *, scope: str, level: int, table: int, cgroup_path: str,
                      tunnel_interface: str, dns_servers: list[str] | tuple[str, ...],
                      mark: int, priority: int) -> bool:
        if self.euid() != 0:
            raise HelperError("Проверка правил выполняется через root helper.")
        try:
            state = self._read_state(scope)
            dns_servers = sorted({str(ipaddress.ip_address(item)) for item in dns_servers})
            _validate(scope, level, table, mark, priority)
            _validate_cgroup_path(cgroup_path, scope, level)
        except (HelperError, TypeError, ValueError):
            return False
        expected = {
            "scope": scope, "level": level, "table": table, "mark": mark,
            "priority": priority, "cgroup_path": cgroup_path,
            "tunnel_interface": tunnel_interface, "dns_servers": dns_servers,
            "nft_table": table_for_scope(scope, self._requesting_uid()),
        }
        if state is None or state.get("phase") != "active" or any(state.get(key) != value for key, value in expected.items()):
            return False
        nft_table = expected["nft_table"]
        code, nft_text = _run(["nft", "list", "chain", "inet", nft_table, "app_output"], runner=self.runner)
        if code:
            return False
        compact = " ".join(nft_text.split()).replace(f'"{scope}"', scope)
        if not re.search(
            rf"socket cgroupv2 level {level} {re.escape(scope)} meta mark set 0x0*{mark:x}",
            compact,
        ):
            return False
        code, guard_text = _run(["nft", "list", "chain", "inet", nft_table, "app_guard"], runner=self.runner)
        if code:
            return False
        guard_compact = " ".join(guard_text.split())
        local_dns_drops = [
            re.search(
                rf'meta mark 0x0*{mark:x} oifname "lo" {protocol} dport {port} drop',
                guard_compact,
            )
            for protocol, port in (
                ("udp", 53), ("tcp", 53), ("udp", 853), ("tcp", 853)
            )
        ]
        loopback_allow = re.search(
            rf'meta mark 0x0*{mark:x} oifname "lo" accept', guard_compact
        )
        non_tunnel_drop = re.search(
            rf'meta mark 0x0*{mark:x} oifname != "{re.escape(tunnel_interface)}" drop',
            guard_compact,
        )
        if (any(match is None for match in local_dns_drops)
                or loopback_allow is None or non_tunnel_drop is None):
            return False
        if (max(match.start() for match in local_dns_drops) >= loopback_allow.start()
                or loopback_allow.start() >= non_tunnel_drop.start()):
            return False
        code, rules_text = _run(["ip", "-j", "rule", "show"], runner=self.runner)
        if code:
            return False
        try:
            rules = json.loads(rules_text or "[]")
        except json.JSONDecodeError:
            return False
        # Verify the complete selector, not just the fwmark's value. An
        # accidentally broadened mask (for example /0xff000000) would also
        # match unrelated applications and could route their traffic through
        # this app's VPN table. Any overlapping foreign selector is therefore
        # a hard failure, even if our exact rule is also present.
        exact_matches = 0
        for rule in rules:
            if not isinstance(rule, dict):
                return False
            raw = rule.get("fwmark")
            if raw is None:
                continue
            try:
                value_text, _, mask_text = str(raw).partition("/")
                value = int(value_text, 0)
                mask = int(mask_text, 0) if mask_text else 0xFFFFFFFF
            except (TypeError, ValueError):
                return False
            if (mark & mask) != (value & mask):
                continue
            exact = (
                str(rule.get("priority", "")) == str(priority)
                and value == mark
                and mask == 0xFFFFFFFF
                and str(rule.get("table", rule.get("lookup", ""))) == str(table)
            )
            if not exact:
                return False
            exact_matches += 1
        return exact_matches == 1

    def remove(self, *, scope: str, allow_running: bool = False) -> dict:
        if self.euid() != 0:
            raise HelperError("Для изменения nftables и ip rule нужны права root.")
        with self._exclusive():
            return self._remove_locked(scope=scope, allow_running=allow_running)

    def _remove_locked(self, *, scope: str, allow_running: bool = False) -> dict:
        if self.euid() != 0:
            raise HelperError("Для изменения nftables и ip rule нужны права root.")
        state = self._read_state(scope)
        if state is None:
            return {"active": False, "removed": False, "scope": scope}
        _validate(scope, state.get("level"), state.get("table"), state.get("mark"), state.get("priority"))
        _validate_cgroup_path(state.get("cgroup_path"), scope, state["level"])
        if not allow_running and _cgroup_has_processes(state["cgroup_path"], self.cgroup_root):
            raise HelperError("Защищённый scope ещё содержит процессы; правила оставлены для безопасности.")

        ip_delete = ["ip", "rule", "del", "priority", str(state["priority"]),
                     "fwmark", hex(state["mark"]), "lookup", str(state["table"])]
        code, rules_text = _run(["ip", "-j", "rule", "show"], runner=self.runner)
        if code:
            raise HelperError("Не удалось проверить ip rule перед удалением: " + rules_text)
        try:
            rules = json.loads(rules_text or "[]")
        except json.JSONDecodeError as exc:
            raise HelperError("ip rule вернул некорректный JSON при удалении.") from exc
        def ours(rule):
            try:
                mark_text, _, mask_text = str(rule.get("fwmark", "")).partition("/")
                parsed_mark = int(mark_text, 0)
                parsed_mask = int(mask_text, 0) if mask_text else 0xFFFFFFFF
                return (str(rule.get("priority")) == str(state["priority"])
                        and parsed_mark == state["mark"] and parsed_mask == 0xFFFFFFFF
                        and str(rule.get("table", rule.get("lookup", ""))) == str(state["table"]))
            except (TypeError, ValueError):
                return False
        if any(isinstance(rule, dict) and ours(rule) for rule in rules):
            self._exec(ip_delete)
            code, remaining_text = _run(["ip", "-j", "rule", "show"], runner=self.runner)
            if code:
                raise HelperError("Не удалось проверить удаление ip rule: " + remaining_text)
            try:
                remaining = json.loads(remaining_text or "[]")
            except json.JSONDecodeError as exc:
                raise HelperError("ip rule вернул некорректный JSON после удаления.") from exc
            if any(isinstance(rule, dict) and ours(rule) for rule in remaining):
                raise HelperError("Правило ip rule осталось; состояние сохранено для повторной очистки.")

        nft_table = state["nft_table"]
        code, table_text = _run(["nft", "list", "table", "inet", nft_table], runner=self.runner)
        if code == 0:
            owner = f'comment "Owned by ADGuard VPN Desktop: {_identity(scope, state["uid"])}"'
            if owner not in table_text:
                raise HelperError("Таблица nftables не имеет ожидаемого маркера владения; удаление отменено.")
            self._exec(["nft", "delete", "table", "inet", nft_table])
        elif "No such file" not in table_text and "does not exist" not in table_text:
            raise HelperError("Не удалось проверить таблицу nftables: " + table_text)
        self._state_path(scope).unlink(missing_ok=True)
        return {"active": False, "removed": True, "scope": scope}


def main(argv=None) -> int:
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
        command.add_argument("--mark", required=True, type=lambda value: int(value, 0))
        command.add_argument("--priority", required=True, type=int)
    remove = sub.add_parser("remove")
    remove.add_argument("--scope", required=True)
    remove.add_argument("--allow-running", action="store_true")
    args = parser.parse_args(argv)
    helper = MultiApplicationSplitTunnelHelper()
    try:
        if args.operation == "apply":
            result = helper.apply(
                scope=args.scope, level=args.level, table=args.table, cgroup_path=args.cgroup,
                tunnel_interface=args.tunnel, dns_servers=args.dns_server,
                mark=args.mark, priority=args.priority,
            )
        elif args.operation == "verify":
            result = {"ready": helper.verify_active(
                scope=args.scope, level=args.level, table=args.table, cgroup_path=args.cgroup,
                tunnel_interface=args.tunnel, dns_servers=args.dns_server,
                mark=args.mark, priority=args.priority,
            )}
        else:
            result = helper.remove(scope=args.scope, allow_running=args.allow_running)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0
    except HelperError as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
