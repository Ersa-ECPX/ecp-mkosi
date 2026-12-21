import unittest
from unittest.mock import patch

from charon.device import Device
from charon.providers import load


class Suites(unittest.TestCase):
    def test_manifest_selects_registered_suites(self):
        load()
        self.assertEqual(len(Device("pc-x86-64").provider("test")), 8)
        self.assertEqual(len(Device("xiaomi-rosy").provider("test")), 1)

    def test_first_stage_adapter_passes_device(self):
        load()
        with patch("subprocess.run") as run:
            Device("xiaomi-rosy").provider("test")[0].run(Device("xiaomi-rosy"))
        self.assertEqual(run.call_args.args[0][0], str(Device("xiaomi-rosy").root / "tests/integration/qemu/qemu-first-stage-test"))
        self.assertEqual(run.call_args.args[0][-1], "xiaomi-rosy")


if __name__ == "__main__":
    unittest.main()
