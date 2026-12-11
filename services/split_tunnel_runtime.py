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


def _normalise_config_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(value).casefold())


def _config_pairs(output: str):
    """Read both the CLI's human-readable key/value output and JSON variants."""
    import json

    pairs = []
    raw = (output or "").strip()
    parsed_json = False
    if raw.startswith("{"):
        # Some CLI builds emit JSON-like boolean tokens in uppercase. Normalize
        # only unquoted boolean values after a colon before strict JSON parsing.
        json_candidate = re.sub(
            r'(:\\s*)TRUE(?=\\s*[,}])', r'\\1true', raw, flags=re.IGNORECASE
        )
        json_candidate = re.sub(
            r'(:\\s*)FALSE(?=\\s*[,}])', r'\\1false', json_candidate, flags=re.IGNORECASE
        )
        try:
            payload = json.loads(json_candidate)
        except (ValueError, TypeError):
            payload = None
        if isinstance(payload, dict):
            parsed_json = True

            def walk(value, prefix=""):
                if isinstance(value, dict):
                    for key, child in value.items():
                        walk(child, str(key) if not prefix else prefix + " " + str(key))
                elif isinstance(value, bool):
                    # json.loads returns Python booleans; str(True) is not a
                    # recognized CLI setting token ("true").
                    pairs.append((prefix, "true" if value else "false"))
                elif not isinstance(value, (list, tuple)):
                    pairs.append((prefix, str(value)))
            walk(payload)
    if not parsed_json:
        for line in raw.splitlines():
            match = re.match(r"^\s*([^:=]+?)\s*[:=]\s*(.*?)\s*$", line)
            if match:
                pairs.append((match.group(1), match.group(2)))
    return pairs


def read_cli_split_tunnel_config(runner=run_cli) -> dict:
    """Verify the real CLI configuration without confusing it with connection status."""
    code, output = runner(["config", "show"], timeout=12)
    if code:
        raise SplitTunnelRuntimeError(
            "Не удалось прочитать конфигурацию AdGuard VPN CLI: " + (output or "ошибка CLI")
        )

    aliases = {
        "mode": "vpn_mode",
        "vpnmode": "vpn_mode",
        "routingmode": "routing_mode",
        "tunnelroutingmode": "routing_mode",
        "vpntunnelroutingmode": "routing_mode",
        "vpntunnelrouting": "routing_mode",
        "tunnelrouting": "routing_mode",
        "routing": "routing_mode",
        "changesystemdns": "dns",
        "changesystemdnssettings": "dns",
        "systemdns": "dns",
        "dnschange": "dns",
    }
    values = {}
    for key, value in _config_pairs(output):
        target = aliases.get(_normalise_config_key(key))
        if target:
            values[target] = value.strip().strip('"').strip("'")

    vpn_raw = values.get("vpn_mode")
    routing_raw = values.get("routing_mode")
    dns_raw = values.get("dns")
    vpn_mode = vpn_raw.upper() if vpn_raw is not None else None
    routing_mode = routing_raw.upper() if routing_raw is not None else None
    dns_value = dns_raw.casefold() if dns_raw is not None else None
    dns_truth = {
        "on": True, "yes": True, "true": True, "enabled": True, "1": True,
        "off": False, "no": False, "false": False, "disabled": False, "0": False,
    }
    dns_enabled = dns_truth.get(dns_value)

    reasons = []
    if vpn_mode is None:
        reasons.append("не удалось определить режим VPN по выводу «config show»")
    elif vpn_mode != "TUN":
        reasons.append(f"требуется режим TUN, обнаружен {vpn_mode}")
    if routing_mode is None:
        reasons.append("не удалось определить режим маршрутизации (ожидается SCRIPT)")
    elif routing_mode != "SCRIPT":
        reasons.append(f"требуется режим маршрутизации SCRIPT, обнаружен {routing_mode}")
    if dns_enabled is None:
        reasons.append("не удалось определить значение Change system DNS")
    elif not dns_enabled:
        reasons.append("Change system DNS выключен")

    if reasons:
        raise SplitTunnelRuntimeError(
            "Раздельный туннель заблокирован. " + "; ".join(reasons) + ". "
            "Откройте настройки AdGuard VPN CLI, включите TUN, SCRIPT и Change system DNS, "
            "затем повторите запуск. Настройки автоматически не изменялись."
        )
    return {
        "vpn_mode": vpn_mode,
        "routing_mode": routing_mode,
        "change_system_dns": dns_enabled,
    }


class SplitTunnelRuntime:
    """Run a selected app only while VPN, routes and DNS pass preflight."""

    def __init__(self, *, inspector=None, dns_guard=None, watcher=None,
                 helper=None, gate=None, runner=run_cli):
        self.runner = runner
        self.inspector = inspector or RoutingInspector()
        self.dns_guard = dns_guard or DNSLeakGuard()
        self.watcher = watcher or VPNStatusWatcher(runner=runner)
        self.helper = helper or PolkitSplitTunnelClient()
        self.gate = gate or SplitTunnelLaunchGate()
        self._stop_routing_request = None
        self._routing_stopped_event = None
        self._routing_stop_error = None

    def stop_routing(self, timeout: float = 15.0) -> bool:
        """Remove this app's VPN policy without terminating its process."""
        request = self._stop_routing_request
        completed = self._routing_stopped_event
        if request is None or completed is None:
            raise SplitTunnelRuntimeError("Сейчас нет активного защищённого запуска приложения.")
        error = self._routing_stop_error
        completed.clear()
        if error is not None:
            error.clear()
        request.set()
        if not completed.wait(timeout):
            raise SplitTunnelRuntimeError(
                "Не получено подтверждение удаления правил маршрутизации. "
                "Приложение не следует считать отключённым от VPN."
            )
        if error:
            raise SplitTunnelRuntimeError(
                "Маршрутизация не отключена; приложение продолжает работать с прежними "
                "защитными правилами. Причина: " + error[0]
            )
        return True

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
                argv = [part.decode("utf-8", "replace") for part in raw.split(b"\0") if part]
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

    def launch(self, application) -> int:
        self._stop_routing_request = threading.Event()
        self._routing_stopped_event = threading.Event()
        self._routing_stop_error = []
        if self._already_running(application):
            raise SplitTunnelRuntimeError(
                "Обнаружен уже запущенный экземпляр приложения. Сначала полностью закрой его, "
                "иначе desktop/D-Bus activation может передать запрос процессу вне VPN-группы."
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
                "DNS-защита не подтверждена; приложение не будет запущено:\n- "
                + "\n- ".join(dns["reasons"])
            )
        table_absent = self._nft_table_is_absent()
        if not table_absent:
            # Recover only state owned by this helper. If ownership cannot be
            # proven, leave the table untouched and refuse to launch.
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

        watch = self.watcher.start(snapshot.tunnel_interface)
        if watch.cancel_event.is_set():
            watch.stop()
            raise SplitTunnelRuntimeError("VPN отключён или изменил TUN до запуска приложения.")

        policy = {}
        try:
            def apply_rules(cgroup_path: str):
                parts = [part for part in cgroup_path.split("/") if part]
                if not parts:
                    raise SplitTunnelRuntimeError("Пустой путь cgroup v2.")
                plan = build_split_tunnel_plan(
                    snapshot, cgroup_path,
                    routing_mode=config["routing_mode"],
                    dns_policy_ready=dns["ready"],
                    nft_table_absent=table_absent,
                )
                if not plan.ready or plan.route_table is None or plan.rule_priority is None:
                    raise SplitTunnelRuntimeError(
                        "План маршрутизации не прошёл проверку:\n- " + "\n- ".join(plan.reasons)
                    )
                scope = parts[-1]
                level = len(parts)
                policy.update({
                    "scope": scope, "level": level, "cgroup_path": cgroup_path,
                    "table": plan.route_table, "priority": plan.rule_priority,
                })
                policy["apply_attempted"] = True
                self.helper.apply(
                    scope=scope, level=level, table=plan.route_table, cgroup_path=cgroup_path,
                    tunnel=snapshot.tunnel_interface,
                    dns_servers=tuple(dns["servers"]),
                    priority=plan.rule_priority,
                )

            def verify_rules(_cgroup_path: str) -> bool:
                return self.helper.verify(
                    scope=policy["scope"], level=policy["level"],
                    table=policy["table"], cgroup_path=policy["cgroup_path"],
                    tunnel=snapshot.tunnel_interface,
                    dns_servers=tuple(dns["servers"]),
                    priority=policy["priority"],
                )

            def remove_rules():
                if policy.get("apply_attempted"):
                    self.helper.remove()

            return self.gate.run(
                application.exec_argv, application.desktop_id,
                apply_rules=apply_rules, verify_rules=verify_rules,
                remove_rules=remove_rules, cancel_event=watch.cancel_event,
                stop_routing_event=self._stop_routing_request,
                routing_stopped_event=self._routing_stopped_event,
                routing_stop_error=self._routing_stop_error,
            )
        except LaunchGateError as exc:
            raise SplitTunnelRuntimeError(str(exc)) from exc
        finally:
            watch.stop()
            self._stop_routing_request = None
            self._routing_stopped_event = None
            self._routing_stop_error = None
