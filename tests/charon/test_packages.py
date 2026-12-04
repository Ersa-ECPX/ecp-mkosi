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
            (root / "devices" / "sample" / "device.toml").write_text('arch = "arch"\n[boot]\nmethod = "boot"\n[security]\ntpm = "none"\n[software]\nvariant = "variant"\n')
            for rel in ("software/common", "software/arch", "software/boot/boot", "software/variant", "devices/sample"):
                path = root / rel
                path.mkdir(parents=True, exist_ok=True)
                path.joinpath("packages.toml").write_text('schema = 1\n')
            duplicate = 'schema = 1\n[[group]]\nname = "sample"\nsource = "tumbleweed"\nwhy = "sample"\npackages = ["same"]\n'
            (root / "software/common/packages.toml").write_text(duplicate)
            (root / "software/arch/packages.toml").write_text(duplicate)
            with self.assertRaisesRegex(CharonError, "same is listed in both common and arch"):
                render(Device("sample", root))

    def test_boot_method_and_tpm_select_layers(self):
        from charon.packages import layers
        pc, phone = Device("pc-x86-64"), Device("xiaomi-rosy")
        self.assertIn("software/boot/uefi", layers(pc))
        self.assertIn("software/tpm/tpm2", layers(pc))
        self.assertIn("software/boot/lk2nd", layers(phone))
        self.assertFalse([x for x in layers(phone) if x.startswith("software/tpm/")])

    def test_boot_counter_comes_from_device_toml(self):
        from charon.render import render as render_device
        files = render_device(Device("pc-x86-64"))
        self.assertEqual(files["mkosi.extra/etc/kernel/tries"], f"{Device('pc-x86-64').get('boot.tries')}\n")
        self.assertNotIn("mkosi.extra/etc/kernel/tries", render_device(Device("xiaomi-rosy")))


if __name__ == "__main__":
    unittest.main()
