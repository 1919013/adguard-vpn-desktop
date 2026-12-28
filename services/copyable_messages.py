"""Make all user-visible GTK messages selectable and copyable."""
from __future__ import annotations


def make_messages_copyable(root):
    """Recursively enable selection and a right-click copy action on message widgets.

    Clipboard payload is read from the widget at invocation time, so dynamic
    status labels always copy their current complete text.
    """
    from gi.repository import Gtk, Gdk

    def copy_text(widget, _event=None):
        if isinstance(widget, Gtk.Label):
            value = widget.get_text()
        elif isinstance(widget, Gtk.TextView):
            buffer = widget.get_buffer()
            start, end = buffer.get_bounds()
            value = buffer.get_text(start, end, True)
        else:
            value = ""
        if value:
            Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(value, -1)
            Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).store()
        return True

    def popup(widget, event):
        if event is not None and event.button != 3:
            return False
        menu = Gtk.Menu()
        item = Gtk.MenuItem(label="Копировать сообщение")
        item.connect("activate", lambda *_args: copy_text(widget))
        menu.append(item)
        menu.show_all()
        if event is None:
            menu.popup_at_widget(widget, Gdk.Gravity.SOUTH_WEST, Gdk.Gravity.NORTH_WEST, None)
        else:
            menu.popup_at_pointer(event)
        return True

    seen = set()

    def visit(widget):
        identity = hash(widget)
        if identity in seen:
            return
        seen.add(identity)
        if isinstance(widget, Gtk.Label):
            widget.set_selectable(True)
            widget.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
            widget.connect("button-press-event", popup)
        elif isinstance(widget, Gtk.TextView):
            widget.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
            widget.connect("button-press-event", popup)
        if isinstance(widget, Gtk.Container):
            widget.connect("add", lambda _container, child: visit(child))
            for child in widget.get_children():
                visit(child)
    visit(root)
