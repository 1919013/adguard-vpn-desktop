"""VPN connection feature: controller and GTK tab."""
from __future__ import annotations

import re
import threading

from core.vpn import VPNService
from core.servers import find_locations
from services.location_cache import LocationCache
from services.app_settings import load_settings
from services.favorites import FavoriteServers, favorite_key, favorite_display_label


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
    favorites_store = FavoriteServers()
    favorites = favorites_store.load()
    settings = load_settings()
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

    favorites_line = Gtk.Box(spacing=8)
    root.pack_start(favorites_line, False, False, 0)
    favorites_combo = Gtk.ComboBoxText()
    favorites_combo.set_hexpand(True)
    favorites_combo.set_tooltip_text("Сохранённые избранные VPN-серверы")
    favorites_line.pack_start(favorites_combo, True, True, 0)
    favorite_add_button = Gtk.Button(label="В избранное")
    favorite_add_button.set_tooltip_text("Добавить выбранный сервер в избранное")
    favorites_line.pack_start(favorite_add_button, False, False, 0)
    favorite_remove_button = Gtk.Button(label="Убрать")
    favorite_remove_button.set_tooltip_text("Удалить выбранный сервер из избранного")
    favorites_line.pack_start(favorite_remove_button, False, False, 0)
    favorite_connect_button = Gtk.Button(label="Подключить избранный")
    favorites_line.pack_start(favorite_connect_button, False, False, 0)

    locations: list[dict] = []
    locations_are_live = False
    vpn_action_buttons = []
    vpn_operation_in_progress = False
    status_refresh_generation = 0

    def set_vpn_actions_enabled(enabled: bool):
        for button in vpn_action_buttons:
            button.set_sensitive(enabled)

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

        try:
            threading.Thread(target=worker, daemon=True).start()
        except Exception as error:
            callback((1, "Не удалось запустить фоновую операцию: " + str(error)))

    def display_favorites():
        favorites_combo.remove_all()
        for item in favorites:
            label = favorite_display_label(
                item, locations, has_live_list=locations_are_live
            )
            favorites_combo.append(item["key"], label)
        if favorites:
            favorites_combo.set_active(0)
        else:
            favorites_combo.append_text("Избранных серверов пока нет")
            favorites_combo.set_active(0)

    def display_locations(items, *, live=False):
        nonlocal locations, locations_are_live
        locations = list(items)
        locations_are_live = live
        location_combo.remove_all()
        location_combo.append_text("Автоматически / последний сервер")
        for item in locations:
            location_combo.append_text(item["label"])
        location_combo.set_active(0)
        display_favorites()

    def update_status(result):
        code, output = result
        clean = _clean_cli_output(output)
        status_label.set_text(clean or "Статус не получен")
        lower = (output or "").casefold()
        has_dns_warning = "dns" in lower and (
            "could not" in lower or "bypass" in lower or "не удалось" in lower
        )
        warning_label.set_text(
            "⚠ VPN-туннель и системный DNS — разные состояния. AdGuard VPN CLI не смог "
            "применить настройку Change system DNS. По пояснению разработчика AdGuard, "
            "при настроенном публичном системном DNS запросы всё ещё могут перенаправляться "
            "самим CLI; это предупреждение само по себе не доказывает утечку, но защиту DNS "
            "нужно проверить отдельно. Вкладка «DNS и защита» содержит read-only диагностику."
            if has_dns_warning else ""
        )
        if code != 0 and not clean:
            status_label.set_text("Не удалось получить состояние VPN.")

    def refresh_status():
        nonlocal status_refresh_generation
        status_refresh_generation += 1
        request_generation = status_refresh_generation
        status_label.set_text("Проверка состояния AdGuard VPN…")

        def status_done(result):
            # Ignore a status request that started before a lifecycle operation
            # or was superseded by a newer refresh.
            if vpn_operation_in_progress or request_generation != status_refresh_generation:
                return
            update_status(result)

        run_async(controller.get_status, status_done)

    def update_locations(result):
        if len(result) == 2:
            code, output = result
            found = []
        else:
            code, output, found = result
        if code == 0 and found:
            if settings["keep_location_cache"]:
                location_cache.save(found)
            display_locations(found, live=True)
            return

        if not locations and settings["keep_location_cache"]:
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

    def begin_vpn_operation(label):
        nonlocal vpn_operation_in_progress, status_refresh_generation
        vpn_operation_in_progress = True
        status_refresh_generation += 1
        set_vpn_actions_enabled(False)
        status_label.set_text(label)

    def operation_done(result):
        nonlocal vpn_operation_in_progress
        code, output = result
        vpn_operation_in_progress = False
        set_vpn_actions_enabled(True)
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

        begin_vpn_operation("Подключение…")
        run_async(lambda: controller.connect(city), operation_done)

    def add_favorite(*_):
        index = location_combo.get_active()
        if index <= 0 or index - 1 >= len(locations):
            show_message("Сервер не выбран", "Выберите конкретный сервер из полного списка, затем нажмите «В избранное».")
            return
        item = locations[index - 1]
        try:
            key = favorite_key(item)
        except ValueError as exc:
            show_message("Не удалось добавить сервер", str(exc))
            return
        if any(value["key"] == key for value in favorites):
            show_message("Избранное", "Этот сервер уже находится в избранном.")
            return
        if not favorites_store.add(item):
            show_message("Ошибка сохранения", "Не удалось сохранить список избранных серверов в пользовательской конфигурации.")
            return
        favorites[:] = favorites_store.load()
        display_favorites()
        show_message("Избранное", f"Сервер «{item['label']}» добавлен в избранное.")

    def remove_favorite(*_):
        key = favorites_combo.get_active_id()
        if not key or not favorites:
            return
        selected = next((item for item in favorites if item["key"] == key), None)
        if selected is None:
            return
        if not favorites_store.remove(selected):
            show_message("Ошибка сохранения", "Не удалось обновить список избранного.")
            return
        favorites[:] = favorites_store.load()
        display_favorites()

    def connect_favorite(*_):
        key = favorites_combo.get_active_id()
        selected = next((item for item in favorites if item["key"] == key), None)
        if selected is None:
            show_message("Избранное пусто", "Сначала добавьте сервер в избранное.")
            return
        begin_vpn_operation(f"Подключение к избранному серверу {selected['city']}…")
        run_async(lambda: controller.connect(selected["city"]), operation_done)

    favorite_add_button.connect("clicked", add_favorite)
    favorite_remove_button.connect("clicked", remove_favorite)
    favorite_connect_button.connect("clicked", connect_favorite)
    display_favorites()

    def disconnect_vpn(*_):
        begin_vpn_operation("Отключение…")
        run_async(controller.disconnect, operation_done)

    controls = Gtk.Box(spacing=8)
    root.pack_start(controls, False, False, 0)
    load_button = Gtk.Button(label="Обновить список")
    load_button.connect("clicked", load_locations)
    controls.pack_start(load_button, False, False, 0)
    connect_button = Gtk.Button(label="Подключить")
    connect_button.connect("clicked", connect_vpn)
    controls.pack_start(connect_button, False, False, 0)
    vpn_action_buttons.extend([connect_button, favorite_connect_button])
    disconnect_button = Gtk.Button(label="Отключить")
    disconnect_button.connect("clicked", disconnect_vpn)
    controls.pack_start(disconnect_button, False, False, 0)
    vpn_action_buttons.append(disconnect_button)
    refresh_button = Gtk.Button(label="Обновить статус")
    refresh_button.connect("clicked", lambda *_: refresh_status())
    controls.pack_start(refresh_button, False, False, 0)
    # A status refresh started during connect/disconnect could overwrite the
    # operation feedback with stale data; keep it in the same UI busy group.
    vpn_action_buttons.append(refresh_button)

    hint = Gtk.Label(
        label="Последний успешно полученный список серверов показывается сразу; "
              "обновление выполняется в фоне. При ошибке прежний список сохраняется.",
        xalign=0,
    )
    hint.set_line_wrap(True)
    root.pack_start(hint, False, False, 0)

    cached_locations = location_cache.load() if settings["keep_location_cache"] else []
    if cached_locations:
        display_locations(cached_locations)
    elif not settings["refresh_locations_on_startup"]:
        location_combo.remove_all()
        location_combo.append_text("Нажмите «Обновить список» для загрузки серверов")
        location_combo.set_active(0)

    if settings["refresh_status_on_startup"]:
        refresh_status()
    else:
        status_label.set_text("Автопроверка отключена. Нажмите «Обновить статус» для проверки.")
    if settings["refresh_locations_on_startup"]:
        load_locations()
    return root
