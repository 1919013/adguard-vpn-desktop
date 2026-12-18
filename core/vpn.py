"""VPN lifecycle orchestration."""
from __future__ import annotations

from collections.abc import Callable

from core.commands import CLI, connect_cli_location, disconnect_cli, run_cli
from core.servers import parse_locations

Runner = Callable[..., tuple[int, str]]


class VPNService:
    """Shared, UI-independent interface to AdGuard VPN CLI."""

    def __init__(
        self,
        runner: Runner = run_cli,
        cli_path: str = CLI,
        connector=launch_cli_connect,
        disconnector=disconnect_cli,
    ):
        self.runner = runner
        self.cli_path = cli_path
        self.connector = connector
        self.disconnector = disconnector

    def _run(self, args, timeout=25):
        return self.runner(args, timeout=timeout)

    def status(self) -> tuple[int, str]:
        return self._run(["status"], timeout=10)

    def list_locations(self) -> tuple[int, str, list[dict]]:
        code, output = self._run(["list-locations"], timeout=40)
        return code, output, parse_locations(output) if code == 0 else []

    def connect(self, city: str | None = None) -> tuple[int, str]:
        args = ["connect", "-y"]
        if city is not None:
            city = city.strip()
            if not city:
                return 2, "Название города не может быть пустым."
            args.extend(["-l", city])
        return connect_cli_location(
            args, city=city, cli_path=self.cli_path,
            status_runner=self.runner, timeout=75
        )

    def disconnect(self) -> tuple[int, str]:
        return self.disconnector(
            cli_path=self.cli_path, runner=self.runner, timeout=45
        )
