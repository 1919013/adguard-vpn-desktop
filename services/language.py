"""Per-user language preference and centralized tab translations.

Russian is the complete default UI language. English currently translates the
navigation and tab-purpose layer; the Language tab clearly marks it as partial.
"""
from __future__ import annotations

from services.app_settings import load_settings, save_settings

SUPPORTED_LANGUAGES = {
    "ru": "Русский",
    "en": "English (частичный перевод)",
}

TAB_TRANSLATIONS = {
    "connection": {
        "ru": ("Подключение", "Подключайтесь к AdGuard VPN, выбирайте сервер и управляйте избранным.", "Подключение"),
        "en": ("Connection", "Connect to AdGuard VPN, choose a server, and manage saved favorites.", "Connection"),
    },
    "applications": {
        "ru": ("Приложения", "Выбирайте приложения для работы через VPN и настраивайте правила обхода.", "Приложения"),
        "en": ("Applications", "Choose applications for VPN routing and manage domain bypass rules.", "Applications"),
    },
    "program": {
        "ru": ("Программа AdGuard", "Проверяйте, обновляйте, сохраняйте и восстанавливайте файлы AdGuard VPN CLI.", "Программа\nAdGuard"),
        "en": ("Program AdGuard", "Inspect, update, back up, and restore the installed AdGuard VPN CLI.", "Program\nAdGuard"),
    },
    "interfaces": {
        "ru": ("Сетевые интерфейсы", "Просматривайте сетевые устройства и определяйте интерфейс VPN.", "Сетевые\nинтерфейсы"),
        "en": ("Network interfaces", "View network devices and identify the interface used by the VPN.", "Network\ninterfaces"),
    },
    "dns": {
        "ru": ("DNS и защита", "Выбирайте временный DNS и проверяйте защиту и восстановление DNS.", "DNS и\nзащита"),
        "en": ("DNS & Protection", "Choose temporary DNS settings and inspect DNS protection and recovery.", "DNS &\nProtection"),
    },
    "info": {
        "ru": ("Инфо об AdG GUI", "Сведения о версии графической оболочки AdG GUI, проекте, лицензии и авторстве.", "Инфо об\\nAdG GUI"),
        "en": ("About AdG GUI", "View the AdG GUI wrapper version, project details, license, and attribution.", "About\\nAdG GUI"),
    },
    "help": {
        "ru": ("Помощь", "Читайте руководство, предупреждения по безопасности и советы по устранению проблем.", "Помощь"),
        "en": ("Help", "Read usage guidance, safety notes, and troubleshooting instructions.", "Help"),
    },
    "settings": {
        "ru": ("Настройки", "Настраивайте проверки при запуске и работу кэша VPN-локаций.", "Настройки"),
        "en": ("Settings", "Configure startup checks and location-cache behavior.", "Settings"),
    },
    "language": {
        "ru": ("Язык", "Выбирайте язык интерфейса. Для применения потребуется перезапуск.", "Язык"),
        "en": ("Language", "Choose the interface language. A restart is required to apply it.", "Language"),
    },
}


def current_language() -> str:
    value = load_settings().get("language", "ru")
    return value if value in SUPPORTED_LANGUAGES else "ru"


def tab_translation(key: str) -> dict[str, str]:
    """Return title, purpose and compact tab label in the selected language."""
    if key not in TAB_TRANSLATIONS:
        raise KeyError("Unknown tab translation: " + str(key))
    title, purpose, tab_label = TAB_TRANSLATIONS[key][current_language()]
    return {"title": title, "purpose": purpose, "tab_label": tab_label}


def set_language(value: str) -> None:
    if value not in SUPPORTED_LANGUAGES:
        raise ValueError("Неподдерживаемый язык интерфейса.")
    settings = load_settings()
    settings["language"] = value
    save_settings(settings)
