"""Tests for language selection persistence and validation."""
import os
import tempfile
import unittest
from unittest import mock

from services.app_settings import load_settings, save_settings
from services.language import SUPPORTED_LANGUAGES, current_language, set_language


class LanguageServiceTests(unittest.TestCase):
    def test_only_advertised_languages_are_known(self):
        self.assertIn("ru", SUPPORTED_LANGUAGES)
        self.assertIn("en", SUPPORTED_LANGUAGES)

    def test_language_selection_persists_per_user(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.dict(
            os.environ, {"XDG_CONFIG_HOME": temp}
        ):
            set_language("en")
            self.assertEqual(current_language(), "en")
            self.assertEqual(load_settings()["language"], "en")

    def test_invalid_language_is_rejected_without_overwriting_settings(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.dict(
            os.environ, {"XDG_CONFIG_HOME": temp}
        ):
            before = load_settings()
            with self.assertRaises(ValueError):
                set_language("fr")
            self.assertEqual(load_settings(), before)


if __name__ == "__main__":
    unittest.main()
