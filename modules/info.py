"""About / project information tab."""
from __future__ import annotations

import webbrowser

from config import APP_NAME, APP_VERSION

REPOSITORY_URL = "https://github.com/1919013/adguard-vpn-desktop"


def build_info_tab():
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    root.set_border_width(18)
    heading = Gtk.Label()
    heading.set_markup(f"<big><b>{APP_NAME}</b></big>")
    heading.set_xalign(0)
    root.pack_start(heading, False, False, 0)
    details = Gtk.Label(
        label=f"Версия: {APP_VERSION}\n"
              "Тип: общественная графическая оболочка для AdGuard VPN CLI\n"
              "Это не официальное настольное приложение AdGuard и проект не связан с AdGuard.\n\n"
              "Лицензия: GPL-3.0-or-later\n"
              "idea: Karpushin Viktor https://t.me/Karpuschin",
        xalign=0,
    )
    details.set_selectable(True)
    details.set_line_wrap(True)
    root.pack_start(details, False, False, 0)
    link = Gtk.Button(label="Открыть репозиторий проекта на GitHub")
    link.connect("clicked", lambda *_: webbrowser.open(REPOSITORY_URL))
    root.pack_start(link, False, False, 0)
    return root
