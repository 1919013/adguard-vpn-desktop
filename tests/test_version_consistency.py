"""Keep the wrapper version consistent across source, changelog and READMEs."""
from pathlib import Path
import unittest

ROOT = Path(__file__).parents[1]


def app_version():
    for line in (ROOT / "config.py").read_text(encoding="utf-8").splitlines():
        if line.startswith("APP_VERSION = "):
            return line.split('"')[1]
    raise AssertionError("APP_VERSION is missing")


class VersionConsistencyTests(unittest.TestCase):
    def test_application_version_matches_debian_changelog(self):
        version = app_version()
        first = next(
            line for line in (ROOT / "debian/changelog").read_text(encoding="utf-8").splitlines()
            if line.startswith("adguard-vpn-desktop (")
        )
        self.assertEqual(first.split("(", 1)[1].split(")", 1)[0], version)

    def test_readmes_identify_current_development_version(self):
        version = app_version()
        for name in ("README.md", "README.ru.md"):
            with self.subTest(readme=name):
                headings = [line for line in (ROOT / name).read_text(encoding="utf-8").splitlines() if line.startswith("## ")]
                self.assertTrue(any(line.endswith(version) for line in headings), f"{name} does not identify {version}")


if __name__ == "__main__":
    unittest.main()
