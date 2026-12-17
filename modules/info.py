"""About and project information tab."""
from __future__ import annotations

import subprocess
import webbrowser

from config import APP_NAME, APP_VERSION


def _installed_wrapper_version() -> str:
    """Return the Debian package version, falling back to the source version."""
    try:
        result = subprocess.run(
            ["dpkg-query", "-W", "-f=${Version}", "adguard-vpn-desktop"],
            check=True,
            capture_output=True,
            text=True,
            timeout=2,
        )
        version = result.stdout.strip()
        if version:
            return version
    except (OSError, subprocess.SubprocessError):
        pass
    return APP_VERSION


def build_info_tab():
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
    root.set_border_width(16)

    heading = Gtk.Label()
    heading.set_markup(f"<b>{APP_NAME}</b>")
    heading.set_xalign(0)
    root.pack_start(heading, False, False, 0)

    details = Gtk.Label(
        label=(
            f"Версия оболочки: {_installed_wrapper_version()}\\n"
            "Назначение: графический интерфейс для официального AdGuard VPN CLI в Linux.\\n\\n"
            "Важно: это сторонний community-проект, а не официальное настольное приложение AdGuard. "
            "Проект не связан с AdGuard и не поддерживается компанией AdGuard.\\n\\n"
            "AdGuard VPN CLI устанавливается и обновляется отдельно. Оболочка не заменяет CLI "
            "и не предоставляет собственную VPN-службу.\\n\\n"
            "Лицензия проекта: GPL-3.0-or-later.\\n"
            "idea: Karpushin Viktor — https://t.me/Karpuschin"
        ),
        xalign=0,
        yalign=0,
    )
    details.set_line_wrap(True)
    details.set_selectable(True)
    root.pack_start(details, False, False, 0)

    button = Gtk.Button(label="Открыть репозиторий проекта")
    button.connect("clicked", lambda *_: webbrowser.open(
        "https://github.com/1919013/adguard-vpn-desktop"
    ))
    root.pack_start(button, False, False, 0)
    return root
