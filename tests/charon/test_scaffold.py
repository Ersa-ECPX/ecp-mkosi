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

    def source_device(self, extra=""):
        src = self.tmp / "devices" / "base"
        (src / "mkosi.sandbox").mkdir(parents=True)
        (src / "mkosi.sandbox" / "keep").write_text("x")
        (src / "NOTES.md").write_text("notes of the base device")
        (src / "packages.toml").write_text("schema = 1\n")
        (src / "device.toml").write_text('schema = 1\nname = "Base"\ncodename = "base"\nstatus = "boots"\narch = "x86-64"\n'
                                         '# builds this device\ndefault_for_arch = true\n\n[build]\nrpm_arch = "x86_64"\n\n'
                                         '[validated]\nboot = true\ndisplay = true\n' + extra)
        return src

    def test_like_copies_a_working_device_under_a_new_identity(self):
        self.source_device()
        dst = scaffold.scaffold("mine", name="Mine", like="base")
        text = (dst / "device.toml").read_text()
        self.assertIn('codename = "mine"', text)
        self.assertIn('name = "Mine"', text)
        self.assertIn('status = "planned"', text)          # never the source's claim
        self.assertNotIn("default_for_arch", text)         # only one device is the default of an architecture
        self.assertNotIn("builds this device", text)
        self.assertNotIn("true", text.split("[validated]")[1])   # none of the hardware checks carry over
        self.assertIn('rpm_arch = "x86_64"', text)
        self.assertTrue((dst / "mkosi.sandbox" / "keep").is_file())
        self.assertFalse((dst / "NOTES.md").exists())
        self.assertIn('codename = "base"', (self.tmp / "devices" / "base" / "device.toml").read_text())   # the source is untouched

    def test_like_refuses_an_unknown_device_and_an_existing_one(self):
        self.source_device()
        with self.assertRaisesRegex(CharonError, "no such device"):
            scaffold.scaffold("mine", like="nope")
        with self.assertRaisesRegex(CharonError, "no such device"):
            scaffold.scaffold("mine", like="_template")
        scaffold.scaffold("mine", like="base")
        with self.assertRaisesRegex(CharonError, "exists"):
            scaffold.scaffold("mine", like="base")

    def test_the_architecture_fills_in_the_rpm_architecture_and_platform(self):
        known = self.tmp / "devices" / "known"
        known.mkdir()
        (known / "device.toml").write_text('arch = "riscv"\n[build]\nrpm_arch = "riscv64"\ncontainer_platform = "linux/riscv64"\n')
        text = (scaffold.scaffold("acme-r", arch="riscv") / "device.toml").read_text()
        self.assertIn('rpm_arch = "riscv64"', text)
        self.assertIn('container_platform = "linux/riscv64"', text)

    def test_the_container_platform_is_learned_from_existing_devices(self):
        known = self.tmp / "devices" / "known"
        known.mkdir()
        (known / "device.toml").write_text('[build]\nrpm_arch = "riscv64"\ncontainer_platform = "linux/riscv64"\n')
        self.assertEqual(scaffold.known_platforms(), {"riscv64": "linux/riscv64"})
        text = (scaffold.scaffold("acme-riscv", rpm_arch="riscv64") / "device.toml").read_text()
        self.assertIn('container_platform = "linux/riscv64"', text)
        # an architecture no device uses yet is left for the author to fill in, not guessed
        text = (scaffold.scaffold("acme-other", rpm_arch="s390x") / "device.toml").read_text()
        self.assertIn('container_platform = ""', text)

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
        r, said = self.run_guided(["Bad_Name", "acme-one", "", "Acme One", "arm64", "mobile", "nope", "lk2nd", "android-partitions",
                                  "", "fastboot-bundle", "", "qcom", "aarch64"])
        self.assertEqual((r["codename"], r["boot"], r["kernel_source"], r["platforms"], r["rpm_arch"]),
                         ("acme-one", "lk2nd", "mainline", ["qcom"], "aarch64"))
        self.assertTrue(any("choose from" in s for s in said))

    def test_a_copy_of_a_working_device_asks_only_for_the_name(self):
        r, _ = self.run_guided(["acme-pc", "pc-x86-64", "Acme PC"])
        self.assertEqual(r, {"codename": "acme-pc", "name": "Acme PC", "like": "pc-x86-64"})

    def test_unknown_provider_is_refused(self):
        with self.assertRaises(CharonError):
            scaffold.scaffold("acme-two", boot="nope")
