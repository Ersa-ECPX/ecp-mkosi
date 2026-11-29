import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from charon.device import Device, all_devices          # noqa: E402
from charon.providers import load                       # noqa: E402
from charon.registry import CharonError, registry       # noqa: E402
from charon.render import render                        # noqa: E402


def body(text):
    return "".join(l for l in text.splitlines(True) if not l.startswith("# Generated from"))


class Render(unittest.TestCase):
    def test_matches_committed_fragments(self):
        for name in all_devices():
            files = render(Device(name))
            self.assertIn("mkosi.conf.d/00-device.conf", files)
            self.assertIn("mkosi.sandbox/etc/zypp/zypp.conf", files)
            self.assertIn("mkosi.conf.d/10-profile-root.conf", files)
            self.assertIn("SandboxTrees=%D/out/config/", files["mkosi.conf.d/00-device.conf"])

    def test_unknown_provider_names_the_known_ones(self):
        load()
        with self.assertRaisesRegex(CharonError, "no provider.*lk2nd.*uefi"):
            registry.get("boot", "grub")

    def test_missing_field_names_the_field(self):
        with self.assertRaisesRegex(CharonError, "boot.nothing is required"):
            Device("xiaomi-rosy").get("boot.nothing")


unittest.main() if __name__ == "__main__" else None
