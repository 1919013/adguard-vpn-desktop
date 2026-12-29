"""Persistent application preferences with apply/restart controls."""
from __future__ import annotations

from services.copyable_messages import make_messages_copyable

import os
import sys
from pathlib import Path

from services.app_settings import DEFAULT_SETTINGS, load_settings, save_settings


def build_settings_tab():
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    root.set_border_width(16)

    title = Gtk.Label()
    title.set_markup("<b>Настройки приложения</b>")
    title.set_xalign(0)
    root.pack_start(title, False, False, 0)

    note = Gtk.Label(
        label="Настройки хранятся отдельно для текущего пользователя в ~/.config/adguard-vpn-desktop/settings.json. "
              "Изменения вступают в силу после перезапуска оболочки.",
        xalign=0,
    )
    note.set_line_wrap(True)
    root.pack_start(note, False, False, 0)

    values = load_settings()
    controls = {}

    def add_option(key, label, description):
        check = Gtk.CheckButton(label=label)
        check.set_active(values[key])
        check.set_tooltip_text(description)
        root.pack_start(check, False, False, 0)
        detail = Gtk.Label(label=description, xalign=0)
        detail.set_line_wrap(True)
        root.pack_start(detail, False, False, 0)
        controls[key] = check

    add_option(
        "refresh_status_on_startup",
        "Проверять состояние VPN при запуске",
        "При включении вкладка «Подключение» автоматически запрашивает статус AdGuard VPN CLI.",
    )
    add_option(
        "refresh_locations_on_startup",
        "Обновлять список VPN-локаций при запуске",
        "При включении оболочка обновляет список локаций в фоне. Ручное обновление доступно в любом случае.",
    )
    add_option(
        "keep_location_cache",
        "Сохранять последний успешный список локаций",
        "Кэш показывается сразу при запуске. Ошибочный или пустой ответ CLI не стирает предыдущий список.",
    )

    status = Gtk.Label(label="", xalign=0)
    status.set_line_wrap(True)
    root.pack_start(status, False, False, 0)

    def current_values():
        result = load_settings()
        result.update({key: control.get_active() for key, control in controls.items()})
        return result

    def save(show_confirmation=True):
        try:
            path = save_settings(current_values())
            status.set_text("Настройки сохранены: " + str(path))
            if show_confirmation:
                dialog = Gtk.MessageDialog(
                    transient_for=root.get_toplevel(),
                    flags=Gtk.DialogFlags.MODAL,
                    message_type=Gtk.MessageType.INFO,
                    buttons=Gtk.ButtonsType.OK,
                    text="Настройки сохранены",
                )
                make_messages_copyable(dialog)
                dialog.format_secondary_text(
                    "Чтобы изменения повлияли на вкладку «Подключение», перезапустите ADGuard VPN Desktop."
                )
                dialog.run()
                dialog.destroy()
            return True
        except (OSError, ValueError) as exc:
            status.set_text("Не удалось сохранить настройки: " + str(exc))
            return False

    row = Gtk.Box(spacing=8)
    root.pack_start(row, False, False, 0)

    save_button = Gtk.Button(label="Сохранить")
    save_button.connect("clicked", lambda *_: save())
    row.pack_start(save_button, False, False, 0)

    restart_button = Gtk.Button(label="Сохранить и перезапустить")
    def save_and_restart(*_):
        if not save(show_confirmation=False):
            return
        dialog = Gtk.MessageDialog(
            transient_for=root.get_toplevel(),
            flags=Gtk.DialogFlags.MODAL,
            message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.CANCEL,
            text="Перезапустить ADGuard VPN Desktop?",
        )
        make_messages_copyable(dialog)
        dialog.format_secondary_text("Окно будет закрыто и приложение запустится заново с новыми настройками.")
        dialog.add_button("Перезапустить", Gtk.ResponseType.OK)
        response = dialog.run()
        dialog.destroy()
        if response == Gtk.ResponseType.OK:
            main_file = Path(__file__).resolve().parents[1] / "main.py"
            os.execv(sys.executable, [sys.executable, str(main_file)])

    restart_button.connect("clicked", save_and_restart)
    row.pack_start(restart_button, False, False, 0)

    reset_button = Gtk.Button(label="Значения по умолчанию")
    def reset_defaults(*_):
        for key, control in controls.items():
            control.set_active(DEFAULT_SETTINGS[key])
        status.set_text("Выбраны значения по умолчанию. Нажмите «Сохранить» для записи.")
    reset_button.connect("clicked", reset_defaults)
    row.pack_start(reset_button, False, False, 0)

    return root
