"""Tests for the public DNS provider catalogue."""
import unittest

from services.dns_catalog import PROVIDERS, mode_ids, provider_ids, resolve, validate_custom


class DNSCatalogTests(unittest.TestCase):
    def test_all_catalogue_modes_have_valid_family_addresses(self):
        for provider in provider_ids():
            for mode in mode_ids(provider):
                with self.subTest(provider=provider, mode=mode):
                    addresses = resolve(provider, mode)
                    self.assertTrue(addresses["ipv4"])
                    self.assertTrue(addresses["ipv6"])

    def test_expected_plain_dns_providers_are_available(self):
        labels = {item["label"] for item in PROVIDERS.values()}
        self.assertEqual(labels, {
            "AdGuard DNS", "Google Public DNS", "Cloudflare", "Quad9", "OpenDNS",
        })

    def test_encrypted_only_mullvad_endpoints_are_not_advertised_as_plain_dns(self):
        self.assertNotIn("mullvad", provider_ids())

    def test_adguard_modes(self):
        self.assertEqual(
            resolve("adguard", "default")["ipv4"],
            ("94.140.14.14", "94.140.15.15"),
        )
        self.assertEqual(
            resolve("adguard", "family")["ipv4"],
            ("94.140.14.15", "94.140.15.16"),
        )

    def test_custom_addresses_are_normalized(self):
        self.assertEqual(
            validate_custom("8.8.8.8, 8.8.4.4", "2001:4860:4860::8888"),
            {
                "ipv4": ("8.8.8.8", "8.8.4.4"),
                "ipv6": ("2001:4860:4860::8888",),
            },
        )

    def test_custom_address_family_mismatch_is_rejected(self):
        with self.assertRaises(ValueError):
            validate_custom("2001:db8::1", "")
        with self.assertRaises(ValueError):
            validate_custom("8.8.8.8", "1.1.1.1")

    def test_empty_custom_addresses_are_rejected(self):
        with self.assertRaises(ValueError):
            validate_custom("", "")

    def test_unknown_provider_or_mode_is_rejected(self):
        with self.assertRaises(ValueError):
            resolve("unknown", "standard")
        with self.assertRaises(ValueError):
            resolve("google", "family")


if __name__ == "__main__":
    unittest.main()
