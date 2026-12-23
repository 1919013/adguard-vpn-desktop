"""Fixed-argument pkexec client for the temporary DNS helper."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

HELPER = Path("/usr/libexec/adguard-vpn-desktop-dns-helper")
STATUS_HELPER = Path("/usr/libexec/adguard-vpn-desktop-dns-status")
IP_RE = re.compile(r"^[0-9A-Fa-f:.]+$")


class PolkitDNSError(RuntimeError):
    pass


class PolkitDNSClient:
    def __init__(self, *, helper: Path = HELPER, status_helper: Path = STATUS_HELPER, runner=subprocess.run):
        self.helper, self.status_helper, self.runner = Path(helper), Path(status_helper), runner

    def _call(self, operation: str, *args: str, helper: Path | None = None,
              fixed_operation: bool = False) -> dict:
        target = Path(helper) if helper is not None else self.helper
        if not target.is_file() or not os.access(target, os.X_OK):
            raise PolkitDNSError("Привилегированный DNS helper не установлен.")
        pkexec = shutil.which("pkexec")
        if not pkexec:
            raise PolkitDNSError("Не найден pkexec (polkit).")
        command = [pkexec, str(target)]
        if not fixed_operation:
            command.extend([operation, *args])
        result = self.runner(command,
                             text=True, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, timeout=45, check=False)
        output = (result.stdout or "").strip()
        if result.returncode:
            try:
                detail = json.loads(output).get("error", output)
            except (ValueError, AttributeError):
                detail = output
            raise PolkitDNSError(detail or f"pkexec завершился с кодом {result.returncode}")
        try:
            data = json.loads(output)
        except json.JSONDecodeError as exc:
            raise PolkitDNSError("DNS helper вернул некорректный ответ.") from exc
        if not isinstance(data, dict):
            raise PolkitDNSError("DNS helper вернул неожиданный формат ответа.")
        return data

    def apply(self, provider: str, tunnel: str, servers: tuple[str, ...]) -> dict:
        if not re.fullmatch(r"[a-z][a-z0-9_-]{1,31}", provider or ""):
            raise PolkitDNSError("Недопустимый DNS-провайдер.")
        if not re.fullmatch(r"[A-Za-z0-9_.:-]{1,15}", tunnel or ""):
            raise PolkitDNSError("Недопустимое имя TUN.")
        args = ["--provider", provider, "--tunnel", tunnel]
        for server in servers:
            if not IP_RE.fullmatch(server):
                raise PolkitDNSError("Недопустимый IP-адрес DNS.")
            args.extend(["--dns-server", server])
        return self._call("apply", *args)

    def restore(self) -> dict:
        return self._call("restore")

    def status(self) -> dict:
        # This fixed, read-only entry point has its own Polkit action with
        # allow_active=yes; checking status must not trigger an admin prompt.
        return self._call("status", helper=self.status_helper, fixed_operation=True)
