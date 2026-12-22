"""Root-only, transactional temporary DNS changes for active NetworkManager devices.

Only active Ethernet/Wi-Fi devices are touched. Connection profiles are never
modified: `nmcli device modify` changes the live device configuration only.
A root-owned state file lets the watchdog restore settings after VPN loss,
application crash, or reboot.
"""
from __future__ import annotations

import argparse
import fcntl
import ipaddress
import json
import os
import pwd
import re
import shutil
import socket
import stat
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Callable

STATE_DIR = Path("/var/lib/adguard-vpn-desktop")
STATE_FILE = STATE_DIR / "dns-runtime.json"
DEVICE_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,15}$")
TUN_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,15}$")
PROVIDER_RE = re.compile(r"^[a-z][a-z0-9_-]{1,31}$")
NFT_TABLE = "adguard_vpn_desktop_dns"


class DNSHelperError(RuntimeError):
    pass


class DNSLockBusy(DNSHelperError):
    """Another DNS operation currently owns the exclusive runtime lock."""
    pass


def _run(argv: list[str], *, runner: Callable = subprocess.run) -> tuple[int, str]:
    try:
        result = runner(argv, text=True, stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT, timeout=12, check=False)
        return int(result.returncode), (result.stdout or "").strip()
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, str(exc)


def _split_nmcli(value: str) -> list[str]:
    return [part for part in re.split(r"[,;\s]+", value.strip()) if part and part != "--"]


class TemporaryDNSHelper:
    def __init__(self, *, state_file: Path = STATE_FILE,
                 runner: Callable = subprocess.run, euid: Callable = os.geteuid,
                 which: Callable = shutil.which, state_owner: Callable[[], int] = lambda: 0):
        self.state_file = Path(state_file)
        self.runner, self.euid, self.which = runner, euid, which
        self.state_owner = state_owner

    def _ensure_state_dir(self):
        self.state_file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        try:
            info = self.state_file.parent.lstat()
        except OSError as exc:
            raise DNSHelperError(f"Не удалось проверить системный каталог DNS-состояния: {exc}") from exc
        if not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode):
            raise DNSHelperError("Каталог DNS-состояния должен быть обычным каталогом, не символической ссылкой.")
        if info.st_uid != self.state_owner():
            raise DNSHelperError("Каталог DNS-состояния принадлежит неожиданному пользователю.")
        os.chmod(self.state_file.parent, 0o700)

    def _locked(self) -> int:
        self._ensure_state_dir()
        lock_path = self.state_file.with_name("dns-runtime.lock")
        flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(lock_path, flags, 0o600)
        try:
            info = os.fstat(fd)
        except OSError as exc:
            os.close(fd)
            raise DNSHelperError(f"Не удалось проверить файл блокировки DNS: {exc}") from exc
        if not stat.S_ISREG(info.st_mode) or info.st_uid != self.state_owner():
            os.close(fd)
            raise DNSHelperError("Небезопасный файл блокировки DNS.")
        try:
            os.fchmod(fd, 0o600)
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            os.close(fd)
            raise DNSLockBusy("Другая операция DNS уже выполняется; watchdog повторит проверку.") from exc
        except OSError as exc:
            os.close(fd)
            raise DNSHelperError(f"Не удалось получить безопасную блокировку DNS: {exc}") from exc
        return fd

    def _exec(self, argv: list[str]) -> str:
        code, output = _run(argv, runner=self.runner)
        if code:
            raise DNSHelperError(output or f"Команда завершилась с кодом {code}: {argv[0]}")
        return output

    def _require_root(self):
        if self.euid() != 0:
            raise DNSHelperError("DNS helper должен выполняться через pkexec от root.")
        if not self.which("nmcli"):
            raise DNSHelperError("NetworkManager CLI (nmcli) не найден.")
        if not self.which("nft"):
            raise DNSHelperError("nftables (nft) не найден; безопасная DNS-защита недоступна.")
        if not self.which("getent"):
            raise DNSHelperError("getent не найден; невозможно проверить работу системного DNS.")

    def _read_state(self) -> dict | None:
        try:
            info = self.state_file.lstat()
        except FileNotFoundError:
            return None
        if not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode):
            raise DNSHelperError("Файл DNS-состояния должен быть обычным файлом.")
        if info.st_uid != self.state_owner() or stat.S_IMODE(info.st_mode) != 0o600:
            raise DNSHelperError("Небезопасный владелец или права файла DNS-состояния.")
        try:
            data = json.loads(self.state_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise DNSHelperError(f"Файл DNS-состояния повреждён: {exc}") from exc
        if not isinstance(data, dict) or data.get("owner") != "adguard-vpn-desktop-dns":
            raise DNSHelperError("Файл DNS-состояния не принадлежит ADGuard VPN Desktop.")
        return data

    def _write_state(self, data: dict):
        self._ensure_state_dir()
        fd, tmp = tempfile.mkstemp(prefix=".dns-runtime-", dir=self.state_file.parent)
        try:
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(data, stream, ensure_ascii=False, sort_keys=True)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(tmp, self.state_file)
            os.chmod(self.state_file, 0o600)
            dfd = os.open(self.state_file.parent, os.O_RDONLY)
            try:
                os.fsync(dfd)
            finally:
                os.close(dfd)
        finally:
            try:
                os.unlink(tmp)
            except FileNotFoundError:
                pass

    def _vpn_status(self, uid: int | None = None) -> tuple[str, str | None]:
        """Return connected/disconnected/unknown; never equate a failed probe with disconnect."""
        if uid is None:
            state = self._read_state()
            uid = state.get("vpn_uid") if state else None
        if uid is None:
            raw_uid = os.environ.get("PKEXEC_UID")
            if raw_uid is None or not raw_uid.isdigit():
                return "unknown", None
            uid = int(raw_uid)
        try:
            account = pwd.getpwuid(int(uid))
        except (KeyError, TypeError, ValueError):
            return "unknown", None
        if int(uid) == 0:
            command = ["adguardvpn-cli", "status"]
        else:
            runuser = self.which("runuser")
            if not runuser:
                return "unknown", None
            runtime_dir = f"/run/user/{int(uid)}"
            command = [
                runuser, "-u", account.pw_name, "--", "env",
                f"HOME={account.pw_dir}",
                f"XDG_DATA_HOME={account.pw_dir}/.local/share",
                f"XDG_RUNTIME_DIR={runtime_dir}",
                f"DBUS_SESSION_BUS_ADDRESS=unix:path={runtime_dir}/bus",
                "PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
                "adguardvpn-cli", "status",
            ]
        code, output = _run(command, runner=self.runner)
        if code:
            return "unknown", None
        clean = re.sub(r"\\x1b\\[[0-9;]*m", "", output)
        match = re.search(r"Connected to .+?running on ([A-Za-z0-9_.:-]+)", clean, re.I)
        if match:
            return "connected", match.group(1)
        if re.search(r"^\\s*(?:(?:AdGuard VPN|VPN)\\s+)?(?:is\\s+)?(?:disconnected|not connected)\\b",
                     clean, re.I | re.M):
            return "disconnected", None
        return "unknown", None

    def _vpn_interface(self, uid: int | None = None) -> str | None:
        state, interface = self._vpn_status(uid)
        return interface if state == "connected" else None

    def _active_devices(self) -> list[tuple[str, str, str]]:
        output = self._exec([
            "nmcli", "--colors", "no", "--terse", "--escape", "yes",
            "--fields", "DEVICE,TYPE,STATE", "device", "status",
        ])
        devices = []
        for line in output.splitlines():
            fields = line.split(":")
            if len(fields) < 3:
                continue
            device, kind, state = (x.replace(r"\\:", ":") for x in fields[:3])
            if not DEVICE_RE.fullmatch(device):
                continue
            if state.casefold() not in ("connected", "100 (connected)"):
                continue
            if kind.casefold() not in ("ethernet", "wifi"):
                continue
            uuid = self._exec(["nmcli", "--get-values", "GENERAL.CON-UUID", "device", "show", device]).strip()
            if uuid and uuid != "--":
                devices.append((device, kind.casefold(), uuid))
        return devices

    def _verify_device_dns(self, device: str, expected: list[str]):
        output = self._exec([
            "nmcli", "--colors", "no", "--terse", "--escape", "no",
            "--fields", "IP4.DNS,IP6.DNS", "device", "show", device,
        ])
        actual = set()
        for line in output.splitlines():
            value = line.split(":", 1)[1] if ":" in line else line
            for token in re.split(r"[,;\s]+", value.strip()):
                if not token:
                    continue
                try:
                    actual.add(str(ipaddress.ip_address(token)))
                except ValueError:
                    continue
        if actual != set(expected):
            raise DNSHelperError(
                f"Проверка DNS на устройстве {device} не пройдена: "
                f"ожидались {', '.join(expected)}, получены {', '.join(sorted(actual)) or 'пусто'}."
            )

    def _install_dns_egress_guard(self, tunnel: str, state: dict):
        """Block classic DNS leaving every interface except loopback and the VPN TUN."""
        code, _ = _run(["nft", "list", "table", "inet", NFT_TABLE], runner=self.runner)
        if code == 0:
            raise DNSHelperError("Таблица DNS-защиты уже существует; автоматическое изменение отменено.")
        self._exec(["nft", "add", "table", "inet", NFT_TABLE])
        state["firewall_installed"] = True
        self._write_state(state)
        self._exec([
            "nft", "add", "chain", "inet", NFT_TABLE, "output",
            "{ type filter hook output priority -150; policy accept; }",
        ])
        if not TUN_RE.fullmatch(tunnel or ""):
            raise DNSHelperError("Недопустимое имя TUN для DNS-защиты.")
        for protocol in ("udp", "tcp"):
            self._exec([
                "nft", "add", "rule", "inet", NFT_TABLE, "output",
                "oifname", "!=", "lo", "oifname", "!=", tunnel,
                protocol, "dport", "53", "drop",
            ])

    def _remove_dns_egress_guard(self):
        code, output = _run(["nft", "list", "table", "inet", NFT_TABLE], runner=self.runner)
        if code == 0:
            self._exec(["nft", "delete", "table", "inet", NFT_TABLE])
        elif not any(marker in output.casefold() for marker in (
            "no such file or directory", "not found", "does not exist",
        )):
            raise DNSHelperError("Не удалось проверить таблицу DNS-защиты: " + (output or "неизвестная ошибка"))

    def _route_via_tun(self, servers: list[str], tunnel: str):
        for server in servers:
            family = "-6" if ":" in server else "-4"
            output = self._exec(["ip", "-j", family, "route", "get", server])
            try:
                routes = json.loads(output or "[]")
                devices = {item.get("dev") for item in routes if isinstance(item, dict)}
            except (ValueError, TypeError) as exc:
                raise DNSHelperError(f"Не удалось разобрать маршрут к DNS {server}.") from exc
            if devices != {tunnel}:
                raise DNSHelperError(
                    f"DNS {server} не маршрутизируется исключительно через VPN {tunnel}."
                )

    @staticmethod
    def _probe_dns(server: str, timeout: float = 2.0):
        """Send a minimal DNS A query directly to the chosen resolver."""
        packet_id = int(time.monotonic_ns() & 0xffff)
        labels = b"".join(bytes((len(part),)) + part.encode("ascii") for part in "example.com".split("."))
        packet = packet_id.to_bytes(2, "big") + b"\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00" + labels + b"\x00\x00\x01\x00\x01"
        family = socket.AF_INET6 if ":" in server else socket.AF_INET
        target = (server, 53, 0, 0) if family == socket.AF_INET6 else (server, 53)
        with socket.socket(family, socket.SOCK_DGRAM) as sock:
            sock.settimeout(timeout)
            sock.sendto(packet, target)
            response, _ = sock.recvfrom(4096)
        if (
            len(response) < 12
            or int.from_bytes(response[:2], "big") != packet_id
            or not (response[2] & 0x80)
            or (response[3] & 0x0F) != 0
            or int.from_bytes(response[6:8], "big") < 1
        ):
            raise DNSHelperError(
                f"DNS-сервер {server} не вернул успешный ответ с записью для example.com."
            )

    def _verify_system_resolution(self):
        """Verify that the host's configured resolver can resolve a real domain."""
        code, output = _run(["getent", "ahosts", "example.com"], runner=self.runner)
        if code != 0 or not output.strip():
            raise DNSHelperError(
                "Системный DNS не смог разрешить example.com после применения настроек. "
                "Исходные DNS будут восстановлены. " + (output or f"Код getent: {code}")
            )

    def apply(self, *, provider: str, servers: list[str], tunnel: str) -> dict:
        self._require_root()
        lock_fd = self._locked()
        try:
            return self._apply_locked(provider=provider, servers=servers, tunnel=tunnel)
        finally:
            os.close(lock_fd)

    def _apply_locked(self, *, provider: str, servers: list[str], tunnel: str) -> dict:
        self._require_root()
        if not PROVIDER_RE.fullmatch(provider or ""):
            raise DNSHelperError("Недопустимый идентификатор DNS-провайдера.")
        if not TUN_RE.fullmatch(tunnel or ""):
            raise DNSHelperError("Недопустимое имя VPN-интерфейса.")
        try:
            normalized = list(dict.fromkeys(str(ipaddress.ip_address(x)) for x in servers))
        except (ValueError, TypeError) as exc:
            raise DNSHelperError("Список DNS содержит некорректный IP-адрес.") from exc
        if not normalized:
            raise DNSHelperError("Список DNS-серверов пуст.")
        raw_uid = os.environ.get("PKEXEC_UID")
        if raw_uid is None or not raw_uid.isdigit():
            raise DNSHelperError("Polkit не передал UID пользователя, запустившего DNS-применение.")
        vpn_uid = int(raw_uid)
        if self._vpn_interface(vpn_uid) != tunnel:
            raise DNSHelperError("AdGuard VPN CLI не подтверждает указанный активный TUN.")
        if self._read_state() is not None:
            raise DNSHelperError("Временный DNS уже применён. Сначала восстановите исходные настройки.")
        snapshots = []
        for device, kind, uuid in self._active_devices():
            snapshots.append({
                "device": device, "type": kind, "uuid": uuid,
            })
        if not snapshots:
            raise DNSHelperError("Не найдено активных Ethernet/Wi-Fi подключений для временного DNS.")
        state = {
            "owner": "adguard-vpn-desktop-dns", "version": 2,
            "provider": provider, "servers": normalized, "tunnel": tunnel,
            "vpn_uid": vpn_uid, "firewall_table": NFT_TABLE, "firewall_installed": False,
            "devices": snapshots, "applied_devices": [], "phase": "intent",
        }
        self._write_state(state)
        applied = []
        try:
            self._install_dns_egress_guard(tunnel, state)
            state["phase"] = "guarded"
            self._write_state(state)
            self._route_via_tun(normalized, tunnel)
            for server in normalized:
                try:
                    self._probe_dns(server)
                except (OSError, DNSHelperError) as exc:
                    raise DNSHelperError(f"Проверка доступности DNS {server} не пройдена: {exc}") from exc
            v4 = " ".join(x for x in normalized if ":" not in x)
            v6 = " ".join(x for x in normalized if ":" in x)
            for item in snapshots:
                dev = item["device"]
                args = ["nmcli", "device", "modify", dev,
                        "ipv4.dns", v4, "ipv4.ignore-auto-dns", "yes",
                        "ipv4.dns-priority", "-32768",
                        "ipv6.dns", v6, "ipv6.ignore-auto-dns", "yes",
                        "ipv6.dns-priority", "-32768"]
                state["applied_devices"] = [x["device"] for x in applied] + [dev]
                state["phase"] = "applying"
                self._write_state(state)
                self._exec(args)
                applied.append(item)
                self._verify_device_dns(dev, normalized)
            state["phase"] = "verifying-system-dns"
            state["applied_devices"] = [x["device"] for x in applied]
            self._write_state(state)
            self._verify_system_resolution()
            state["phase"] = "active"
            self._write_state(state)
            return {"active": True, "provider": provider, "devices": state["applied_devices"],
                    "servers": normalized, "tunnel": tunnel}
        except Exception as exc:
            try:
                self._restore_locked()
            except Exception as rollback_exc:
                raise DNSHelperError(
                    f"Применение DNS не завершено; критическая ошибка отката: {rollback_exc}. "
                    f"Состояние сохранено: {self.state_file}"
                ) from exc
            raise DNSHelperError(f"DNS не применён; исходные настройки восстановлены: {exc}") from exc

    def restore(self) -> dict:
        self._require_root()
        lock_fd = self._locked()
        try:
            return self._restore_locked()
        finally:
            os.close(lock_fd)

    def _restore_locked(self) -> dict:
        """Return each still-matching device to its current NetworkManager profile.

        Do not replay saved DNS IPs: they may be stale after DHCP renewal or
        IPv6 RA/DHCPv6 changes. Reapply the active profile so NetworkManager
        resolves the current static/DHCP/RA DNS state itself.
        """
        self._require_root()
        state = self._read_state()
        if state is None:
            return {"restored": True, "already_clear": True}
        failures, restored = [], []
        applied_devices = state.get("applied_devices")
        if applied_devices is None:
            applied_devices = [item.get("device") for item in state.get("devices", [])]
        applied_set = set(applied_devices)
        for item in reversed(state.get("devices", [])):
            device, uuid = item.get("device"), item.get("uuid")
            if device not in applied_set:
                continue
            if not isinstance(device, str) or not DEVICE_RE.fullmatch(device):
                failures.append("Некорректное имя устройства в резервной копии.")
                continue
            active_now = {name: con_uuid for name, _kind, con_uuid in self._active_devices()}
            if active_now.get(device) != uuid:
                # The original activation is gone. Its temporary applied
                # connection is gone too; never touch a replacement profile.
                restored.append(device + " (подключение уже отключено/заменено)")
                continue
            try:
                self._exec(["nmcli", "device", "reapply", device])
                current = {name: con_uuid for name, _kind, con_uuid in self._active_devices()}
                if current.get(device) != uuid:
                    raise DNSHelperError(
                        "активное подключение изменилось во время восстановления; "
                        "новый профиль не затронут"
                    )
                restored.append(device)
            except Exception as exc:
                failures.append(f"{device}: {exc}")
        # Once matching NetworkManager activations have been reapplied, the
        # temporary override is gone. Remove the VPN-only DNS guard before probing
        # the restored resolver: DHCP/router DNS may be a private LAN address
        # reachable only through a physical interface. Keeping the guard while
        # getent fails can itself prevent that resolver from working.
        if failures:
            state["phase"] = "restore-pending"
            self._write_state(state)
            raise DNSHelperError(
                "Не удалось восстановить временно изменённые настройки DNS; "
                "DNS-защита и состояние сохранены; watchdog повторит попытку: "
                + "; ".join(failures)
            )
        if state.get("firewall_installed"):
            try:
                self._remove_dns_egress_guard()
                state["firewall_installed"] = False
            except DNSHelperError as exc:
                state["phase"] = "restore-pending"
                self._write_state(state)
                raise DNSHelperError(
                    "Настройки NetworkManager восстановлены, но не удалось снять "
                    "временную DNS-защиту; watchdog повторит попытку: " + str(exc)
                ) from exc
        self.state_file.unlink(missing_ok=True)

        # Resolver health is separate from restoration of the saved
        # NetworkManager activation. Never retain the VPN-only firewall rule
        # after the original DNS configuration has been restored.
        try:
            self._verify_system_resolution()
        except Exception as exc:
            return {
                "restored": True,
                "devices": restored,
                "resolver_ok": False,
                "resolver_warning": str(exc),
            }
        return {"restored": True, "devices": restored, "resolver_ok": True}

    def status(self) -> dict:
        self._require_root()
        state = self._read_state()
        if state is None:
            return {"active": False}
        return {"active": True, "provider": state.get("provider"),
                "devices": state.get("applied_devices", []),
                "servers": state.get("servers", []), "tunnel": state.get("tunnel"),
                "phase": state.get("phase")}

    def watchdog_once(self) -> bool:
        """Restore on VPN loss and re-install DNS egress protection if nftables was reset."""
        self._require_root()
        try:
            lock_fd = self._locked()
        except DNSLockBusy:
            # A GUI apply/restore owns the transaction. This is normal
            # contention; skip this two-second watchdog tick without noise.
            return False
        try:
            state = self._read_state()
            if state is None:
                return False
            vpn_state, vpn_interface = self._vpn_status(state.get("vpn_uid"))
            if vpn_state == "unknown":
                # A timeout, CLI error, missing executable or unrecognized
                # output is not proof that the tunnel has gone away. Preserve
                # recovery state and make sure the classic-DNS guard remains.
                if state.get("firewall_installed"):
                    code, _ = _run(
                        ["nft", "list", "table", "inet", NFT_TABLE],
                        runner=self.runner,
                    )
                    if code != 0:
                        self._install_dns_egress_guard(state.get("tunnel"), state)
                return False
            if vpn_state == "disconnected" or vpn_interface != state.get("tunnel"):
                self._restore_locked()
                return True
            if state.get("firewall_installed"):
                code, _ = _run(["nft", "list", "table", "inet", NFT_TABLE], runner=self.runner)
                if code != 0:
                    devices = [item.get("device") for item in state.get("devices", [])]
                    self._install_dns_egress_guard(state.get("tunnel"), state)
                    return True
            return False
        finally:
            os.close(lock_fd)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="adguard-vpn-desktop-dns-helper")
    sub = parser.add_subparsers(dest="operation", required=True)
    apply = sub.add_parser("apply")
    apply.add_argument("--provider", required=True)
    apply.add_argument("--tunnel", required=True)
    apply.add_argument("--dns-server", action="append", required=True)
    sub.add_parser("restore")
    sub.add_parser("status")
    sub.add_parser("watchdog-once")
    args = parser.parse_args(argv)
    helper = TemporaryDNSHelper()
    try:
        if args.operation == "apply":
            result = helper.apply(provider=args.provider, servers=args.dns_server, tunnel=args.tunnel)
        elif args.operation == "restore":
            result = helper.restore()
        elif args.operation == "status":
            result = helper.status()
        else:
            result = {"restored": helper.watchdog_once()}
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0
    except DNSHelperError as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
