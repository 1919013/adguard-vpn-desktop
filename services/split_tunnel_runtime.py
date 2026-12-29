"""Orchestrate concurrent fail-closed app launches, VPN monitoring and DNS checks."""
from __future__ import annotations

import hashlib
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
            r'(:\s*)TRUE(?=\s*[,}])', r'\1true', raw, flags=re.IGNORECASE
        )
        json_candidate = re.sub(
            r'(:\s*)FALSE(?=\s*[,}])', r'\1false', json_candidate, flags=re.IGNORECASE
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
        reasons.append(
            f"для выборочной маршрутизации приложений требуется SCRIPT, обнаружен {routing_mode}. "
            "AUTO — системный режим: через VPN идут все приложения; переход на SCRIPT меняет "
            "эту модель маршрутизации и требует отдельного осознанного действия пользователя"
        )
    if dns_enabled is None:
        reasons.append("не удалось определить значение Change system DNS")
    elif not dns_enabled:
        reasons.append("Change system DNS выключен")

    if reasons:
        raise SplitTunnelRuntimeError(
            "Раздельный туннель заблокирован. " + "; ".join(reasons) + ". "
            "Для выборочной маршрутизации нужны TUN, SCRIPT и Change system DNS: on. "
            "Если сейчас используется AUTO, весь системный трафик уже направляется через VPN; "
            "переход на SCRIPT меняет системную маршрутизацию. Оболочка ничего не переключает "
            "автоматически — сначала осознанно настройте CLI и его route script, затем повторите запуск."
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
        self._sessions = {}
        self._sessions_lock = threading.Lock()

    def stop_routing(self, app_id: str, timeout: float = 15.0) -> bool:
        """Remove only the selected app's VPN policy; leave its process running."""
        with self._sessions_lock:
            session = self._sessions.get(app_id)
        if session is None:
            raise SplitTunnelRuntimeError("Для этого приложения нет активного защищённого запуска.")
        request = session["stop_request"]
        completed = session["stopped_event"]
        error = session["stop_error"]
        completed.clear()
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
    def _already_running(application, proc_root: Path = Path("/proc")) -> bool:
        """Detect existing instances by command name and canonical executable.

        Some desktop launchers use a symlink as Exec while the running process
        exposes the real binary name through /proc/PID/exe. Checking only
        argv[0] or comm can miss a single-instance process and let a D-Bus-
        capable launcher forward the request outside the protected scope.
        """
        if not getattr(application, "exec_argv", ()):
            return True
        executable = Path(application.exec_argv[0]).name
        expected_paths = set()
        candidate = application.exec_argv[0]
        if os.path.isabs(candidate):
            expected_paths.add(os.path.realpath(candidate))
        else:
            resolved = shutil.which(candidate)
            if resolved:
                expected_paths.add(os.path.realpath(resolved))
        flatpak_id = application.desktop_id.removesuffix(".desktop")
        try:
            entries = list(Path(proc_root).iterdir())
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
                continue
            try:
                running_exe = os.path.realpath(os.readlink(entry / "exe"))
                if running_exe.endswith(" (deleted)"):
                    running_exe = running_exe[:-10]
            except OSError:
                running_exe = ""
            if running_exe and running_exe in expected_paths:
                return True
            if comm == executable or (argv and Path(argv[0]).name == executable):
                return True
        return False

    def launch(self, application, on_started=None) -> int:
        stop_request = threading.Event()
        stopped_event = threading.Event()
        stop_error = []
        session = {
            "stop_request": stop_request,
            "stopped_event": stopped_event,
            "stop_error": stop_error,
        }
        with self._sessions_lock:
            if application.desktop_id in self._sessions:
                raise SplitTunnelRuntimeError(
                    "Это приложение уже запущено через VPN. Одновременно можно защищать разные приложения."
                )
            self._sessions[application.desktop_id] = session

        watch = None
        policy = {}
        try:
            if self._already_running(application):
                raise SplitTunnelRuntimeError(
                    "Обнаружен уже запущенный экземпляр приложения. Сначала полностью закрой его, "
                    "иначе desktop/D-Bus activation может передать запрос процессу вне VPN-группы."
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

            watch = self.watcher.start(
                snapshot.tunnel_interface,
                health_check=lambda: self.dns_guard.inspect(snapshot.tunnel_interface).get("ready") is True,
            )
            if watch.cancel_event.is_set():
                raise SplitTunnelRuntimeError("VPN отключён или изменил TUN до запуска приложения.")

            def app_mark(cgroup_path: str) -> int:
                digest = hashlib.sha256(cgroup_path.encode("utf-8")).digest()
                return 0xAD000000 | (int.from_bytes(digest[:3], "big") & 0x00FFFFFF)

            def apply_rules(cgroup_path: str):
                parts = [part for part in cgroup_path.split("/") if part]
                if not parts:
                    raise SplitTunnelRuntimeError("Пустой путь cgroup v2.")
                mark = app_mark(cgroup_path)
                plan = build_split_tunnel_plan(
                    snapshot, cgroup_path,
                    routing_mode=config["routing_mode"],
                    dns_policy_ready=dns["ready"],
                    # The privileged helper independently verifies ownership
                    # of this application's deterministic nftables table.
                    nft_table_absent=True,
                    mark=mark,
                )
                if not plan.ready or plan.route_table is None or plan.rule_priority is None:
                    raise SplitTunnelRuntimeError(
                        "План маршрутизации не прошёл проверку:\n- " + "\n- ".join(plan.reasons)
                    )
                scope = parts[-1]
                level = len(parts)
                policy.update({
                    "scope": scope, "level": level, "cgroup_path": cgroup_path,
                    "table": plan.route_table, "mark": mark,
                    "priority": plan.rule_priority,
                })
                policy["apply_attempted"] = True
                applied = self.helper.apply(
                    scope=scope, level=level, table=plan.route_table, cgroup_path=cgroup_path,
                    tunnel=snapshot.tunnel_interface,
                    dns_servers=tuple(dns["servers"]),
                    mark=mark, priority=plan.rule_priority,
                )
                # The root helper serializes concurrent app launches and may
                # advance the priority if another app won the race after this
                # process inspected the routing table.
                policy["priority"] = int(applied.get("priority", plan.rule_priority))

            def verify_rules(_cgroup_path: str) -> bool:
                return self.helper.verify(
                    scope=policy["scope"], level=policy["level"],
                    table=policy["table"], cgroup_path=policy["cgroup_path"],
                    tunnel=snapshot.tunnel_interface,
                    dns_servers=tuple(dns["servers"]),
                    mark=policy["mark"], priority=policy["priority"],
                )

            def remove_rules():
                if policy.get("apply_attempted"):
                    self.helper.remove(scope=policy["scope"])

            def stop_routing_rules():
                if policy.get("apply_attempted"):
                    self.helper.remove(scope=policy["scope"], allow_running=True)

            return self.gate.run(
                application.exec_argv, application.desktop_id,
                apply_rules=apply_rules, verify_rules=verify_rules,
                remove_rules=remove_rules, cancel_event=watch.cancel_event,
                stop_routing_event=stop_request,
                routing_stopped_event=stopped_event,
                routing_stop_error=stop_error,
                stop_routing_rules=stop_routing_rules,
                on_started=on_started,
            )
        except LaunchGateError as exc:
            raise SplitTunnelRuntimeError(str(exc)) from exc
        finally:
            if watch is not None:
                watch.stop()
            with self._sessions_lock:
                if self._sessions.get(application.desktop_id) is session:
                    self._sessions.pop(application.desktop_id, None)
