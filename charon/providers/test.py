"""QEMU test adapters. The scripts retain their test logic."""
import subprocess

from ..registry import registry


def suite(name, script, device_arg=False):
    @registry.provides("test", name)
    class QemuSuite:
        def run(self, dev, extra=()):
            args = [str(dev.root / "tests" / "integration" / "qemu" / script)]
            if device_arg:
                args.append(dev.codename)
            args.extend(extra)
            subprocess.run(args, cwd=dev.root, check=True)
    return QemuSuite


for _name, _script in (("smoke", "qemu-smoke"), ("uefi", "qemu-uefi-test"),
                       ("verity", "qemu-verity-test"), ("datadisk", "qemu-datadisk-test"),
                       ("fallback", "qemu-fallback-test"), ("secureboot", "qemu-secureboot-test"),
                       ("encryption", "qemu-encryption-test"), ("try", "qemu-try")):
    suite(_name, _script)
suite("first-stage", "qemu-first-stage-test", device_arg=True)
