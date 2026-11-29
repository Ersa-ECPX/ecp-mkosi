import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from charon import scaffold
from charon.registry import CharonError


class ScaffoldTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "devices").mkdir()
        (self.tmp / "devices" / "_template").mkdir()
        for f in ("device.toml", "packages.toml"):
            (self.tmp / "devices" / "_template" / f).write_text((scaffold.ROOT / "devices" / "_template" / f).read_text())
        p = patch.object(scaffold, "ROOT", self.tmp)
        p.start()
        self.addCleanup(p.stop)

    def test_fills_identity_and_keeps_comments(self):
        dst = scaffold.scaffold("acme-one", name="Acme One", boot="lk2nd")
        text = (dst / "device.toml").read_text()
        self.assertIn('codename = "acme-one"', text)
        self.assertIn('name = "Acme One"', text)
        self.assertRegex(text, r'method = "lk2nd"\s+# ')
        self.assertTrue((dst / "packages.toml").is_file())

    def test_refuses_bad_names_and_existing_devices(self):
        with self.assertRaises(CharonError):
            scaffold.scaffold("Bad_Name")
        scaffold.scaffold("acme-one")
        with self.assertRaises(CharonError):
            scaffold.scaffold("acme-one")


class GuidedTest(unittest.TestCase):
    def run_guided(self, answers):
        it = iter(answers)
        said = []
        return scaffold.guided(ask_fn=lambda _p: next(it), say=said.append), said

    def test_retries_until_the_answer_is_valid(self):
        r, said = self.run_guided(["Bad_Name", "acme-one", "Acme One", "arm64", "mobile", "nope", "lk2nd", "android-partitions",
                                  "", "fastboot-bundle", "", "qcom", "aarch64"])
        self.assertEqual((r["codename"], r["boot"], r["kernel_source"], r["platforms"], r["rpm_arch"]),
                         ("acme-one", "lk2nd", "mainline", ["qcom"], "aarch64"))
        self.assertTrue(any("choose from" in s for s in said))

    def test_unknown_provider_is_refused(self):
        with self.assertRaises(CharonError):
            scaffold.scaffold("acme-two", boot="nope")
