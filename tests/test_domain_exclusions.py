"""Domain exclusion normalization and CLI command tests."""
import unittest

from services.domain_exclusions import (
    DomainRuleError,
    add_domain_rule,
    normalize_domain_rule,
    remove_domain_rule,
)


class DomainExclusionTests(unittest.TestCase):
    def test_exact_domain_is_normalized(self):
        self.assertEqual(normalize_domain_rule("Example.COM.", "exact"), "example.com")

    def test_idn_domain_zone_uses_punycode(self):
        self.assertEqual(normalize_domain_rule(".рф", "zone"), "*.xn--p1ai")

    def test_zone_wildcard_is_explicit(self):
        self.assertEqual(normalize_domain_rule(".ru", "zone"), "*.ru")

    def test_rejects_url_and_path_input(self):
        for value in ("https://example.com", "example.com/path", "example.com:443", "*.example.com"):
            with self.subTest(value=value), self.assertRaises(DomainRuleError):
                normalize_domain_rule(value, "exact")

    def test_rejects_multiple_trailing_dots(self):
        with self.assertRaises(DomainRuleError):
            normalize_domain_rule("example.com..", "exact")

    def test_exact_domain_rejects_leading_dot(self):
        with self.assertRaises(DomainRuleError):
            normalize_domain_rule(".example.com", "exact")

    def test_add_uses_general_exclusion_list_without_shell(self):
        calls = []
        def runner(args, timeout=0):
            calls.append((args, timeout))
            return 0, "added"
        code, output, pattern = add_domain_rule("example.com", "exact", runner)
        self.assertEqual((code, output, pattern), (0, "added", "example.com"))
        self.assertEqual(calls, [(["site-exclusions", "add", "example.com", "--for-mode", "general"], 12)])

    def test_remove_uses_general_exclusion_list(self):
        calls = []
        def runner(args, timeout=0):
            calls.append(args)
            return 0, "removed"
        remove_domain_rule(".ru", "zone", runner)
        self.assertEqual(calls, [["site-exclusions", "remove", "*.ru", "--for-mode", "general"]])


if __name__ == "__main__":
    unittest.main()
