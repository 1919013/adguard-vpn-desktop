import subprocess
import unittest
from unittest.mock import patch

from core.commands import run_cli
from core.connection_fallback import should_offer_automatic_fallback


class RunCliTimeoutTests(unittest.TestCase):
    @patch("core.commands.subprocess.run")
    def test_timeout_preserves_partial_location_error(self, run):
        run.side_effect = subprocess.TimeoutExpired(
            cmd=["adguardvpn-cli", "connect", "-l", "Tallinn"],
            timeout=90,
            output=b"Unable to fetch locations. Backend error: Timed out",
        )

        code, output = run_cli(["connect", "-l", "Tallinn"], timeout=90)

        self.assertEqual(code, 124)
        self.assertIn("Unable to fetch locations", output)
        self.assertIn("превышено время ожидания", output)
        self.assertTrue(should_offer_automatic_fallback("Tallinn", code, output))

    @patch("core.commands.subprocess.run")
    def test_timeout_decodes_text_partial_output(self, run):
        run.side_effect = subprocess.TimeoutExpired(
            cmd=["adguardvpn-cli", "status"],
            timeout=10,
            output="CLI diagnostic before timeout",
        )

        code, output = run_cli(["status"], timeout=10)

        self.assertEqual(code, 124)
        self.assertIn("CLI diagnostic before timeout", output)

    @patch("core.commands.subprocess.run")
    def test_timeout_without_partial_output_returns_clear_message(self, run):
        run.side_effect = subprocess.TimeoutExpired(
            cmd=["adguardvpn-cli", "status"], timeout=10
        )

        code, output = run_cli(["status"], timeout=10)

        self.assertEqual(code, 124)
        self.assertIn("превышено время ожидания", output)
        self.assertNotIn("Unable to fetch locations", output)


if __name__ == "__main__":
    unittest.main()
