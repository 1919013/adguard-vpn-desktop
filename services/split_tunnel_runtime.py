"""Orchestrate fail-closed application launch, VPN monitoring and DNS checks."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import threading
from pathlib import Path

from core.commands import run_cli
from services.dns_leak_guard import DNSLeakGuard
from services.polkit_split_tunnel import PolkitSplitTunnelClient
from services.routing_inspector import RoutingInspector
from services.split_tunnel_launch_gate import SplitTunnelLaunchGate, LaunchGateError
from services.split_tunnel_planner import build_split_tunnel_plan
from services.vpn_status_watcher import VPNStatusWatcher


class SplitTunnelRuntimeError(RuntimeError):
    pass


def read_cli_split_tunnel_config(runner=run_cli) -> dict:
    code, output = runner(["config", "show"], timeout=12)
    if code:
        raise SplitTunnelRuntimeError(
            "Не удалось прочитать конфигурацию AdGuard VPN CLI: " + (output or "ошибка CLI")
        )
    def capture(pattern):
        match = re.search(pattern, output or "", re.IGNORECASE | re.MULTILINE)
        return match.group(1).upper() if match else None

    vpn_mode = capture(r"^\s*(?:VPN\s+)?Mode\s*[:=]\s*(TUN|SOCKS)\b")
    routing_mode = capture(r"^\s*(?:VPN\s+)?(?:(?:TUN|tunnel)\s+)?Routing\s+Mode\s*[:=]\s*(SCRIPT|AUTO|NONE)\b")
    dns_match = re.search(
        r"^\s*Change\s+system\s+DNS\s*[:=]\s*(on|off|yes|no|true|false)\b",
        output or "", re.IGNORECASE | re.MULTILINE,
    )
    dns_enabled = bool(dns_match and dns_match.group(1).casefold() in ("on", "yes", "true"))
    if vpn_mode != "TUN" or routing_mode != "SCRIPT" or not dns_enabled:
        raise SplitTunnelRuntimeError(
            "Раздельный туннель заблокирован. Требуются режим TUN, режим маршрутизации SCRIPT "
            "и Change system DNS: on. Текущая конфигурация не распознана или не соответствует требованиям."
        )
    return {"vpn_mode": vpn_mode, "routing_mode": routing_mode, "change_system_dns": dns_enabled}



class SplitTunnelRuntime:
    """Run multiple selected apps in independent scopes over one VPN session."""

    def __init__(self, *, inspector=None, dns_guard=None, watcher=None,
                 helper=None, gate=None, runner=run_cli, session=None):
        self.runner = runner
        self.inspector = inspector or RoutingInspector()
        self.dns_guard = dns_guard or DNSLeakGuard()
        self.watcher = watcher or VPNStatusWatcher(runner=runner)
        self.gate = gate or SplitTunnelLaunchGate()
        if session is not None:
            self.session = session
            self.helper = session.helper
        elif helper is not None:
            from services.split_tunnel_session import SplitTunnelSession
            self.helper = helper
            self.session = SplitTunnelSession(helper)
        else:
            from services.split_tunnel_session import get_session
            self.session = get_session()
            self.helper = self.session.helper

    def stop_routing(self, desktop_id: str, timeout: float = 15.0) -> bool:
        """Remove only this app's VPN scope; leave its process running."""
        from services.split_tunnel_session import SplitTunnelSessionError
        try:
            return self.session.request_stop(desktop_id, timeout)
        except SplitTunnelSessionError as exc:
            raise SplitTunnelRuntimeError(str(exc)) from exc

    @staticmethod
    def _nft_table_is_absent() -> bool:
        nft = shutil.which("nft")
        if not nft:
            return False
        try:
            result = subprocess.run(
                [nft, "list", "tables"], text=True,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                timeout=8, check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return False
        return result.returncode == 0 and not any(
            line.strip() == "table inet adguard_vpn_desktop"
            for line in result.stdout.splitlines()
        )

    @staticmethod
    def _already_running(application) -> bool:
        executable = Path(application.exec_argv[0]).name
        flatpak_id = application.desktop_id.removesuffix(".desktop")
        proc = Path("/proc")
        try:
            entries = list(proc.iterdir())
        except OSError:
            return True
        for entry in entries:
            if not entry.name.isdigit() or int(entry.name) == os.getpid():
                continue
            try:
                raw = (entry / "cmdline").read_bytes()
                argv = [part.decode("utf-8", "replace") for part in raw.split(b"\\0") if part]
                comm = (entry / "comm").read_text(encoding="utf-8").strip()
            except OSError:
                continue
            if application.flatpak:
                name_tokens = [
                    token.casefold() for token in re.findall(r"[A-Za-z0-9]{4,}", application.name)
                ]
                if flatpak_id in argv or any(token in comm.casefold() for token in name_tokens):
                    return True
            if not application.flatpak and (comm == executable or (argv and Path(argv[0]).name == executable)):
                return True
        return False

    @staticmethod
    def _snapshot_uses_session(snapshot, policy: dict) -> bool:
        table = policy.get("table")
        tunnel = policy.get("tunnel")
        if not snapshot.connected or snapshot.tunnel_interface != tunnel:
            return False
        if len(snapshot.vpn_tables) != 1 or str(snapshot.vpn_tables[0]) != str(table):
            return False
        for routes in (snapshot.ipv4_routes, snapshot.ipv6_routes):
            if not any(
                route.get("dev") == tunnel
                and str(route.get("table")) == str(table)
                and route.get("dst", "default") in ("default", "0.0.0.0/0", "::/0")
                for route in routes
            ):
                return False
        return True

    def launch(self, application, on_ready=None) -> int:
        from services.split_tunnel_session import SplitTunnelSessionError

        if self._already_running(application):
            raise SplitTunnelRuntimeError(
                "Обнаружен уже запущенный экземпляр приложения. Сначала полностью закрой его: "
                "подхватывать работающие процессы в VPN scope нельзя."
            )
        if application.dbus_activatable:
            raise SplitTunnelRuntimeError(
                "Приложение использует D-Bus activation; запуск в отдельной cgroup пока запрещён."
            )
        config = read_cli_split_tunnel_config(self.runner)
        snapshot = self.inspector.inspect()
        if not snapshot.connected or not snapshot.tunnel_interface:
            raise SplitTunnelRuntimeError("AdGuard VPN CLI не подтвердил активный TUN-туннель.")
        dns = self.dns_guard.inspect(snapshot.tunnel_interface)
        if not dns["ready"]:
            raise SplitTunnelRuntimeError(
                "DNS-защита не подтверждена; приложение не будет запущено:\\n- "
                + "\\n- ".join(dns["reasons"])
            )

        if self.session.count() == 0:
            table_absent = self._nft_table_is_absent()
            if not table_absent:
                try:
                    self.helper.remove()
                except Exception as exc:
                    raise SplitTunnelRuntimeError(
                        "Не удалось безопасно очистить оставшиеся правила ADGuard VPN Desktop: " + str(exc)
                    ) from exc
                table_absent = self._nft_table_is_absent()
            if not table_absent:
                raise SplitTunnelRuntimeError(
                    "Нельзя безопасно создать правила: таблица nftables уже существует "
                    "или nft недоступен; существующая таблица не была изменена."
                )
        else:
            table_absent = False
            policy = self.session.policy
            if policy is None or not self._snapshot_uses_session(snapshot, policy):
                raise SplitTunnelRuntimeError(
                    "Параметры активной VPN-сессии изменились. Новое приложение не будет присоединено."
                )
            if tuple(sorted(set(dns["servers"]))) != tuple(policy["dns_servers"]):
                raise SplitTunnelRuntimeError(
                    "Набор DNS-серверов изменился относительно уже защищаемых приложений."
                )

        watch = self.watcher.start(snapshot.tunnel_interface)
        if watch.cancel_event.is_set():
            watch.stop()
            raise SplitTunnelRuntimeError("VPN отключён или изменил TUN до запуска приложения.")

        stop_event = threading.Event()
        stopped_event = threading.Event()
        stop_error: list[str] = []
        policy_for_app = {"apply_attempted": False}
        try:
            def apply_rules(cgroup_path: str):
                parts = [part for part in cgroup_path.split("/") if part]
                if not parts:
                    raise SplitTunnelRuntimeError("Пустой путь cgroup v2.")
                scope, level = parts[-1], len(parts)

                # The first app establishes shared routing. A concurrent second
                # launch may race this check; begin_app serializes and reconciles it.
                current = self.session.policy
                if current is None:
                    plan = build_split_tunnel_plan(
                        snapshot, cgroup_path,
                        routing_mode=config["routing_mode"],
                        dns_policy_ready=dns["ready"],
                        nft_table_absent=True,
                    )
                    if not plan.ready or plan.route_table is None or plan.rule_priority is None:
                        raise SplitTunnelRuntimeError(
                            "План маршрутизации не прошёл проверку:\\n- " + "\\n- ".join(plan.reasons)
                        )
                    table, priority = plan.route_table, plan.rule_priority
                else:
                    if not self._snapshot_uses_session(snapshot, current):
                        raise SplitTunnelRuntimeError("TUN или таблица VPN не совпадают с активной общей сессией.")
                    table, priority = current["table"], current["priority"]
                policy_for_app.update({
                    "scope": scope, "level": level, "cgroup_path": cgroup_path,
                    "table": table, "priority": priority, "apply_attempted": True,
                })
                self.session.begin_app(
                    desktop_id=application.desktop_id, name=application.name,
                    scope=scope, level=level, cgroup_path=cgroup_path,
                    tunnel=snapshot.tunnel_interface,
                    dns_servers=tuple(dns["servers"]), table=table, priority=priority,
                    stop_event=stop_event, stopped_event=stopped_event,
                    stop_error=stop_error,
                )

            def verify_rules(_cgroup_path: str) -> bool:
                return self.session.verify_app(application.desktop_id)

            def remove_rules():
                if policy_for_app.get("apply_attempted"):
                    self.session.end_app(application.desktop_id)

            return self.gate.run(
                application.exec_argv, application.desktop_id,
                apply_rules=apply_rules, verify_rules=verify_rules,
                remove_rules=remove_rules, cancel_event=watch.cancel_event,
                stop_routing_event=stop_event,
                routing_stopped_event=stopped_event,
                routing_stop_error=stop_error,
                on_ready=on_ready,
            )
        except (LaunchGateError, SplitTunnelSessionError) as exc:
            raise SplitTunnelRuntimeError(str(exc)) from exc
        finally:
            watch.stop()
