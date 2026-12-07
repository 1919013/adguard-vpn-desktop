"""Unit tests for the last-known-good location cache."""
import json
import tempfile
import unittest
from pathlib import Path

from services.location_cache import LocationCache


SAMPLE = [{
    "iso": "LV", "country": "Latvia", "city": "Riga",
    "ping": 42, "label": "Riga, Latvia — 42 мс",
}]


class LocationCacheTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempdir.cleanup)
        self.path = Path(self.tempdir.name) / "state" / "locations.json"
        self.cache = LocationCache(self.path)

    def test_round_trip_and_private_permissions(self):
        self.assertTrue(self.cache.save(SAMPLE))
        self.assertEqual(self.cache.load(), SAMPLE)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)

    def test_empty_or_invalid_refresh_does_not_replace_good_cache(self):
        self.assertTrue(self.cache.save(SAMPLE))
        self.assertFalse(self.cache.save([]))
        self.assertFalse(self.cache.save([{"city": "Riga"}]))
        self.assertEqual(self.cache.load(), SAMPLE)

    def test_unknown_version_and_corrupt_json_are_ignored(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text(json.dumps({"version": 99, "locations": SAMPLE}))
        self.assertEqual(self.cache.load(), [])
        self.path.write_text("{broken")
        self.assertEqual(self.cache.load(), [])

    def test_rejects_negative_ping_and_boolean_ping(self):
        self.assertFalse(self.cache.save([dict(SAMPLE[0], ping=-1)]))
        self.assertFalse(self.cache.save([dict(SAMPLE[0], ping=True)]))


if __name__ == "__main__":
    unittest.main()
