"""Notebook tab assembly."""
from modules.applications import build_applications_tab
from modules.connection import build_connection_tab
from modules.dns import build_dns_tab
from modules.interfaces import build_interfaces_tab
from modules.help import build_help_tab
from modules.program import build_program_tab


def _append_scrollable_tab(notebook, widget, title):
    """Keep long tab content scrollable instead of enlarging the main window."""
    from gi.repository import Gtk

    scroller = Gtk.ScrolledWindow()
    scroller.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
    # Do not let a page's natural height become the notebook/window minimum.
    scroller.set_propagate_natural_height(False)
    scroller.set_min_content_height(0)
    scroller.set_hexpand(True)
    scroller.set_vexpand(True)
    scroller.add(widget)
    notebook.append_page(scroller, Gtk.Label(label=title))


def build_tabs(notebook):
    """Populate the main notebook and return it."""
    from gi.repository import Gtk

    _append_scrollable_tab(notebook, build_connection_tab(), "Подключение")
    _append_scrollable_tab(notebook, build_applications_tab(), "Приложения")
    _append_scrollable_tab(notebook, build_program_tab(), "Программа AdGuard")

    page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    page.set_border_width(16)
    label = Gtk.Label(label="Настройки приложения будут добавлены следующим этапом.")
    label.set_xalign(0)
    label.set_line_wrap(True)
    page.pack_start(label, False, False, 0)
    _append_scrollable_tab(notebook, page, "Настройки")

    _append_scrollable_tab(notebook, build_dns_tab(), "DNS и защита")
    _append_scrollable_tab(notebook, build_interfaces_tab(), "Сетевые интерфейсы")
    _append_scrollable_tab(notebook, build_help_tab(), "Помощь")
    return notebook
