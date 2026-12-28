"""Main GTK application window with work-area-aware geometry."""
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk

from ui.tabs import build_tabs
from ui.window_geometry import clamp_window_position, initial_window_size
from services.copyable_messages import make_messages_copyable


class MainWindow(Gtk.Window):
    def __init__(self):
        super().__init__(title="ADGuard VPN Desktop")
        self.set_decorated(True)
        self.set_resizable(True)
        self.set_keep_above(False)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.connect("destroy", Gtk.main_quit)
        self.connect("realize", self._on_realize)
        self.connect("configure-event", self._on_configure)

        screen = Gdk.Screen.get_default()
        self._last_workarea = None
        if screen is not None:
            monitor = screen.get_primary_monitor()
            if monitor < 0:
                monitor = 0
            area = screen.get_monitor_workarea(monitor)
            self._last_workarea = area
            width, height = initial_window_size(area.width, area.height)
        else:
            # Defensive fallback for unusual GTK display backends.
            width, height = 800, 540
        self.set_default_size(width, height)

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        outer.set_border_width(8)
        outer.set_hexpand(True)
        outer.set_vexpand(True)
        self.add(outer)

        heading = Gtk.Label()
        heading.set_markup("<b>ADGuard VPN Desktop</b>")
        heading.set_xalign(0)
        outer.pack_start(heading, False, False, 0)

        notebook = Gtk.Notebook()
        notebook.set_scrollable(True)
        notebook.set_hexpand(True)
        notebook.set_vexpand(True)
        outer.pack_start(notebook, True, True, 0)
        build_tabs(notebook)
        make_messages_copyable(self)

    def _workarea_for_window(self):
        screen = self.get_screen()
        gdk_window = self.get_window()
        if screen is None:
            return None
        monitor = (
            screen.get_monitor_at_window(gdk_window)
            if gdk_window is not None else screen.get_primary_monitor()
        )
        if monitor < 0:
            monitor = 0
        return screen.get_monitor_workarea(monitor)

    def _fit_to_workarea(self):
        area = self._workarea_for_window()
        if area is None:
            return
        self._last_workarea = area
        gdk_window = self.get_window()
        if gdk_window is not None:
            state = gdk_window.get_state()
            if state & Gdk.WindowState.MAXIMIZED:
                return

        x, y = self.get_position()
        width, height = self.get_size()
        target_width = min(width, area.width)
        target_height = min(height, area.height)
        if (target_width, target_height) != (width, height):
            self.resize(max(1, target_width), max(1, target_height))
        target_x, target_y = clamp_window_position(
            x, y, target_width, target_height,
            area.x, area.y, area.width, area.height,
        )
        if (target_x, target_y) != (x, y):
            self.move(target_x, target_y)

    def _on_realize(self, *_args):
        self._fit_to_workarea()

    def _on_configure(self, *_args):
        self._fit_to_workarea()
        return False


def run():
    window = MainWindow()
    window.show_all()
    Gtk.main()
