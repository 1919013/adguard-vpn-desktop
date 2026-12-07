"""Tests for the last-known-good location cache."""
import json

from services.location_cache import LocationCache


SAMPLE = [{
    "iso": "LV", "country": "Latvia", "city": "Riga",
    "ping": 42, "label": "Riga, Latvia — 42 мс",
}]


def test_round_trip_and_private_permissions(tmp_path):
    cache = LocationCache(tmp_path / "state" / "locations.json")
    assert cache.save(SAMPLE)
    assert cache.load() == SAMPLE
    assert cache.path.stat().st_mode & 0o777 == 0o600


def test_empty_or_invalid_refresh_does_not_replace_good_cache(tmp_path):
    cache = LocationCache(tmp_path / "locations.json")
    assert cache.save(SAMPLE)
    assert not cache.save([])
    assert not cache.save([{"city": "Riga"}])
    assert cache.load() == SAMPLE


def test_unknown_version_and_corrupt_json_are_ignored(tmp_path):
    path = tmp_path / "locations.json"
    path.write_text(json.dumps({"version": 99, "locations": SAMPLE}))
    assert LocationCache(path).load() == []
    path.write_text("{broken")
    assert LocationCache(path).load() == []


def test_rejects_negative_ping_and_boolean_ping(tmp_path):
    cache = LocationCache(tmp_path / "locations.json")
    assert not cache.save([dict(SAMPLE[0], ping=-1)])
    assert not cache.save([dict(SAMPLE[0], ping=True)])
