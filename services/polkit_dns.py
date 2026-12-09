"""Fixed-argument pkexec client for the temporary DNS helper."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

HELPER = Path("/usr/libexec/adguard-vpn-desktop-dns-helper")
IP_RE = re.compile(r"^[0-9A-Fa-f:.]+$")


class PolkitDNSError(RuntimeError):
    pass


class PolkitDNSClient:
    def __init__(self, *, helper: Path = HELPER, runner=subprocess.run):
        self.helper, self.runner = Path(helper), runner

    def _call(self, operation: str, *args: str) -> dict:
        if not self.helper.is_file() or not os.access(self.helper, os.X_OK):
            raise PolkitDNSError("Привилегированный DNS helper не установлен.")
        pkexec = shutil.which("pkexec")
        if not pkexec:
            raise PolkitDNSError("Не найден pkexec (polkit).")
        result = self.runner([pkexec, str(self.helper), operation, *args],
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
        return self._call("status")
