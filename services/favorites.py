"""Persistent per-user list of favorite AdGuard VPN locations."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any


def _default_path() -> Path:
    config_home = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return config_home / "adguard-vpn-desktop" / "favorites.json"


def favorite_key(item: dict[str, Any]) -> str:
    """Build a stable key from the CLI country code and city, not its display label."""
    if not isinstance(item, dict):
        raise ValueError("Сервер должен быть объектом.")
    iso = item.get("iso")
    city = item.get("city")
    if not isinstance(iso, str) or not iso.strip():
        raise ValueError("У сервера отсутствует код страны.")
    if not isinstance(city, str) or not city.strip():
        raise ValueError("У сервера отсутствует название города.")
    return iso.strip().upper() + ":" + city.strip().casefold()


def _clean_item(item: Any) -> dict | None:
    if not isinstance(item, dict):
        return None
    try:
        key = favorite_key(item)
    except ValueError:
        return None
    iso, _ = key.split(":", 1)
    country = item.get("country")
    city = item.get("city")
    ping = item.get("ping", 0)
    if not isinstance(country, str) or not country.strip():
        return None
    if not isinstance(city, str) or not city.strip():
        return None
    if isinstance(ping, bool) or not isinstance(ping, int) or ping < 0:
        ping = 0
    return {
        "key": key, "iso": iso, "country": country.strip(),
        "city": city.strip(), "ping": ping,
        "label": str(item.get("label") or f"{city.strip()}, {country.strip()}"),
    }


def favorite_display_label(item: dict, locations: list[dict], *, has_live_list: bool) -> str:
    """Keep saved favorites visible and label entries absent from the last live CLI list."""
    label = str(item.get("label") or item.get("city") or item.get("key") or "VPN location")
    if not has_live_list:
        return label
    available = set()
    for location in locations:
        try:
            available.add(favorite_key(location))
        except ValueError:
            continue
    return label if item.get("key") in available else label + " — отсутствует в последнем списке CLI"


class FavoriteServers:
    """Atomic JSON persistence for favorites belonging to the current desktop user."""

    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path is not None else _default_path()

    def load(self) -> list[dict]:
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(payload, dict) or payload.get("version") != 1:
                return []
            raw = payload.get("favorites")
            if not isinstance(raw, list):
                return []
            result, seen = [], set()
            for item in raw:
                clean = _clean_item(item)
                if clean and clean["key"] not in seen:
                    result.append(clean)
                    seen.add(clean["key"])
            return result
        except (OSError, UnicodeError, json.JSONDecodeError, TypeError):
            return []

    def save(self, items: list[dict]) -> bool:
        clean, seen = [], set()
        for item in items:
            value = _clean_item(item)
            if value and value["key"] not in seen:
                clean.append(value)
                seen.add(value["key"])
        try:
            self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            try:
                self.path.parent.chmod(0o700)
            except OSError:
                pass
            fd, temporary = tempfile.mkstemp(
                prefix=".favorites-", suffix=".tmp", dir=self.path.parent
            )
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as stream:
                    json.dump({"version": 1, "favorites": clean}, stream,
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
        except OSError:
            return False

    def add(self, item: dict) -> bool:
        clean = _clean_item(item)
        if clean is None:
            return False
        current = self.load()
        if any(value["key"] == clean["key"] for value in current):
            return True
        current.append(clean)
        return self.save(current)

    def remove(self, item: dict) -> bool:
        try:
            key = favorite_key(item)
        except ValueError:
            return False
        current = self.load()
        return self.save([value for value in current if value["key"] != key])
