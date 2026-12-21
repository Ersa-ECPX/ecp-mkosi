import unittest
from pathlib import Path

from charon.build import build, command, generated, resolve, image_version, profile_installer
from charon.device import ROOT, Device, all_devices
from charon.packages import layers
from charon.registry import CharonError


class Build(unittest.TestCase):
    def test_resolve_arch_and_override(self):
        self.assertEqual(resolve("x86-64", environ={}).codename, "pc-x86-64")
        self.assertEqual(resolve("arm64", environ={"ECP_DEVICE": "xiaomi-rosy"}).codename, "xiaomi-rosy")

    def test_installer_and_version_arguments(self):
        self.assertTrue(profile_installer(["--profile", "installer"]))
        self.assertTrue(profile_installer(["-p", "installer"]))
        self.assertEqual(image_version(["--image-version", "2.3"], ROOT), "2.3")
        self.assertEqual(image_version(["--image-version=2.4"], ROOT), "2.4")

    def test_the_version_comes_from_ecp_toml_unless_one_is_given(self):
        self.assertRegex(image_version([], ROOT), r"^\d+\.\d+")
        self.assertEqual(image_version(["--image-version", "9.9"], ROOT), "9.9")
        with self.assertRaises(CharonError):
            image_version(["--image-version=not a version"], ROOT)

    def test_rendered_route_contains_old_effective_settings(self):
        for name in all_devices():
            with self.subTest(device=name):
                dev = Device(name)
                if dev.get("status") == "template":
                    continue
                files = generated(dev)
                base = ROOT / "out" / name / "config"
                cmd = command(dev, ["--profile", "root"], base, files, env={"ECP_NO_SUDO": "1"}, euid=1000)
                includes = [Path(arg.partition("=")[2]) for arg in cmd if arg.startswith("--include=")]
                self.assertEqual(includes[0], base)
                self.assertEqual([p.relative_to(base).as_posix() for p in includes if "software/" in str(p) or
                                  f"devices/{name}/mkosi.conf.d/10-packages.conf" in str(p)],
                                 [f"{rel}/mkosi.conf.d/10-packages.conf" for rel in layers(dev)])
                for path in includes[1:]:
                    self.assertIn(path.relative_to(base).as_posix(), files)
                new = files["mkosi.conf.d/00-device.conf"]
                self.assertIn("KernelCommandLine=" + " ".join(dev.get("boot.cmdline")), new)
                self.assertIn("SplitArtifacts=", new)
                self.assertIn(f"SandboxTrees=%D/out/{name}/config/mkosi.sandbox", new)
                self.assertIn(f"arch = {dev.get('build.rpm_arch')}", files["mkosi.sandbox/etc/zypp/zypp.conf"])
                self.assertIn("RepartDirectories=%C/../mkosi.repart.root", files["mkosi.conf.d/30-repart-root.conf"])
                self.assertTrue(any(key.startswith("mkosi.repart.root/") for key in files))

    def test_profile_replacement_and_root_detection(self):
        from charon.build import root_built, with_profile
        self.assertEqual(with_profile(["--profile", "installer", "--image-version", "1"], "root"), ["--image-version", "1", "--profile", "root"])
        self.assertEqual(with_profile(["--profile=installer"], "root"), ["--profile", "root"])
        self.assertEqual(with_profile([], "root"), ["--profile", "root"])
        dev = Device("pc-x86-64")
        self.assertFalse(root_built(dev, ["--image-version", "0.0.0-none"]))
        self.assertTrue(root_built(Device("xiaomi-rosy"), []))     # no update archive: nothing to wait for

    def test_unsigned_device_build_is_refused(self):
        with self.assertRaisesRegex(CharonError, "no signed boot-image path"):
            build("mecha-comet-rev3", [])
        with self.assertRaisesRegex(CharonError, "no signed boot-image path"):
            build("xiaomi-rosy", [])
        with self.assertRaisesRegex(CharonError, "cannot override"):
            build("pc-x86-64", ["--secure-boot=no"])


if __name__ == "__main__":
    unittest.main()
