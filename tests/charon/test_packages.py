import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from charon.device import Device, all_devices
from charon.packages import render
from charon.providers import load
from charon.registry import CharonError, registry


def body(text):
    lines = text.splitlines(True)
    return "".join(lines[1:]) if lines and lines[0].startswith("# Generated from ") else text


class Packages(unittest.TestCase):
    def test_every_device_matches_committed_fragments(self):
        for name in all_devices():
            with self.subTest(device=name):
                files = render(Device(name))
                self.assertTrue(files)
                for rel, content in files.items():
                    with self.subTest(fragment=rel):
                        self.assertTrue(rel.endswith("/mkosi.conf.d/10-packages.conf"))
                        self.assertIn("# Generated from", content)

    def test_unknown_source_lists_providers(self):
        load()
        with self.assertRaisesRegex(CharonError, "package source 'missing' has no provider.*ecp.*local.*tumbleweed"):
            registry.get("source", "missing")

    def test_duplicate_across_layers_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "devices" / "sample").mkdir(parents=True)
            (root / "devices" / "sample" / "device.toml").write_text('arch = "arch"\n[software]\nvariant = "variant"\n')
            for rel in ("software/common", "software/arch", "software/variant", "devices/sample"):
                path = root / rel
                path.mkdir(parents=True, exist_ok=True)
                path.joinpath("packages.toml").write_text('schema = 1\n')
            duplicate = 'schema = 1\n[[group]]\nname = "sample"\nsource = "tumbleweed"\nwhy = "sample"\npackages = ["same"]\n'
            (root / "software/common/packages.toml").write_text(duplicate)
            (root / "software/arch/packages.toml").write_text(duplicate)
            with self.assertRaisesRegex(CharonError, "same is listed in both common and arch"):
                render(Device("sample", root))


if __name__ == "__main__":
    unittest.main()
