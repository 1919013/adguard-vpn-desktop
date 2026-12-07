"""Private per-user application preferences."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

APP_ID = "adguard-vpn-desktop"
DEFAULTS = {"confirm_before_disconnect": True}


def _config_file() -> Path:
    base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / APP_ID / "preferences.json"


def load_preferences() -> dict:
    path = _config_file()
    try:
        if path.is_symlink() or not path.is_file():
            return dict(DEFAULTS)
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return dict(DEFAULTS)
    if not isinstance(data, dict):
        return dict(DEFAULTS)
    return {
        key: value if isinstance(value, bool) else default
        for key, default in DEFAULTS.items()
        for value in [data.get(key, default)]
    }


def save_preferences(values: dict) -> dict:
    if not isinstance(values, dict):
        raise ValueError("Настройки должны быть представлены объектом.")
    clean = {
        key: values.get(key, default)
        for key, default in DEFAULTS.items()
    }
    if any(not isinstance(value, bool) for value in clean.values()):
        raise ValueError("Некорректное значение настройки.")
    path = _config_file()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = path.parent.lstat()
    if path.parent.is_symlink() or not path.parent.is_dir() or info.st_uid != os.getuid():
        raise OSError("Каталог настроек имеет небезопасного владельца или тип.")
    os.chmod(path.parent, 0o700)
    fd, temporary = tempfile.mkstemp(prefix=".preferences-", dir=path.parent)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(clean, stream, ensure_ascii=False, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        os.chmod(path, 0o600)
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
    return clean
