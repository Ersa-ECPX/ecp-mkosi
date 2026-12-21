import re
import shutil
import tempfile
import unittest
from pathlib import Path

from charon import ecp
from charon.device import ROOT
from charon.registry import CharonError


class PlatformDefaults(unittest.TestCase):
    def project(self, text=None):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(root, ignore_errors=True))
        (root / "ecp.toml").write_text(text if text is not None else (ROOT / "ecp.toml").read_text())
        return root

    def test_the_real_file_is_valid_and_its_foundation_keys_exist_in_foundation(self):
        settings = ecp.load(ROOT)
        self.assertRegex(settings.get("release.version"), r"^\d")
        self.assertTrue(settings.foundation)

    def test_it_becomes_mkosi_settings_and_foundations_image_defaults(self):
        settings = ecp.load(ROOT)
        fragment = ecp.mkosi_fragment(settings)
        for line in (f"Distribution={settings.get('distribution.name')}", f"ImageId={settings.get('platform.id')}",
                     f"MinimumVersion={settings.get('build.mkosi_version')}", f"Locale={settings.get('locale.language')}"):
            self.assertIn(line, fragment)
        defaults = ecp.foundation_defaults(settings)
        self.assertIn("ota.ring=stable\n", defaults)
        self.assertIn("ota.auto_check=true\n", defaults)     # booleans the way foundation's files spell them

    def test_a_missing_or_mistyped_value_names_the_key(self):
        text = (ROOT / "ecp.toml").read_text()
        with self.assertRaisesRegex(CharonError, "build.min_free_gib"):
            ecp.load(self.project(text.replace("min_free_gib = 15", 'min_free_gib = "lots"')))
        with self.assertRaisesRegex(CharonError, "release.version"):
            ecp.load(self.project(re.sub(r'(?m)^version = "[^"]*"', 'version = "not a version"', text, count=1)))
        with self.assertRaisesRegex(CharonError, "distribution.release"):
            ecp.load(self.project(text.replace('release = "tumbleweed"', "", 1)))

    def test_a_foundation_key_foundation_does_not_have_is_refused(self):
        if ecp.foundation_schema(ROOT) is None:
            self.skipTest("no foundation checkout")
        root = self.project((ROOT / "ecp.toml").read_text() + '"ota.rign" = "stable"\n')
        (root / "foundation").symlink_to(ROOT / "foundation")
        with self.assertRaisesRegex(CharonError, "ota.rign"):
            ecp.load(root)
        root = self.project((ROOT / "ecp.toml").read_text().replace('"ota.ring" = "stable"', '"ota.ring" = 3'))
        (root / "foundation").symlink_to(ROOT / "foundation")
        with self.assertRaisesRegex(CharonError, "ota.ring must be string"):
            ecp.load(root)

    def test_no_file_is_an_error_that_says_what_it_holds(self):
        with self.assertRaisesRegex(CharonError, "release"):
            ecp.load(Path(tempfile.mkdtemp()))


if __name__ == "__main__":
    unittest.main()
