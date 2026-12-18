"""Dedicated language-selection tab."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from services.app_settings import load_settings, save_settings


def build_language_tab():
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    root.set_border_width(14)

    note = Gtk.Label(
        label=(
            "Выберите язык интерфейса. Выбор сохраняется отдельно для текущего пользователя. "
            "Для применения потребуется перезапуск программы."
        ),
        xalign=0,
    )
    note.set_line_wrap(True)
    root.pack_start(note, False, False, 0)

    warning = Gtk.Label(
        label=(
            "Важно: английский перевод пока частичный — на английском отображаются названия "
            "вкладок и пояснения под ними; содержимое остальных разделов ещё переводится."
        ),
        xalign=0,
    )
    warning.set_line_wrap(True)
    warning.get_style_context().add_class("warning")
    root.pack_start(warning, False, False, 0)

    values = load_settings()
    language = Gtk.ComboBoxText()
    language.append("ru", "Русский")
    language.append("en", "English (частичный перевод)")
    language.set_active_id(values.get("language", "ru"))
    root.pack_start(language, False, False, 0)

    status = Gtk.Label(label="", xalign=0)
    status.set_line_wrap(True)
    root.pack_start(status, False, False, 0)

    def apply_language(*_):
        selected = language.get_active_id()
        if selected not in {"ru", "en"}:
            status.set_text("Выберите язык из списка.")
            return
        current = load_settings()
        current["language"] = selected
        try:
            save_settings(current)
        except (OSError, ValueError) as exc:
            status.set_text("Не удалось сохранить язык: " + str(exc))
            return

        dialog = Gtk.MessageDialog(
            transient_for=root.get_toplevel(),
            flags=Gtk.DialogFlags.MODAL,
            message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.CANCEL,
            text="Перезапустить ADGuard VPN Desktop?",
        )
        dialog.format_secondary_text(
            "Язык будет применён после перезапуска. Активное VPN-подключение не изменяется."
        )
        dialog.add_button("Перезапустить", Gtk.ResponseType.OK)
        response = dialog.run()
        dialog.destroy()
        if response == Gtk.ResponseType.OK:
            main_file = Path(__file__).resolve().parents[1] / "main.py"
            os.execv(sys.executable, [sys.executable, str(main_file)])
        status.set_text("Язык сохранён. Перезапустите программу, чтобы применить изменение.")

    button = Gtk.Button(label="Сохранить язык и перезапустить")
    button.connect("clicked", apply_language)
    root.pack_start(button, False, False, 0)
    return root
