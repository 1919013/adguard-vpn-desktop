"""Structural tests for required GTK notebook tabs and purpose descriptions."""
import ast
import unittest
from pathlib import Path

from services.language import TAB_TRANSLATIONS


ROOT = Path(__file__).parents[1]
SOURCE = ROOT / "ui" / "tabs.py"


class TabRegistryTests(unittest.TestCase):
    def setUp(self):
        self.tree = ast.parse(SOURCE.read_text(encoding="utf-8"))

    def registry(self):
        assignment = next(
            node for node in ast.walk(self.tree)
            if isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name) and target.id == "TAB_REGISTRY" for target in node.targets)
        )
        return assignment.value.elts

    def test_all_nine_tabs_have_centralized_ru_and_en_purpose_text(self):
        entries = self.registry()
        self.assertEqual(len(entries), 9)
        keys = []
        for entry in entries:
            self.assertIsInstance(entry, ast.Tuple)
            self.assertEqual(len(entry.elts), 3)
            key = entry.elts[0].value
            keys.append(key)
            self.assertIn(key, TAB_TRANSLATIONS)
            self.assertIn("ru", TAB_TRANSLATIONS[key])
            self.assertIn("en", TAB_TRANSLATIONS[key])
            for language in ("ru", "en"):
                title, purpose, tab_label = TAB_TRANSLATIONS[key][language]
                self.assertTrue(title.strip())
                self.assertTrue(purpose.strip())
                self.assertTrue(tab_label.strip())
            self.assertIsInstance(entry.elts[1], ast.Name)
            self.assertIsInstance(entry.elts[2], ast.Constant)
            self.assertIsInstance(entry.elts[2].value, bool)
        self.assertEqual(set(keys), set(TAB_TRANSLATIONS))

    def test_language_tab_is_part_of_the_required_registry(self):
        keys = [entry.elts[0].value for entry in self.registry()]
        self.assertIn("language", keys)

    def test_long_tab_labels_have_explicit_line_breaks(self):
        language_source = (ROOT / "services" / "language.py").read_text(encoding="utf-8")
        self.assertIn("Программа\\nAdGuard", language_source)
        self.assertIn("Сетевые\\nинтерфейсы", language_source)
        self.assertIn("Информация\\nоб ADGuard", language_source)


if __name__ == "__main__":
    unittest.main()
