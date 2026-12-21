import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

from charon.kernelconfig import check
from charon.registry import CharonError


class Stub:
    """Just what check() reads of a device."""
    codename = "acme"

    def __init__(self, root, platforms=()):
        self.root, self.dir, self.platforms = root, root / "devices" / "acme", list(platforms)

    def get(self, field, kind=None, default=...):
        return self.platforms


class KernelConfig(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, ignore_errors=True))
        (self.tmp / "software/kernel/common").mkdir(parents=True)
        (self.tmp / "software/kernel/platform/qcom").mkdir(parents=True)
        (self.tmp / "devices/acme").mkdir(parents=True)
        (self.tmp / "software/kernel/common/ecp.config").write_text("CONFIG_EROFS_FS=y\n# CONFIG_DEBUG_INFO is not set\n")
        (self.tmp / "software/kernel/platform/qcom/platform.config").write_text("CONFIG_ARCH_QCOM=y\n")

    def config(self, text):
        path = self.tmp / ".config"
        path.write_text(text)
        return path

    def test_a_kernel_with_everything_required_passes(self):
        out = StringIO()
        with redirect_stdout(out):
            check(Stub(self.tmp, ["qcom"]), self.config("CONFIG_EROFS_FS=y\nCONFIG_ARCH_QCOM=y\n# CONFIG_DEBUG_INFO is not set\n"))
        self.assertIn("3 requirements", out.getvalue())

    def test_a_missing_or_different_option_is_listed(self):
        with self.assertRaises(CharonError) as caught:
            check(Stub(self.tmp, ["qcom"]), self.config("CONFIG_EROFS_FS=m\nCONFIG_DEBUG_INFO=y\n"))
        message = str(caught.exception)
        self.assertIn("CONFIG_EROFS_FS: required y, found m", message)
        self.assertIn("CONFIG_ARCH_QCOM: required y, found n", message)
        self.assertIn("CONFIG_DEBUG_INFO: required n, found y", message)

    def test_the_common_fragment_is_merged_last_so_it_wins_over_the_device(self):
        # the kernel packages merge platform, then device, then ecp.config (tools/build/build-rpms); the check reads them in that order
        (self.tmp / "devices/acme/device.config").write_text("CONFIG_EROFS_FS=m\nCONFIG_LOGO=y\n")
        with self.assertRaises(CharonError) as caught:
            check(Stub(self.tmp), self.config("CONFIG_EROFS_FS=m\nCONFIG_LOGO=y\n# CONFIG_DEBUG_INFO is not set\n"))
        self.assertIn("CONFIG_EROFS_FS: required y, found m", str(caught.exception))
        self.assertNotIn("CONFIG_LOGO", str(caught.exception))

    def test_a_missing_config_file_is_an_error(self):
        with self.assertRaises(CharonError):
            check(Stub(self.tmp), self.tmp / "nope")


if __name__ == "__main__":
    unittest.main()
