"""Regression checks for copyable user-facing GTK messages."""
import unittest
from pathlib import Path

ROOT = Path(__file__).parents[1]


class CopyableMessagesTests(unittest.TestCase):
    def test_main_window_installs_recursive_copy_behavior_after_building_tabs(self):
        source = (ROOT / "ui/window.py").read_text(encoding="utf-8")
        self.assertIn("make_messages_copyable(self)", source)

    def test_dynamic_children_are_also_processed(self):
        source = (ROOT / "services/copyable_messages.py").read_text(encoding="utf-8")
        self.assertIn("widget.set_selectable(True)", source)
        self.assertIn('widget.connect("add"', source)
        self.assertIn('widget.connect("button-press-event", popup)', source)
        self.assertIn('label="Копировать сообщение"', source)

    def test_long_message_dialog_has_copy_all_action(self):
        source = (ROOT / "ui/dialogs.py").read_text(encoding="utf-8")
        self.assertIn('dialog.add_button("Копировать всё", Gtk.ResponseType.APPLY)', source)
        self.assertIn("clipboard.set_text", source)


if __name__ == "__main__":
    unittest.main()
