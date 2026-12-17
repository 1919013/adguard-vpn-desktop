"""Structural tests for required GTK notebook tabs and purpose descriptions."""
import ast
import unittest
from pathlib import Path


SOURCE = Path(__file__).parents[1] / "ui" / "tabs.py"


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

    def test_all_nine_tabs_have_titles_and_purpose_text_in_both_languages(self):
        entries = self.registry()
        self.assertEqual(len(entries), 9)
        for entry in entries:
            with self.subTest(tab=ast.literal_eval(entry.elts[0])):
                self.assertEqual(len(entry.elts), 6)
                for index in range(4):
                    self.assertIsInstance(entry.elts[index], ast.Constant)
                    self.assertTrue(str(entry.elts[index].value).strip())
                self.assertIsInstance(entry.elts[4], ast.Name)
                self.assertIsInstance(entry.elts[5], ast.Constant)
                self.assertIsInstance(entry.elts[5].value, bool)

    def test_language_tab_is_part_of_the_required_registry(self):
        names = [entry.elts[0].value for entry in self.registry()]
        self.assertIn("Язык", names)

    def test_long_tab_labels_have_explicit_line_breaks(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertIn("Программа\\nAdGuard", source)
        self.assertIn("Сетевые\\nинтерфейсы", source)
        self.assertIn("Информация\\nоб ADGuard", source)


if __name__ == "__main__":
    unittest.main()
