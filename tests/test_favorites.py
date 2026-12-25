"""Tests for persistent favorite VPN servers."""
import json
import tempfile
import unittest
from pathlib import Path

from services.favorites import FavoriteServers, favorite_key, favorite_display_label


SAMPLE = {
    "iso": "LV", "country": "Latvia", "city": "Riga",
    "ping": 42, "label": "Riga, Latvia — 42 мс",
}


class FavoriteServersTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "config" / "favorites.json"
        self.store = FavoriteServers(self.path)

    def test_saved_favorite_remains_visible_and_is_labeled_when_absent_from_live_list(self):
        item = self.store.load()  # empty storage is safe
        label = favorite_display_label(
            {**SAMPLE, "key": favorite_key(SAMPLE)},
            [], has_live_list=True,
        )
        self.assertIn("отсутствует в последнем списке CLI", label)
        cached_label = favorite_display_label(
            {**SAMPLE, "key": favorite_key(SAMPLE)},
            [], has_live_list=False,
        )
        self.assertNotIn("отсутствует", cached_label)

    def test_add_and_load_persist_across_store_instances(self):
        self.assertTrue(self.store.add(SAMPLE))
        self.assertEqual(FavoriteServers(self.path).load()[0]["city"], "Riga")
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)

    def test_duplicate_add_is_idempotent(self):
        self.assertTrue(self.store.add(SAMPLE))
        self.assertTrue(self.store.add(dict(SAMPLE, ping=15, label="Riga refreshed")))
        self.assertEqual(len(self.store.load()), 1)

    def test_remove_does_not_affect_other_favorites(self):
        other = dict(SAMPLE, iso="EE", country="Estonia", city="Tallinn")
        self.store.add(SAMPLE)
        self.store.add(other)
        self.assertTrue(self.store.remove(SAMPLE))
        self.assertEqual([item["city"] for item in self.store.load()], ["Tallinn"])

    def test_stable_key_ignores_ping_and_display_label(self):
        self.assertEqual(favorite_key(SAMPLE), favorite_key(dict(SAMPLE, ping=5, label="other")))

    def test_corrupt_storage_is_ignored_without_overwriting_until_save(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text("{broken", encoding="utf-8")
        self.assertEqual(self.store.load(), [])
        self.assertEqual(self.path.read_text(encoding="utf-8"), "{broken")

    def test_invalid_records_are_ignored_and_duplicates_deduplicated(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text(json.dumps({
            "version": 1,
            "favorites": [SAMPLE, SAMPLE, {"city": "missing country"}],
        }), encoding="utf-8")
        self.assertEqual(len(self.store.load()), 1)


if __name__ == "__main__":
    unittest.main()
