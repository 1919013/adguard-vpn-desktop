"""Notebook tab assembly."""
from modules.applications import build_applications_tab
from modules.connection import build_connection_tab
from modules.dns import build_dns_tab
from modules.interfaces import build_interfaces_tab
from modules.help import build_help_tab
from modules.info import build_info_tab
from modules.program import build_program_tab
from modules.settings import build_settings_tab


def _append_scrollable_tab(notebook, widget, title):
    """Keep long tab content scrollable instead of enlarging the main window."""
    from gi.repository import Gtk

    scroller = Gtk.ScrolledWindow()
    scroller.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
    scroller.set_propagate_natural_height(False)
    scroller.set_min_content_height(0)
    scroller.set_hexpand(True)
    scroller.set_vexpand(True)
    scroller.add(widget)
    notebook.append_page(scroller, Gtk.Label(label=title))


def build_tabs(notebook):
    """Populate the main notebook and return it."""
    _append_scrollable_tab(notebook, build_connection_tab(), "Подключение")
    _append_scrollable_tab(notebook, build_applications_tab(), "Приложения")
    _append_scrollable_tab(notebook, build_program_tab(), "Программа AdGuard")
    _append_scrollable_tab(notebook, build_interfaces_tab(), "Сетевые интерфейсы")
    _append_scrollable_tab(notebook, build_dns_tab(), "DNS и защита")
    _append_scrollable_tab(notebook, build_info_tab(), "Информация об ADGuard")
    _append_scrollable_tab(notebook, build_help_tab(), "Помощь")
    _append_scrollable_tab(notebook, build_settings_tab(), "Настройки")
    return notebook
