import unittest

from charon import bundle


class KernelImageFormat(unittest.TestCase):
    def header(self, size, magic=b"ARMd"):
        head = bytearray(64)
        head[16:24] = size.to_bytes(8, "little")
        head[56:60] = magic
        return bytes(head)

    def test_the_arm64_image_size_is_read_from_its_header(self):
        self.assertEqual(bundle.kernel_memory("arm64-image", self.header(30 << 20)), 30 << 20)

    def test_a_kernel_that_is_not_that_format_is_refused(self):
        with self.assertRaises(SystemExit):
            bundle.kernel_memory("arm64-image", self.header(30 << 20, magic=b"XXXX"))
        with self.assertRaises(SystemExit):
            bundle.kernel_memory("arm64-image", self.header(0))

    def test_the_device_must_name_a_known_format(self):
        for name in (None, "", "x86-bzimage"):
            with self.subTest(name=name), self.assertRaises(SystemExit):
                bundle.kernel_memory(name, self.header(1 << 20))


if __name__ == "__main__":
    unittest.main()
