"""Validated per-user application preferences with atomic persistence."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

DEFAULT_SETTINGS = {
    "refresh_status_on_startup": True,
    "refresh_locations_on_startup": True,
    "keep_location_cache": True,
    "language": "ru",
}
SETTING_KEYS = frozenset(DEFAULT_SETTINGS)


def settings_path() -> Path:
    config_home = os.environ.get("XDG_CONFIG_HOME")
    base = Path(config_home).expanduser() if config_home else Path.home() / ".config"
    return base / "adguard-vpn-desktop" / "settings.json"


def _validated(values: dict) -> dict:
    if not isinstance(values, dict):
        raise ValueError("Настройки должны быть объектом.")
    unknown = set(values) - SETTING_KEYS
    if unknown:
        raise ValueError("Обнаружены неизвестные параметры: " + ", ".join(sorted(unknown)))
    result = dict(DEFAULT_SETTINGS)
    for key, value in values.items():
        if key == "language":
            if not isinstance(value, str) or value not in {"ru", "en"}:
                raise ValueError("Язык должен быть ru или en.")
            result[key] = value
            continue
        if type(value) is not bool:
            raise ValueError(f"Параметр {key} должен иметь логическое значение.")
        result[key] = value
    return result


def load_settings(path: Path | None = None) -> dict:
    target = Path(path) if path is not None else settings_path()
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return dict(DEFAULT_SETTINGS)
    except (OSError, UnicodeError, json.JSONDecodeError):
        return dict(DEFAULT_SETTINGS)
    try:
        return _validated(data)
    except ValueError:
        return dict(DEFAULT_SETTINGS)


def save_settings(values: dict, path: Path | None = None) -> Path:
    data = _validated(values)
    target = Path(path) if path is not None else settings_path()
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(target.parent, 0o700)
    fd, temporary = tempfile.mkstemp(prefix=".settings-", dir=target.parent)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(data, stream, ensure_ascii=False, sort_keys=True, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
        os.chmod(target, 0o600)
        directory_fd = os.open(target.parent, os.O_RDONLY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
    return target
