import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from charon.device import Device
from charon.gpt import layouts, parse_size, verity_bytes
from charon.registry import CharonError
from charon.render import render


def model(*parts, layout="system"):
    return {"storage": {"gpt": {layout: list(parts)}}}


ESP = {"name": "esp", "type": "esp", "label": "ESP", "format": "vfat", "size": "1G"}


class Gpt(unittest.TestCase):
    def test_sizes(self):
        self.assertEqual(parse_size("96M", "x"), 96 << 20)
        self.assertEqual(parse_size(4096, "x"), 4096)
        for bad in ("1.5G", "G", "-1", True, [1]):
            with self.assertRaises(CharonError):
                parse_size(bad, "x")

    def test_pc_model_renders_repart_definitions(self):
        files = render(Device("pc-x86-64"))
        roots = {k: v for k, v in files.items() if k.startswith("mkosi.repart.system/") and "Label=ecp-root-" in v}
        self.assertEqual(len(roots), 2)
        self.assertTrue(all("SizeMinBytes=8G" in v and "SizeMaxBytes=8G" in v for v in roots.values()))
        self.assertIn("RepartDirectories=%C/../mkosi.repart.root", files["mkosi.conf.d/30-repart-root.conf"])
        self.assertIn("Profiles=!installer", files["mkosi.conf.d/20-repart.conf"])

    def test_minimize_and_fixed_size(self):
        parts = layouts(model(ESP, {"name": "r", "type": "root", "label": "r", "minimize": True}), "x")["system"]
        self.assertEqual((parts[0]["min_bytes"], parts[0]["max_bytes"]), (1 << 30, 1 << 30))
        self.assertEqual((parts[1]["min_bytes"], parts[1]["max_bytes"]), (None, None))

    def test_mistakes_are_named(self):
        cases = [(model(dict(ESP, colour="red")), "unknown key"),
                 (model(dict(ESP, size="1G", min="1G")), "do not combine"),
                 (model(dict(ESP, size="2G", max="1G")), "do not combine"),
                 ({"storage": {"gpt": {"system": [{k: v for k, v in ESP.items() if k != "size"} | {"min": "2G", "max": "1G"}]}}}, "min is larger than max"),
                 (model(ESP, dict(ESP, name="other")), "unique"),
                 (model(dict(ESP, verity="data")), "needs a data and a hash"),
                 (model(dict(ESP, format="ntfs")), "format must be"),
                 ({"storage": {"gpt": {"installer": [ESP]}}}, "storage.gpt.system is required")]
        for data, message in cases:
            with self.subTest(message=message), self.assertRaisesRegex(CharonError, message):
                layouts(data, "x")

    def test_verity_area(self):
        self.assertEqual(verity_bytes(8 << 30) // (1 << 20), 64)  # 8 GiB of data needs about 64 MiB of hashes, so 96 MiB is enough


if __name__ == "__main__":
    unittest.main()
