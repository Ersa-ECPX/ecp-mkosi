import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from charon.wiki import render_devices


class Wiki(unittest.TestCase):
    def test_index_lists_every_device_except_template(self):
        pages = render_devices(ROOT)
        index = pages["devices/index.md"]
        devices = sorted(path.parent.name for path in (ROOT / "devices").glob("*/device.toml")
                         if path.parent.name != "_template")
        self.assertEqual(set(pages) - {"devices/index.md"},
                         {f"devices/{codename}.md" for codename in devices})
        for codename in devices:
            self.assertIn(f"[{codename}]({codename}.md)", index)
        self.assertNotIn("_template", index)

    def test_pages_mention_partition_sizes(self):
        import tomllib

        pages = render_devices(ROOT)
        for path in (ROOT / "devices").glob("*/device.toml"):
            if path.parent.name == "_template":
                continue
            with self.subTest(device=path.parent.name), path.open("rb") as source:
                data = tomllib.load(source)
                page = pages[f"devices/{path.parent.name}.md"]
                storage = data.get("storage", {})
                for group in ("gpt", "partitions", "super"):
                    for key, value in storage.get(group, {}).items():
                        if key.endswith("_bytes") and value:
                            self.assertIn(self._size(value), page)

    @staticmethod
    def _size(value):
        for unit, scale in (("TiB", 1 << 40), ("GiB", 1 << 30), ("MiB", 1 << 20), ("KiB", 1 << 10)):
            if value >= scale:
                amount = value / scale
                return f"{amount:g} {unit}" if value % scale == 0 else f"{amount:.2f} {unit}"
        return f"{value} bytes"

    def test_unvalidated_boot_is_not_described_as_working(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary) / "devices" / "sample"
            folder.mkdir(parents=True)
            (folder / "device.toml").write_text(
                'name = "Sample"\nstatus = "planned"\n[boot]\nmethod = "uefi"\n'
                '[validated]\nboot = false\n', encoding="utf-8")
            page = render_devices(Path(temporary))["devices/sample.md"]
            self.assertIn("| Boot | no — not tested |", page)
            self.assertNotIn("boots successfully", page.lower())
            self.assertNotIn("booted", page.lower())


if __name__ == "__main__":
    unittest.main()
