"""Application language preference and tab-level translations.

Russian is the complete default UI language. English currently translates the
navigation and tab-purpose layer; remaining content is explicitly marked as
partially translated in the language selector.
"""
from __future__ import annotations

from services.app_settings import load_settings, save_settings

SUPPORTED_LANGUAGES = {
    "ru": "Русский",
    "en": "English (частичный перевод)",
}


def current_language() -> str:
    value = load_settings().get("language", "ru")
    return value if value in SUPPORTED_LANGUAGES else "ru"


def set_language(value: str) -> None:
    if value not in SUPPORTED_LANGUAGES:
        raise ValueError("Неподдерживаемый язык интерфейса.")
    settings = load_settings()
    settings["language"] = value
    save_settings(settings)
