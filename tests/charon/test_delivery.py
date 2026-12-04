import tempfile
import unittest
import io
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from charon.bundle import write_sparse
from charon.device import Device
from charon.providers import load


class Delivery(unittest.TestCase):
    def test_providers(self):
        load()
        self.assertEqual(type(Device("pc-x86-64").provider("initrd")).__name__, "Systemd")
        self.assertEqual(type(Device("xiaomi-rosy").provider("initrd")).__name__, "FirstStage")
        self.assertEqual(type(Device("pc-x86-64").provider("delivery")).__name__, "DiskImage")
        self.assertEqual(type(Device("xiaomi-rosy").provider("delivery")).__name__, "FastbootBundle")

    def test_payload_names_come_from_the_device(self):
        from charon.registry import CharonError
        load()
        names = Device("pc-x86-64").provider("delivery").payload(Device("pc-x86-64"), "1.2.3")
        self.assertEqual((names.archive, names.feed, names.root), ("ecp_1.2.3-pc-x86-64.tar.zst", "latest-x86_64.json", "ecp_1.2.3.root-x86-64.raw"))
        with self.assertRaises(CharonError):
            Device("xiaomi-rosy").provider("delivery").payload(Device("xiaomi-rosy"), "1.2.3")

    def test_delivery_dispatches_to_bundle(self):
        load()
        with patch("charon.bundle.main") as bundle:
            Device("xiaomi-rosy").provider("delivery").bundle(Device("xiaomi-rosy"), Path("/tmp/example"), True)
        self.assertEqual(bundle.call_args.args[0], ["xiaomi-rosy", "--output", "/tmp/example", "--debug"])

    def test_systemd_cmdline_uses_manifest_partition_names(self):
        load()
        dev = Device("xiaomi-rosy")
        from charon.registry import registry
        line = registry.get("initrd", "systemd").cmdline(dev, "hash", None, None)
        self.assertIn("systemd.verity_root_data=/dev/disk/by-partlabel/system", line)

    def test_disk_delivery_selects_whole_image(self):
        load()
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp) / "out" / "sample" / "image"
            directory.mkdir(parents=True)
            (directory / "image_1.raw").touch()
            (directory / "image_1.root-arch.raw").touch()
            dev = type("Sample", (), {"root": Path(tmp), "codename": "sample", "output_dir": lambda self, kind: Path(tmp) / "out" / "sample" / kind})()
            output = io.StringIO()
            with redirect_stdout(output):
                Device("pc-x86-64").provider("delivery").deliver(dev)
            self.assertIn("image_1.raw", output.getvalue())
            self.assertNotIn("image_1.root-arch.raw", output.getvalue())

    def test_sparse_writer_keeps_first_block_and_skips_hole(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw, sparse = Path(tmp) / "raw", Path(tmp) / "sparse"
            with raw.open("wb") as f:
                f.write(b"A" * 4096)
                f.seek(2 * 1024 * 1024)
                f.write(b"B" * 4096)
            write_sparse(raw, sparse)
            data = sparse.read_bytes()
            self.assertEqual(int.from_bytes(data[:4], "little"), 0xED26FF3A)
            self.assertIn((0xCAC3).to_bytes(2, "little"), data)
            self.assertLess(len(data), raw.stat().st_size)


if __name__ == "__main__":
    unittest.main()
