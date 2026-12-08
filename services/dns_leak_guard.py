"""Read-only DNS leak preflight and active DNS reachability probe.

The guard verifies that the system resolver matches the AdGuard VPN CLI
upstreams, each upstream routes through the active TUN, and a real DNS query
receives a valid answer. It never changes host resolver settings.
"""
from __future__ import annotations

import ipaddress
import json
import os
import re
import secrets
import socket
import struct
import subprocess
from pathlib import Path
from typing import Callable


def _default_runner(argv: list[str], timeout: int = 8) -> tuple[int, str]:
    try:
        result = subprocess.run(
            argv, text=True, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, timeout=timeout, check=False,
        )
        return result.returncode, result.stdout.strip()
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, str(exc)


def _nameservers(text: str) -> tuple[str, ...]:
    result = []
    for line in text.splitlines():
        fields = line.split("#", 1)[0].split()
        if len(fields) >= 2 and fields[0].casefold() == "nameserver":
            try:
                result.append(str(ipaddress.ip_address(fields[1])))
            except ValueError:
                continue
    return tuple(dict.fromkeys(result))


def _dns_question(domain: str, transaction_id: int) -> bytes:
    labels = domain.rstrip(".").split(".")
    if not labels or any(not label or len(label.encode("idna")) > 63 for label in labels):
        raise ValueError("Некорректное доменное имя для DNS-проверки.")
    qname = b"".join(bytes([len(label.encode("idna"))]) + label.encode("idna") for label in labels) + b"\x00"
    return struct.pack("!HHHHHH", transaction_id, 0x0100, 1, 0, 0, 0) + qname + struct.pack("!HH", 1, 1)


def _probe_dns_server(server: str, *, domain: str = "example.com", timeout: float = 3.0) -> bool:
    """Send a direct UDP DNS A query; caller must first verify the route via TUN."""
    address = ipaddress.ip_address(server)
    family = socket.AF_INET6 if address.version == 6 else socket.AF_INET
    transaction_id = secrets.randbits(16)
    packet = _dns_question(domain, transaction_id)
    destination = (str(address), 53, 0, 0) if family == socket.AF_INET6 else (str(address), 53)
    try:
        with socket.socket(family, socket.SOCK_DGRAM) as sock:
            sock.settimeout(timeout)
            sock.sendto(packet, destination)
            response, _ = sock.recvfrom(4096)
        if len(response) < 12:
            return False
        response_id, flags, questions, answers, _authority, _additional = struct.unpack("!HHHHHH", response[:12])
        return (
            response_id == transaction_id
            and bool(flags & 0x8000)
            and (flags & 0x000F) == 0
            and not bool(flags & 0x0200)
            and questions == 1
            and answers > 0
        )
    except (OSError, ValueError, struct.error):
        return False


class DNSLeakGuard:
    """Verify resolver configuration, TUN routes and real DNS reachability."""

    def __init__(self, *, runner: Callable = _default_runner,
                 resolv_conf: Path = Path("/etc/resolv.conf"),
                 cli_resolv_conf: Path | None = None,
                 home: Path | None = None,
                 probe: Callable[[str], bool] = _probe_dns_server):
        self.runner = runner
        self.resolv_conf = Path(resolv_conf)
        base = Path(home or Path.home())
        data_home = Path(os.environ.get("XDG_DATA_HOME", base / ".local/share"))
        self.cli_resolv_conf = Path(
            cli_resolv_conf or data_home / "adguardvpn-cli" / "resolv.conf"
        )
        self.probe = probe

    def read_cli_upstreams(self) -> tuple[str, ...]:
        """Return validated upstream IPs from the official CLI resolver file."""
        try:
            text = self.cli_resolv_conf.read_text(encoding="utf-8")
        except OSError as exc:
            raise RuntimeError(f"Не удалось прочитать DNS-файл AdGuard VPN CLI: {exc}") from exc
        servers = _nameservers(text)
        if not servers:
            raise RuntimeError("В DNS-файле AdGuard VPN CLI не найдены корректные nameserver.")
        return servers

    def inspect(self, tunnel_interface: str) -> dict:
        reasons = []
        if not re.fullmatch(r"[A-Za-z0-9_.:-]{1,15}", tunnel_interface or ""):
            return {"ready": False, "servers": (), "probed_servers": (), "reasons": ("Не определён безопасный TUN-интерфейс.",)}
        try:
            cli_servers = self.read_cli_upstreams()
            active_text = self.resolv_conf.read_text(encoding="utf-8")
        except (OSError, RuntimeError) as exc:
            return {"ready": False, "servers": (), "probed_servers": (), "reasons": (str(exc),)}

        active_servers = _nameservers(active_text)
        if not active_servers:
            reasons.append("В системном /etc/resolv.conf не обнаружены DNS-серверы.")
        if any(server in {"127.0.0.53", "127.0.0.1", "::1"} for server in active_servers):
            reasons.append("Обнаружен локальный DNS-stub; upstream systemd-resolved/dnsmasq пока не проверяется безопасно.")
        if set(active_servers) != set(cli_servers):
            reasons.append("Системные DNS-серверы не совпадают с DNS-серверами AdGuard VPN CLI.")

        route_verified = []
        for server in cli_servers:
            family = "-6" if ":" in server else "-4"
            code, output = self.runner(["ip", "-j", family, "route", "get", server], timeout=8)
            if code:
                reasons.append(f"Не удалось проверить маршрут до DNS-сервера {server}: {output}")
                continue
            try:
                routes = json.loads(output or "[]")
                devs = {item.get("dev") for item in routes if isinstance(item, dict)}
            except (ValueError, TypeError):
                devs = set()
            if devs != {tunnel_interface}:
                reasons.append(f"DNS-сервер {server} не подтверждён через {tunnel_interface} (маршрут: {', '.join(sorted(str(x) for x in devs)) or 'неизвестен'}).")
            else:
                route_verified.append(server)

        probed_servers = []
        for server in route_verified:
            try:
                reachable = bool(self.probe(server))
            except Exception:
                reachable = False
            if reachable:
                probed_servers.append(server)
            else:
                reasons.append(f"Реальный DNS-запрос к {server} не получил корректного ответа.")

        return {
            "ready": not reasons and len(probed_servers) == len(cli_servers),
            "servers": cli_servers,
            "probed_servers": tuple(probed_servers),
            "reasons": tuple(reasons),
        }
