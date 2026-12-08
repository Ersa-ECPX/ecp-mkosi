import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from charon.wiki import render_devices, render_ports, write_ports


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

    def test_template_port_page_preserves_sources_and_notes_without_claiming_support(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            folder = root / "devices" / "sample"
            folder.mkdir(parents=True)
            (folder / "device.toml").write_text(
                'name = "Sample"\nstatus = "template"\narch = "arm64"\n'
                '[boot]\nmethod = "u-boot"\n[layout]\nkind = "gpt-repart"\nmode = "ab"\n'
                '[delivery]\nmethod = "disk-image"\n[validated]\nboot = false\nrecovery = false\n'
                '[sources]\nkernel = { url = "https://example.com/linux", ref = "v6.6", commit = "abc123" }\n',
                encoding="utf-8")
            (folder / "NOTES.md").write_text("# Scratch title\n\n## Evidence\n\nBoot log pending.\n", encoding="utf-8")
            page = render_ports(root)["docs/ports/sample.md"]
            self.assertIn("**Build availability:** blocked", page)
            self.assertIn("`scripts/charon plan sample` currently fails intentionally", page)
            self.assertIn("No deployment procedure is available", page)
            self.assertIn("OTA, boot selection and fallback remain unverified", page)
            self.assertIn("[kernel](https://example.com/linux)", page)
            self.assertIn("`abc123`", page)
            self.assertIn("## Investigation notes\n\n### Evidence", page)
            self.assertNotIn("# Scratch title", page)
            paths = write_ports(root)
            self.assertEqual(paths, [root / "docs/ports/sample.md"])
            self.assertEqual(paths[0].read_text(), page)


if __name__ == "__main__":
    unittest.main()
