"""VPN connection feature: controller and GTK tab."""
from __future__ import annotations

import re
import threading

from core.vpn import VPNService
from core.servers import find_locations
from services.location_cache import LocationCache
from services.preferences import load_preferences


class ConnectionController:
    """UI-independent controller used by the GTK connection tab."""

    def __init__(self, service: VPNService | None = None):
        self.service = service or VPNService()

    def get_status(self):
        return self.service.status()

    def get_locations(self):
        return self.service.list_locations()

    def connect(self, city: str | None = None):
        return self.service.connect(city)

    def disconnect(self):
        return self.service.disconnect()


def _clean_cli_output(value: str) -> str:
    value = re.sub(r"(?:\x1b|\x9b)?\[[0-?]*[ -/]*[@-~]", "", value or "")
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", value)


def build_connection_tab():
    """Build the connection tab; GTK is imported lazily for headless tests."""
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk, GLib

    controller = ConnectionController()
    location_cache = LocationCache()
    root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
    root.set_border_width(12)

    status_label = Gtk.Label(label="Проверка состояния AdGuard VPN…", xalign=0)
    status_label.set_line_wrap(True)
    status_label.set_selectable(True)
    root.pack_start(status_label, False, False, 0)

    warning_label = Gtk.Label(label="", xalign=0)
    warning_label.set_line_wrap(True)
    warning_label.get_style_context().add_class("warning")
    root.pack_start(warning_label, False, False, 0)

    root.pack_start(Gtk.Label(label="Местоположение VPN-сервера", xalign=0), False, False, 0)
    location_line = Gtk.Box(spacing=8)
    root.pack_start(location_line, False, False, 0)
    location_combo = Gtk.ComboBoxText.new_with_entry()
    location_combo.set_hexpand(True)
    entry = location_combo.get_child()
    entry.set_placeholder_text("Поиск: например, Riga или Latvia")
    location_line.pack_start(location_combo, True, True, 0)

    locations: list[dict] = []

    from ui.dialogs import show_scrolled_message

    def show_message(title, body):
        parent = root.get_toplevel()
        if not isinstance(parent, Gtk.Window):
            parent = None
        show_scrolled_message(parent, title, body)

    def run_async(operation, callback):
        def worker():
            try:
                result = operation()
            except Exception as error:
                result = (1, str(error))
            GLib.idle_add(callback, result)

        threading.Thread(target=worker, daemon=True).start()

    def display_locations(items):
        nonlocal locations
        locations = list(items)
        location_combo.remove_all()
        location_combo.append_text("Автоматически / последний сервер")
        for item in locations:
            location_combo.append_text(item["label"])
        location_combo.set_active(0)

    def update_status(result):
        code, output = result
        clean = _clean_cli_output(output)
        status_label.set_text(clean or "Статус не получен")
        lower = (output or "").casefold()
        has_dns_warning = "dns" in lower and (
            "could not" in lower or "bypass" in lower or "не удалось" in lower
        )
        warning_label.set_text(
            "⚠ AdGuard VPN сообщает о проблеме с системным DNS. DNS-запросы могут обходить VPN."
            if has_dns_warning else ""
        )
        if code != 0 and not clean:
            status_label.set_text("Не удалось получить состояние VPN.")

    def refresh_status():
        status_label.set_text("Проверка состояния AdGuard VPN…")
        run_async(controller.get_status, update_status)

    def update_locations(result):
        if len(result) == 2:
            code, output = result
            found = []
        else:
            code, output, found = result
        if code == 0 and found:
            if location_cache.save(found):
                display_locations(found)
            else:
                # The fresh list is still usable in this session even if the
                # state directory is read-only or unavailable.
                display_locations(found)
            return

        # Never replace a known-good list with an empty, invalid or failed
        # response. Keep the cached rows available for connection attempts.
        if not locations:
            cached = location_cache.load()
            if cached:
                display_locations(cached)
        if code != 0:
            show_message("Не удалось обновить список серверов", output)
        elif not found:
            show_message(
                "Список серверов не обновлён",
                "CLI вернул пустой или нераспознанный список. "
                "Предыдущий сохранённый список оставлен без изменений.",
            )

    def load_locations(*_):
        if not locations:
            location_combo.remove_all()
            location_combo.append_text("Загрузка списка…")
            location_combo.set_active(0)
        run_async(controller.get_locations, update_locations)

    def operation_done(result):
        code, output = result
        show_message("Результат операции", output or (
            "Команда выполнена." if code == 0 else "Команда завершилась с ошибкой."
        ))
        refresh_status()

    def connect_vpn(*_):
        index = location_combo.get_active()
        if index == 0:
            city = None
        elif index > 0:
            city = locations[index - 1]["city"] if index - 1 < len(locations) else None
        else:
            query = entry.get_text().strip()
            if not query:
                city = None
            else:
                matches = find_locations(query, locations)
                if len(matches) != 1:
                    show_message(
                        "Сервер не выбран",
                        "Уточните название города или страны либо выберите сервер из списка.",
                    )
                    return
                city = matches[0]["city"]

        status_label.set_text("Подключение…")
        run_async(lambda: controller.connect(city), operation_done)

    def disconnect_vpn(*_):
        if load_preferences().get("confirm_before_disconnect", True):
            dialog = Gtk.MessageDialog(
                transient_for=root.get_toplevel() if isinstance(root.get_toplevel(), Gtk.Window) else None,
                flags=Gtk.DialogFlags.MODAL,
                message_type=Gtk.MessageType.WARNING,
                buttons=Gtk.ButtonsType.CANCEL,
                text="Отключить AdGuard VPN?",
            )
            dialog.format_secondary_text(
                "После отключения VPN сетевой трафик больше не будет проходить через VPN-туннель."
            )
            dialog.add_button("Отключить", Gtk.ResponseType.OK)
            response = dialog.run()
            dialog.destroy()
            if response != Gtk.ResponseType.OK:
                return
        status_label.set_text("Отключение…")
        run_async(controller.disconnect, operation_done)

    controls = Gtk.Box(spacing=8)
    root.pack_start(controls, False, False, 0)
    load_button = Gtk.Button(label="Обновить список")
    load_button.connect("clicked", load_locations)
    controls.pack_start(load_button, False, False, 0)
    connect_button = Gtk.Button(label="Подключить")
    connect_button.connect("clicked", connect_vpn)
    controls.pack_start(connect_button, False, False, 0)
    disconnect_button = Gtk.Button(label="Отключить")
    disconnect_button.connect("clicked", disconnect_vpn)
    controls.pack_start(disconnect_button, False, False, 0)
    refresh_button = Gtk.Button(label="Обновить статус")
    refresh_button.connect("clicked", lambda *_: refresh_status())
    controls.pack_start(refresh_button, False, False, 0)

    hint = Gtk.Label(
        label="Последний успешно полученный список серверов показывается сразу; "
              "обновление выполняется в фоне. При ошибке прежний список сохраняется.",
        xalign=0,
    )
    hint.set_line_wrap(True)
    root.pack_start(hint, False, False, 0)

    cached_locations = location_cache.load()
    if cached_locations:
        display_locations(cached_locations)

    refresh_status()
    load_locations()
    return root
