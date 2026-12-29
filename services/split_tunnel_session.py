"""Shared lifecycle manager for concurrent per-application VPN scopes."""
from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Any

from services.polkit_split_tunnel import PolkitSplitTunnelClient
from services.split_tunnel_privileged import DEFAULT_MARK


class SplitTunnelSessionError(RuntimeError):
    """The shared split-tunnel session cannot safely change state."""


@dataclass
class ActiveApp:
    desktop_id: str
    name: str
    scope: str
    level: int
    cgroup_path: str
    stop_event: threading.Event = field(default_factory=threading.Event)
    stopped_event: threading.Event = field(default_factory=threading.Event)
    stop_error: list[str] = field(default_factory=list)
    gate_running: bool = True


class SplitTunnelSession:
    """Own one shared fwmark/rule/table and many independent application scopes."""

    def __init__(self, helper=None):
        self.helper = helper or PolkitSplitTunnelClient()
        self._lock = threading.RLock()
        self._apps: dict[str, ActiveApp] = {}
        self._tunnel: str | None = None
        self._dns_servers: tuple[str, ...] = ()
        self._table: int | None = None
        self._priority: int | None = None
        self._mark: int | None = None

    def count(self) -> int:
        with self._lock:
            return len(self._apps)

    @property
    def is_active(self) -> bool:
        return self.count() > 0

    @property
    def policy(self) -> dict[str, Any] | None:
        with self._lock:
            if not self._apps:
                return None
            return {
                "tunnel": self._tunnel,
                "dns_servers": self._dns_servers,
                "table": self._table,
                "priority": self._priority,
                "mark": self._mark,
            }

    def active_ids(self) -> set[str]:
        with self._lock:
            return set(self._apps)

    def _remember_pending_cleanup(
        self, *, desktop_id: str, name: str, scope: str, level: int,
        cgroup_path: str, tunnel: str, dns_servers: tuple[str, ...],
        table: int, mark: int, priority: int, stop_event=None,
        stopped_event=None, stop_error=None, error: str,
    ) -> None:
        canonical_dns = tuple(sorted(set(dns_servers)))
        if self._tunnel is None:
            self._tunnel = tunnel
            self._dns_servers = canonical_dns
            self._table = table
            self._priority = priority
            self._mark = mark
        record = ActiveApp(
            desktop_id=desktop_id, name=name, scope=scope, level=level,
            cgroup_path=cgroup_path,
            stop_event=stop_event or threading.Event(),
            stopped_event=stopped_event or threading.Event(),
            stop_error=stop_error if stop_error is not None else [],
            gate_running=False,
        )
        record.stop_error.append(error)
        record.stopped_event.set()
        self._apps[desktop_id] = record

    def begin_app(
        self, *, desktop_id: str, name: str, scope: str, level: int,
        cgroup_path: str, tunnel: str, dns_servers: tuple[str, ...],
        table: int, mark: int, priority: int, stop_event=None, stopped_event=None,
        stop_error=None,
    ) -> ActiveApp:
        with self._lock:
            if mark != DEFAULT_MARK:
                raise SplitTunnelSessionError("План маршрутизации использует неизвестный общий fwmark.")
            if desktop_id in self._apps:
                raise SplitTunnelSessionError("Это приложение уже зарегистрировано в общей VPN-сессии.")
            canonical_dns = tuple(sorted(set(dns_servers)))
            if self._apps:
                if (
                    tunnel != self._tunnel or canonical_dns != self._dns_servers
                    or table != self._table or mark != self._mark or priority != self._priority
                ):
                    raise SplitTunnelSessionError(
                        "Нельзя присоединить приложение: TUN, DNS или параметры общей маршрутизации изменились."
                    )
                try:
                    added = self.helper.add_scope(
                        scope=scope, level=level, cgroup_path=cgroup_path,
                        tunnel=tunnel, dns_servers=canonical_dns,
                    )
                    if not isinstance(added, dict) or added.get("added") is not True:
                        raise SplitTunnelSessionError("Helper не подтвердил добавление scope.")
                except Exception as add_error:
                    try:
                        rollback = self.helper.remove_scope(
                            scope=scope, level=level, cgroup_path=cgroup_path,
                        )
                        if not isinstance(rollback, dict) or rollback.get("removed") not in (True, False):
                            raise SplitTunnelSessionError("Helper не подтвердил откат scope.")
                    except Exception as cleanup_error:
                        self._remember_pending_cleanup(
                            desktop_id=desktop_id, name=name, scope=scope, level=level,
                            cgroup_path=cgroup_path, tunnel=tunnel, dns_servers=canonical_dns,
                            table=table, mark=mark, priority=priority, stop_event=stop_event,
                            stopped_event=stopped_event, stop_error=stop_error,
                            error=str(cleanup_error),
                        )
                        raise SplitTunnelSessionError(
                            "Добавление scope не подтверждено; состояние сохранено для повторной очистки: "
                            + str(cleanup_error)
                        ) from add_error
                    raise
            else:
                try:
                    applied = self.helper.apply(
                        scope=scope, level=level, table=table, cgroup_path=cgroup_path,
                        tunnel=tunnel, dns_servers=canonical_dns, priority=priority,
                    )
                    if not isinstance(applied, dict) or applied.get("active") is not True:
                        raise SplitTunnelSessionError("Helper не подтвердил создание общей VPN-сессии.")
                    returned_mark = applied.get("mark", mark)
                    if isinstance(returned_mark, str):
                        returned_mark = int(returned_mark, 0)
                    if returned_mark != mark:
                        raise SplitTunnelSessionError("Привилегированный helper вернул неожиданный fwmark.")
                except Exception as apply_error:
                    # No app record exists yet, so this is the first scope.
                    # Roll back only our helper-owned session objects.
                    try:
                        self.helper.remove()
                    except Exception as cleanup_error:
                        self._remember_pending_cleanup(
                            desktop_id=desktop_id, name=name, scope=scope, level=level,
                            cgroup_path=cgroup_path, tunnel=tunnel, dns_servers=canonical_dns,
                            table=table, mark=mark, priority=priority, stop_event=stop_event,
                            stopped_event=stopped_event, stop_error=stop_error,
                            error=str(cleanup_error),
                        )
                        raise SplitTunnelSessionError(
                            "Первичная настройка не подтверждена; состояние сохранено для повторной очистки: "
                            + str(cleanup_error)
                        ) from apply_error
                    raise
                self._tunnel = tunnel
                self._dns_servers = canonical_dns
                self._table = table
                self._priority = int(applied.get("priority", priority))
                self._mark = mark
            record = ActiveApp(
                desktop_id=desktop_id, name=name, scope=scope, level=level,
                cgroup_path=cgroup_path,
                stop_event=stop_event or threading.Event(),
                stopped_event=stopped_event or threading.Event(),
                stop_error=stop_error if stop_error is not None else [],
            )
            self._apps[desktop_id] = record
            return record

    def verify_app(self, desktop_id: str) -> bool:
        with self._lock:
            app = self._apps.get(desktop_id)
            if app is None or self._table is None or self._priority is None or self._mark is None:
                return False
            return self.helper.verify(
                scope=app.scope, level=app.level, table=self._table,
                cgroup_path=app.cgroup_path, tunnel=self._tunnel,
                dns_servers=self._dns_servers, priority=self._priority,
            )

    def end_app(self, desktop_id: str) -> bool:
        with self._lock:
            app = self._apps.get(desktop_id)
            if app is None:
                return False
            try:
                result = self.helper.remove_scope(
                    scope=app.scope, level=app.level, cgroup_path=app.cgroup_path,
                )
                if not isinstance(result, dict) or result.get("removed") not in (True, False):
                    raise SplitTunnelSessionError("Helper не подтвердил состояние удалённого scope.")
            except Exception as exc:
                app.stop_error.append(str(exc))
                app.stopped_event.set()
                raise SplitTunnelSessionError(
                    f"Не удалось снять маршрутизацию {app.name}; состояние сохранено для повторной очистки: {exc}"
                ) from exc
            self._apps.pop(desktop_id, None)
            app.stopped_event.set()
            if not self._apps:
                self._tunnel = None
                self._dns_servers = ()
                self._table = None
                self._priority = None
                self._mark = None
            return True

    def mark_gate_finished(self, desktop_id: str) -> None:
        """Record that the launch gate exited, including after cleanup failure."""
        with self._lock:
            app = self._apps.get(desktop_id)
            if app is not None:
                app.gate_running = False

    def retry_cleanup(self, desktop_id: str) -> bool:
        """Retry idempotent removal after the app gate has already exited."""
        with self._lock:
            app = self._apps.get(desktop_id)
            if app is None:
                return False
            app.stop_error.clear()
            try:
                result = self.helper.remove_scope(
                    scope=app.scope, level=app.level, cgroup_path=app.cgroup_path,
                )
                if not isinstance(result, dict) or result.get("removed") not in (True, False):
                    raise SplitTunnelSessionError("Helper не подтвердил состояние удалённого scope.")
            except Exception as exc:
                app.stop_error.append(str(exc))
                app.stopped_event.set()
                raise SplitTunnelSessionError(
                    f"Повторная очистка {app.name} не удалась: {exc}"
                ) from exc
            self._apps.pop(desktop_id, None)
            app.stopped_event.set()
            if not self._apps:
                self._tunnel = None
                self._dns_servers = ()
                self._table = None
                self._priority = None
                self._mark = None
            return True

    def request_stop(self, desktop_id: str, timeout: float = 15.0) -> bool:
        with self._lock:
            app = self._apps.get(desktop_id)
            if app is None:
                raise SplitTunnelSessionError("Для этого приложения нет активной VPN-маршрутизации.")
            if not app.gate_running:
                return self.retry_cleanup(desktop_id)
            app.stop_error.clear()
            app.stopped_event.clear()
            app.stop_event.set()
        if not app.stopped_event.wait(timeout):
            raise SplitTunnelSessionError(
                "Не получено подтверждение удаления маршрутизации; приложение нельзя считать отключённым от VPN."
            )
        if app.stop_error:
            raise SplitTunnelSessionError(
                "Маршрутизация не отключена. Причина: " + app.stop_error[0]
            )
        return True

    def on_vpn_lost(self) -> None:
        """Signal every gate; each gate performs its own scope teardown."""
        with self._lock:
            apps = list(self._apps.values())
        for app in apps:
            app.stop_event.set()


_SESSION: SplitTunnelSession | None = None
_SESSION_LOCK = threading.Lock()


def get_session(helper=None) -> SplitTunnelSession:
    global _SESSION
    with _SESSION_LOCK:
        if _SESSION is None:
            _SESSION = SplitTunnelSession(helper)
        elif helper is not None and _SESSION.helper is not helper:
            # Explicitly injected helpers are isolated for tests and alternate runtimes.
            return SplitTunnelSession(helper)
        return _SESSION
