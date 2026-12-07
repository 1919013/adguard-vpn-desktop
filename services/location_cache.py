"""Last-known-good VPN location cache.

The cache is GUI metadata only; authentication and VPN configuration remain
owned by the official AdGuard VPN CLI.
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any


def _cache_path() -> Path:
    state_home = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state"))
    return state_home / "adguard-vpn-desktop" / "locations.json"


class LocationCache:
    """Read/write validated location snapshots using atomic replacement."""

    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path is not None else _cache_path()

    @staticmethod
    def _validate(items: Any) -> list[dict]:
        if not isinstance(items, list) or not items:
            return []
        clean = []
        for item in items:
            if not isinstance(item, dict):
                return []
            iso = item.get("iso")
            country = item.get("country")
            city = item.get("city")
            ping = item.get("ping")
            if not all(isinstance(value, str) and value.strip()
                       for value in (iso, country, city)):
                return []
            if isinstance(ping, bool) or not isinstance(ping, int) or ping < 0:
                return []
            clean.append({
                "iso": iso.strip().upper(),
                "country": country.strip(),
                "city": city.strip(),
                "ping": ping,
                "label": str(item.get("label") or f"{city}, {country} — {ping} мс"),
            })
        return clean

    def load(self) -> list[dict]:
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(payload, dict) or payload.get("version") != 1:
                return []
            return self._validate(payload.get("locations"))
        except (OSError, UnicodeError, json.JSONDecodeError, TypeError):
            return []

    def save(self, locations: list[dict]) -> bool:
        clean = self._validate(locations)
        if not clean:
            return False
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self.path.parent.chmod(0o700)
        except OSError:
            pass
        fd, temporary = tempfile.mkstemp(
            prefix=".locations-", suffix=".tmp", dir=self.path.parent
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump({"version": 1, "locations": clean}, stream,
                          ensure_ascii=False, indent=2)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.chmod(temporary, 0o600)
            os.replace(temporary, self.path)
            return True
        except OSError:
            try:
                os.unlink(temporary)
            except OSError:
                pass
            return False
