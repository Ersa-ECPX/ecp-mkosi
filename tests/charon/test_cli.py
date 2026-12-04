import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


class Cli(unittest.TestCase):
    def run_charon(self, *args):
        return subprocess.run([str(ROOT / "scripts/charon"), *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout

    def test_dry_run_both_devices(self):
        for device in ("pc-x86-64", "xiaomi-rosy"):
            output = self.run_charon("build", device, "--dry-run", "--profile", "root")
            self.assertIn(f"out/{device}/config/mkosi.conf.d/00-device.conf", output)
            self.assertIn(f"--include={ROOT}/out/{device}/config/", output)
            self.assertIn("--profile root build", output)

    def test_plan_and_test_listing(self):
        self.assertIn("partition model is consistent", self.run_charon("plan", "pc-x86-64"))
        self.assertIn("first-stage", self.run_charon("test", "--list"))


if __name__ == "__main__":
    unittest.main()
