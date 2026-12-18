"""Read-only network interface discovery with explanations of each interface role."""
from __future__ import annotations

import threading

from services.interface_manager import InterfaceManager


def _interface_role(item: dict) -> str:
    name = str(item.get("name", ""))
    kind = str(item.get("kind", "")).casefold()
    if name.startswith("tun") or kind == "tun":
        return "VPN-туннель: виртуальный интерфейс, через который проходит трафик VPN."
    if kind in {"ether", "ethernet", "wifi", "wlan"}:
        return (
            "Физическое подключение к сети. Через него компьютер выходит в интернет; "
            "зашифрованное соединение с VPN-сервером также использует физическую сеть."
        )
    return "Дополнительный или виртуальный сетевой интерфейс; вкладка только показывает его состояние."


def build_interfaces_tab(manager: InterfaceManager | None = None):
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk, GLib

    manager = manager or InterfaceManager()
    root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=9)
    root.set_border_width(14)
    title = Gtk.Label()
    title.set_markup("<b>Сетевые интерфейсы</b>")
    title.set_xalign(0)
    root.pack_start(title, False, False, 0)
    intro = Gtk.Label(
        label=("Эта вкладка предназначена для просмотра, а не для настройки сети. "
               "Она не меняет DNS, маршруты, NetworkManager или подключение VPN."),
        xalign=0,
    )
    intro.set_line_wrap(True)
    root.pack_start(intro, False, False, 0)
    current = Gtk.Label(label="Состояние AdGuard VPN: проверка…", xalign=0)
    current.set_line_wrap(True)
    current.set_selectable(True)
    root.pack_start(current, False, False, 0)
    legend = Gtk.Label(
        label=(
            "Как читать список:\n"
            "• Ethernet / Wi-Fi — физический путь в интернет и транспорт VPN-соединения.\n"
            "• tun0 (или другой tun*) — виртуальный VPN-туннель для трафика внутри VPN.\n"
            "• UP / DOWN — административное состояние интерфейса, а не проверка доступности сайтов.\n"
            "• IP-адреса — адреса, назначенные интерфейсу.\n"
            "• NetworkManager — тип устройства, состояние и имя активного профиля, если он управляет устройством."
        ),
        xalign=0,
    )
    legend.set_line_wrap(True)
    root.pack_start(legend, False, False, 0)
    scroller = Gtk.ScrolledWindow()
    scroller.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
    scroller.set_vexpand(True)
    root.pack_start(scroller, True, True, 0)
    list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    list_box.set_border_width(6)
    scroller.add(list_box)
    footer = Gtk.Label(
        label=("Кнопка обновления повторно считывает состояние устройств и VPN. "
               "Выбор интерфейса и изменение сетевых параметров здесь не предусмотрены."),
        xalign=0,
    )
    footer.set_line_wrap(True)
    root.pack_start(footer, False, False, 0)
    refresh = Gtk.Button(label="Обновить интерфейсы и статус")
    refresh.set_tooltip_text("Повторно прочитать список интерфейсов и статус AdGuard VPN; настройки не меняются.")
    root.pack_start(refresh, False, False, 0)

    def refresh_data(*_):
        refresh.set_sensitive(False)
        current.set_text("Проверка текущего интерфейса AdGuard VPN…")
        for child in list_box.get_children():
            list_box.remove(child)
        list_box.pack_start(Gtk.Label(label="Обнаружение сетевых устройств…", xalign=0), False, False, 0)
        list_box.show_all()
        def worker():
            try:
                interfaces = manager.list_interfaces()
                path = manager.adguard_path()
                GLib.idle_add(show_data, interfaces, path, None)
            except Exception as exc:
                GLib.idle_add(show_data, [], None, str(exc))
        threading.Thread(target=worker, daemon=True).start()

    def show_data(interfaces, path, error):
        refresh.set_sensitive(True)
        for child in list_box.get_children():
            list_box.remove(child)
        if error:
            current.set_text("Не удалось определить состояние сети: " + error)
        else:
            if path["connected"]:
                current.set_text("AdGuard VPN подключён. Туннельный интерфейс: " + path["interface"])
            else:
                current.set_text("AdGuard VPN не подтверждён как подключённый. " + path["detail"])
            if not interfaces:
                list_box.pack_start(Gtk.Label(label="Сетевые интерфейсы не обнаружены.", xalign=0), False, False, 0)
            for item in interfaces:
                addresses = ", ".join(item["addresses"]) if item["addresses"] else "IP-адреса не назначены"
                label = (
                    f'{item["name"]}  [{item["state"]}]  ·  {item["kind"]}\n'
                    f'{_interface_role(item)}\n'
                    f'Адреса: {addresses}\n'
                    f'NetworkManager: {item["network_manager"]}'
                )
                frame = Gtk.Frame()
                frame.set_shadow_type(Gtk.ShadowType.IN)
                details = Gtk.Label(label=label, xalign=0)
                details.set_line_wrap(True)
                details.set_selectable(True)
                details.set_margin_top(6)
                details.set_margin_bottom(6)
                details.set_margin_start(8)
                details.set_margin_end(8)
                frame.add(details)
                list_box.pack_start(frame, False, False, 0)
        list_box.show_all()
        return False

    refresh.connect("clicked", refresh_data)
    refresh_data()
    return root
