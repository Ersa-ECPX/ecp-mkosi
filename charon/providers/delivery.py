"""Image delivery artifacts. These providers never write to a device."""
from pathlib import Path
from ..registry import CharonError, registry


@registry.provides("delivery", "fastboot-bundle")
class FastbootBundle:
    def bundle(self, dev, output=None, debug=False):
        from ..bundle import main
        main([dev.codename, *(["--output", str(output)] if output else []), *(["--debug"] if debug else [])])

    def deliver(self, dev):
        self.bundle(dev)


@registry.provides("delivery", "disk-image")
class DiskImage:
    def bundle(self, dev, output=None, debug=False):
        raise CharonError(f"{dev.codename} uses a disk image and has no separate boot files")

    def deliver(self, dev):
        images = sorted(p for p in (dev.root / "mkosi.output").glob("*.raw*")
                        if ".root-" not in p.name and ".verity" not in p.name)
        if not images:
            raise CharonError("no disk image in mkosi.output; build one first")
        print(f"disk image: {images[-1]}")
        print("Write it to the intended disk using scripts/install-raw --erase IMAGE /dev/DISK after checking the target.")
