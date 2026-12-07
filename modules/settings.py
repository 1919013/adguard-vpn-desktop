"""GTK settings tab backed by private per-user preferences."""
from __future__ import annotations

from services.preferences import load_preferences, save_preferences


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
    description = Gtk.Label(
        label="Эти параметры относятся только к графической оболочке. "
              "Они не меняют настройки AdGuard VPN CLI, DNS, NetworkManager или маршруты.",
        xalign=0,
    )
    description.set_line_wrap(True)
    root.pack_start(description, False, False, 0)
    values = load_preferences()
    confirm = Gtk.CheckButton(label="Запрашивать подтверждение перед отключением VPN")
    confirm.set_active(values["confirm_before_disconnect"])
    root.pack_start(confirm, False, False, 0)
    status = Gtk.Label(label="Настройки хранятся отдельно в пользовательском каталоге XDG.", xalign=0)
    status.set_line_wrap(True)
    root.pack_start(status, False, False, 0)
    def changed(widget):
        values["confirm_before_disconnect"] = widget.get_active()
        try:
            save_preferences(values)
            status.set_text("Настройка сохранена.")
        except (OSError, ValueError) as exc:
            status.set_text("Не удалось сохранить настройку: " + str(exc))
    confirm.connect("toggled", changed)
    return root
