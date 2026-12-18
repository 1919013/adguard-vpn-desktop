"""Tests for persisted per-user application preferences."""
import json
import os
import tempfile
import unittest
from pathlib import Path

from services.app_settings import DEFAULT_SETTINGS, load_settings, save_settings


class AppSettingsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "config" / "settings.json"

    def test_missing_file_returns_defaults(self):
        self.assertEqual(load_settings(self.path), DEFAULT_SETTINGS)

    def test_save_and_load_round_trip(self):
        values = dict(DEFAULT_SETTINGS)
        values["refresh_status_on_startup"] = False
        values["language"] = "en"
        save_settings(values, self.path)
        self.assertEqual(load_settings(self.path), values)
        self.assertEqual(os.stat(self.path).st_mode & 0o777, 0o600)
        self.assertEqual(os.stat(self.path.parent).st_mode & 0o777, 0o700)

    def test_invalid_or_partial_file_uses_safe_defaults(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text('{"refresh_status_on_startup": "yes"}', encoding="utf-8")
        self.assertEqual(load_settings(self.path), DEFAULT_SETTINGS)

    def test_partial_valid_file_is_completed_with_defaults(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text(json.dumps({"keep_location_cache": False}), encoding="utf-8")
        expected = dict(DEFAULT_SETTINGS)
        expected["keep_location_cache"] = False
        self.assertEqual(load_settings(self.path), expected)

    def test_save_rejects_unknown_keys_and_invalid_values(self):
        with self.assertRaises(ValueError):
            save_settings({"unexpected": True}, self.path)
        with self.assertRaises(ValueError):
            save_settings({**DEFAULT_SETTINGS, "keep_location_cache": "true"}, self.path)
        with self.assertRaises(ValueError):
            save_settings({**DEFAULT_SETTINGS, "language": ["en"]}, self.path)

    def test_language_preference_is_persisted(self):
        values = dict(DEFAULT_SETTINGS)
        values["language"] = "en"
        save_settings(values, self.path)
        self.assertEqual(load_settings(self.path)["language"], "en")


if __name__ == "__main__":
    unittest.main()
