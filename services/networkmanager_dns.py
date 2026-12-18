"""Read-only NetworkManager/DHCP DNS inventory and fail-closed guard.

This module deliberately does not write NetworkManager settings.  In
particular, it never edits persistent connection profiles or /etc/resolv.conf.
A runtime writer will only be enabled after a supported NetworkManager
D-Bus applied-connection update/restore path is implemented and tested.
"""
from __future__ import annotations

import ipaddress
import json
import os
import re
import subprocess
from pathlib import Path
from typing import Callable


class NetworkManagerDNSError(RuntimeError):
    """Raised when NetworkManager DNS state cannot be inspected safely."""


def _runner(argv: list[str], timeout: int = 12) -> tuple[int, str]:
    try:
        result = subprocess.run(
            argv, text=True, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, timeout=timeout, check=False,
        )
        return result.returncode, result.stdout.strip()
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, str(exc)


def _split_nmcli(output: str) -> list[list[str]]:
    """Split nmcli terse fields, respecting its backslash escaping."""
    rows = []
    for line in output.splitlines():
        fields, current, escaped = [], [], False
        for char in line:
            if escaped:
                current.append(char)
                escaped = False
            elif char == chr(92):
                escaped = True
            elif char == ":":
                fields.append("".join(current))
                current = []
            else:
                current.append(char)
        if escaped:
            current.append(chr(92))
        fields.append("".join(current))
        if any(fields):
            rows.append(fields)
    return rows


def _csv_values(value: str) -> list[str]:
    return [item.strip() for item in re.split(r"[,;\s]+", value or "") if item.strip()]


def _valid_ip_list(values: list[str]) -> tuple[list[str], list[str]]:
    good, bad = [], []
    for value in values:
        try:
            good.append(str(ipaddress.ip_address(value)))
        except ValueError:
            bad.append(value)
    return list(dict.fromkeys(good)), bad


class NetworkManagerDNSInventory:
    """Collect effective and per-connection DNS state without modifying it."""

    DEVICE_FIELDS = (
        "GENERAL.DEVICE,GENERAL.TYPE,GENERAL.STATE,GENERAL.CONNECTION,"
        "GENERAL.CON-UUID,IP4.ADDRESS,IP4.GATEWAY,IP4.DNS,IP4.DOMAIN,"
        "IP6.ADDRESS,IP6.GATEWAY,IP6.DNS,IP6.DOMAIN,"
        "DHCP4.OPTION,DHCP6.OPTION,GENERAL.DBUS-PATH"
    )
    PROFILE_FIELDS = (
        "connection.id,connection.uuid,connection.type,"
        "ipv4.method,ipv4.ignore-auto-dns,ipv4.dns,ipv4.dns-search,"
        "ipv4.dns-priority,ipv6.method,ipv6.ignore-auto-dns,ipv6.dns,"
        "ipv6.dns-search,ipv6.dns-priority"
    )

    def __init__(
        self, *, runner: Callable = _runner,
        resolv_conf: str | os.PathLike = "/etc/resolv.conf",
    ):
        self.runner = runner
        self.resolv_conf = Path(resolv_conf)

    def _run(self, argv: list[str]) -> str:
        code, output = self.runner(argv)
        if code:
            raise NetworkManagerDNSError(f"{' '.join(argv[:3])}: {output}")
        return output

    def _resolver_file(self) -> dict:
        result = {
            "path": str(self.resolv_conf),
            "exists": self.resolv_conf.exists(),
            "symlink": None,
            "resolved_path": None,
            "nameservers": [],
            "search_domains": [],
            "stub_detected": False,
            "error": None,
        }
        try:
            if result["exists"]:
                if self.resolv_conf.is_symlink():
                    result["symlink"] = os.readlink(self.resolv_conf)
                result["resolved_path"] = str(self.resolv_conf.resolve(strict=True))
                content = self.resolv_conf.read_text(encoding="utf-8")
                for line in content.splitlines():
                    fields = line.split("#", 1)[0].split()
                    if len(fields) >= 2 and fields[0].casefold() == "nameserver":
                        try:
                            result["nameservers"].append(
                                str(ipaddress.ip_address(fields[1]))
                            )
                        except ValueError:
                            result["error"] = f"Invalid nameserver: {fields[1]}"
                    elif fields and fields[0].casefold() in {"search", "domain"}:
                        result["search_domains"].extend(fields[1:])
                result["nameservers"] = list(dict.fromkeys(result["nameservers"]))
                result["search_domains"] = list(dict.fromkeys(result["search_domains"]))
                result["stub_detected"] = any(
                    ipaddress.ip_address(item).is_loopback
                    or ipaddress.ip_address(item).is_link_local
                    for item in result["nameservers"]
                )
        except OSError as exc:
            result["error"] = str(exc)
        return result

    def _inspect_dbus_device(self, device_path: str | None) -> dict:
        """Read-only introspection of the active device D-Bus API."""
        if not device_path or not re.fullmatch(
            r"/org/freedesktop/NetworkManager/Devices/[0-9]+", device_path
        ):
            return {
                "device_path": device_path,
                "available": False,
                "get_applied_connection": False,
                "reapply": False,
                "error": "Нет проверенного D-Bus object path устройства.",
            }
        code, output = self.runner([
            "busctl", "--system", "--no-pager", "introspect",
            "org.freedesktop.NetworkManager", device_path,
            "org.freedesktop.NetworkManager.Device",
        ])
        if code:
            return {
                "device_path": device_path,
                "available": False,
                "get_applied_connection": False,
                "reapply": False,
                "error": output or "D-Bus introspection failed",
            }
        methods = {}
        for line in output.splitlines():
            columns = line.split()
            if len(columns) >= 4 and columns[1] == "method":
                methods[columns[0]] = {
                    "input": columns[2],
                    "output": columns[3],
                    "line": line.strip(),
                }
        get_sig = methods.get("GetAppliedConnection", {})
        reapply_sig = methods.get("Reapply", {})
        get_applied = (
            get_sig.get("input") == "u"
            and get_sig.get("output") == "(a{sa{sv}}t)"
        )
        reapply = (
            reapply_sig.get("input") == "a{sa{sv}}tu"
            and reapply_sig.get("output") == "-"
        )
        return {
            "device_path": device_path,
            "available": True,
            "get_applied_connection": get_applied,
            "reapply": reapply,
            "methods": {
                name: methods[name]["line"]
                for name in ("GetAppliedConnection", "Reapply")
                if name in methods
            },
            "error": None if get_applied and reapply else
                "Методы отсутствуют или их сигнатуры не совпадают с ожидаемым API.",
        }

    def inspect(self) -> dict:
        # Verify NetworkManager is actually available before trusting nmcli output.
        self._run(["nmcli", "--colors", "no", "general", "status"])
        raw_devices = self._run([
            "nmcli", "--colors", "no", "--terse", "--escape", "yes",
            "--fields", self.DEVICE_FIELDS, "device", "show",
        ])
        devices = []
        for fields in _split_nmcli(raw_devices):
            # nmcli device show is key:value rows rather than a table.
            if len(fields) < 2:
                continue
            key, value = fields[0], fields[1]
            if key == "GENERAL.DEVICE":
                devices.append({"device": value, "raw": {}})
            if devices:
                devices[-1]["raw"][key] = value

        raw_active = self._run([
            "nmcli", "--colors", "no", "--terse", "--escape", "yes",
            "--fields", "NAME,UUID,TYPE,DEVICE", "connection", "show", "--active",
        ])
        active = []
        for fields in _split_nmcli(raw_active):
            if len(fields) >= 4:
                active.append({
                    "name": fields[0], "uuid": fields[1],
                    "type": fields[2], "device": fields[3],
                })

        for connection in active:
            raw = self._run([
                "nmcli", "--colors", "no", "--terse", "--escape", "yes",
                "--fields", self.PROFILE_FIELDS, "connection", "show",
                "uuid", connection["uuid"],
            ])
            settings = {}
            for fields in _split_nmcli(raw):
                if len(fields) >= 2:
                    settings[fields[0]] = ":".join(fields[1:])
            connection["settings"] = settings

        dbus_devices = []
        for device in devices:
            path = device["raw"].get("GENERAL.DBUS-PATH")
            dbus_devices.append({
                "device": device.get("device"),
                **self._inspect_dbus_device(path),
            })

        resolver = self._resolver_file()
        active_dns = []
        for device in devices:
            raw = device["raw"]
            for key in ("IP4.DNS", "IP6.DNS"):
                for actual_key, value in raw.items():
                    if actual_key == key or actual_key.startswith(key + "["):
                        if value:
                            active_dns.extend(_csv_values(value))
        active_dns, invalid = _valid_ip_list(active_dns)
        resolver_dns = resolver["nameservers"]
        warnings = []
        if resolver["error"]:
            warnings.append("Не удалось полностью прочитать /etc/resolv.conf.")
        if resolver["stub_detected"]:
            warnings.append(
                "Обнаружен loopback/link-local DNS resolver; upstream и split-DNS "
                "не определены. Изменение DNS запрещено."
            )
        if not active:
            warnings.append("Нет активных подключений NetworkManager.")
        if invalid:
            warnings.append("NetworkManager вернул нераспознанные DNS-значения.")
        if set(active_dns) != set(resolver_dns):
            warnings.append(
                "Эффективный DNS в /etc/resolv.conf отличается от DNS активных "
                "интерфейсов; возможен локальный resolver или другой DNS backend."
            )
        return {
            "networkmanager_available": True,
            "active_connections": active,
            "devices": devices,
            "dbus_devices": dbus_devices,
            "resolver": resolver,
            "effective_interface_dns": active_dns,
            "invalid_dns_values": invalid,
            "warnings": warnings,
            "changes_made": False,
            "write_supported": False,
            "write_block_reason": (
                "Временное применение и точное восстановление DNS через "
                "NetworkManager D-Bus ещё не реализованы и не проверены. "
                "Сохранённые профили и /etc/resolv.conf не изменялись."
            ),
        }

    def apply_temporary_dns(self, *_args, **_kwargs):
        """Fail closed until runtime-only D-Bus apply/restore is verified."""
        raise NetworkManagerDNSError(
            "Изменение DNS заблокировано: безопасный runtime-only механизм "
            "применения и восстановления NetworkManager ещё не реализован. "
            "Постоянные профили и /etc/resolv.conf не будут изменяться."
        )

    def restore_temporary_dns(self, *_args, **_kwargs):
        raise NetworkManagerDNSError(
            "Временные изменения DNS этой версией не создаются; восстановление "
            "невозможно без подтверждённого runtime snapshot."
        )
