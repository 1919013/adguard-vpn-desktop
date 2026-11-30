import unittest

from core.connection_fallback import should_offer_automatic_fallback


class ConnectionFallbackTests(unittest.TestCase):
    def test_offers_fallback_for_selected_city_when_cli_cannot_fetch_locations(self):
        self.assertTrue(should_offer_automatic_fallback(
            "Tallinn", 1,
            "Unable to fetch locations. Backend error: Timed out. Timed out",
        ))

    def test_does_not_offer_fallback_for_success(self):
        self.assertFalse(should_offer_automatic_fallback(
            "Tallinn", 0, "Successfully Connected to TALLINN"
        ))

    def test_does_not_offer_fallback_for_other_errors(self):
        self.assertFalse(should_offer_automatic_fallback(
            "Tallinn", 1, "Authentication failed"
        ))

    def test_does_not_offer_fallback_for_automatic_selection(self):
        self.assertFalse(should_offer_automatic_fallback(
            None, 1, "Unable to fetch locations"
        ))


if __name__ == "__main__":
    unittest.main()
