"""Notebook tab assembly and consistent per-tab purpose headers."""
from modules.applications import build_applications_tab
from modules.connection import build_connection_tab
from modules.dns import build_dns_tab
from modules.interfaces import build_interfaces_tab
from modules.help import build_help_tab
from modules.info import build_info_tab
from modules.program import build_program_tab
from modules.settings import build_settings_tab
from modules.language import build_language_tab
from services.language import tab_translation


TAB_REGISTRY = [
    ("connection", build_connection_tab, False),
    ("applications", build_applications_tab, True),
    ("program", build_program_tab, True),
    ("interfaces", build_interfaces_tab, True),
    ("dns", build_dns_tab, True),
    ("info", build_info_tab, True),
    ("help", build_help_tab, True),
    ("settings", build_settings_tab, True),
    ("language", build_language_tab, False),
]


def _append_scrollable_tab(notebook, widget, title, purpose, tab_title, has_heading):
    """Add a title and one-sentence purpose before the tab's controls."""
    from gi.repository import Gtk

    if has_heading:
        children = widget.get_children()
        if children and isinstance(children[0], Gtk.Label):
            widget.remove(children[0])

    heading = Gtk.Label()
    heading.set_markup("<b>{}</b>".format(title))
    heading.set_xalign(0)
    heading.set_line_wrap(True)
    heading.set_margin_bottom(4)
    heading.get_style_context().add_class("tab-heading")
    widget.pack_start(heading, False, False, 0)
    widget.reorder_child(heading, 0)

    description = Gtk.Label(label=purpose, xalign=0)
    description.set_line_wrap(True)
    description.set_selectable(True)
    description.get_style_context().add_class("dim-label")
    description.set_margin_bottom(10)
    widget.pack_start(description, False, False, 0)
    widget.reorder_child(description, 1)

    scroller = Gtk.ScrolledWindow()
    scroller.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
    scroller.set_propagate_natural_height(False)
    scroller.set_min_content_height(0)
    scroller.set_hexpand(True)
    scroller.set_vexpand(True)
    scroller.add(widget)

    label = Gtk.Label(label=tab_title)
    label.set_line_wrap(True)
    label.set_justify(Gtk.Justification.CENTER)
    label.set_width_chars(11)
    label.set_max_width_chars(13)
    label.set_xalign(0.5)
    notebook.append_page(scroller, label)


def build_tabs(notebook):
    """Populate the main notebook and return it."""
    for key, builder, has_heading in TAB_REGISTRY:
        text = tab_translation(key)
        _append_scrollable_tab(
            notebook, builder(), text["title"], text["purpose"],
            text["tab_label"], has_heading,
        )
    return notebook
