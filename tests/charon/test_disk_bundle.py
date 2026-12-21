import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from charon import disk_bundle


class Bundle(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, ignore_errors=True))

    def test_the_newest_disk_image_is_chosen_and_payload_files_are_skipped(self):
        image = self.tmp / "out" / "acme" / "image"
        image.mkdir(parents=True)
        for name in ("ecp_1.0.0.raw", "ecp_1.0.1.raw", "ecp_1.0.2.root-x86-64.raw", "ecp_1.0.2.verity.raw"):
            (image / name).write_bytes(b"")
        with patch.object(disk_bundle, "ROOT", self.tmp):
            self.assertEqual(disk_bundle.latest_image("acme").name, "ecp_1.0.1.raw")

    def test_no_image_is_an_error_that_says_to_build_one(self):
        with patch.object(disk_bundle, "ROOT", self.tmp), self.assertRaises(SystemExit):
            disk_bundle.latest_image("acme")

    def test_a_partition_is_split_into_windows_below_the_download_limit(self):
        raw = self.tmp / "part.raw"
        raw.write_bytes(b"\x01" * 4096 * 10)
        out = self.tmp / "out"
        out.mkdir()
        files = disk_bundle.sparse_partition_images(raw, out, "rootfs", window_bytes=4096 * 4)
        self.assertEqual([f.name for f in files], ["rootfs-00.img", "rootfs-01.img", "rootfs-02.img"])
        self.assertTrue(all(f.stat().st_size > 0 for f in files))

    def test_a_partition_that_fits_in_one_window_keeps_a_plain_name(self):
        raw = self.tmp / "part.raw"
        raw.write_bytes(b"\x01" * 4096 * 2)
        files = disk_bundle.sparse_partition_images(raw, self.tmp, "boot", window_bytes=4096 * 4)
        self.assertEqual([f.name for f in files], ["boot.img"])


if __name__ == "__main__":
    unittest.main()
