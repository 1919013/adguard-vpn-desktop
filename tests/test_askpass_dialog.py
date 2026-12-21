"""Structural regression test for the desktop sudo askpass dialog."""
import unittest
from pathlib import Path


class AskpassDialogTests(unittest.TestCase):
    def test_password_dialog_is_presented_above_the_main_window(self):
        source = (Path(__file__).parents[1] / "tools" / "adguard-vpn-desktop-askpass").read_text(encoding="utf-8")
        self.assertIn('settings.set_property("gtk-application-prefer-dark-theme", True)', source)
        self.assertIn("dialog.set_modal(True)", source)
        self.assertIn("dialog.set_keep_above(True)", source)
        self.assertIn("dialog.set_urgency_hint(True)", source)
        self.assertIn("dialog.present()", source)
        self.assertIn("entry.grab_focus()", source)
        self.assertIn('entry.set_text("")', source)


if __name__ == "__main__":
    unittest.main()
