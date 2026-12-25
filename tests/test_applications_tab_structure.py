"""Regression tests for stale widget references in the Applications tab."""
from pathlib import Path
import ast
import unittest


ROOT = Path(__file__).parents[1]
SOURCE = ROOT / "modules" / "applications.py"


class ApplicationsTabStructureTests(unittest.TestCase):
    def test_removed_route_script_button_is_not_referenced(self):
        source = SOURCE.read_text(encoding="utf-8")
        tree = ast.parse(source)

        # The old standalone button was intentionally replaced by the
        # one-click SCRIPT preparation workflow. A dangling signal hookup
        # prevents the entire main window from being constructed.
        names = {
            node.id for node in ast.walk(tree)
            if isinstance(node, ast.Name)
        }
        self.assertNotIn("create_route_script_button", names)
        self.assertNotIn("create_route_script_clicked", names)

    def test_current_routing_controls_are_defined_and_connected(self):
        source = SOURCE.read_text(encoding="utf-8")
        tree = ast.parse(source)
        builder = next(
            node for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name == "build_applications_tab"
        )
        assigned_names = {
            target.id
            for node in ast.walk(builder)
            if isinstance(node, (ast.Assign, ast.AnnAssign, ast.NamedExpr))
            for target in (
                node.targets if isinstance(node, ast.Assign)
                else [node.target]
            )
            if isinstance(target, ast.Name)
        }
        connected = {
            node.func.value.id
            for node in ast.walk(builder)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "connect"
            and isinstance(node.func.value, ast.Name)
        }
        self.assertIn("routing_script", assigned_names)
        self.assertIn("routing_script", connected)
        self.assertTrue(connected.issubset(assigned_names))


if __name__ == "__main__":
    unittest.main()
