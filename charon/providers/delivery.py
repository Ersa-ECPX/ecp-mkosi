"""Image delivery artifacts. These providers never write to a device."""
from dataclasses import dataclass
from ..registry import CharonError, registry


@dataclass(frozen=True)
class Payload:
    """The names of an image's release files, all derived from the device (never written into a script)."""
    arch: str          # the architecture as mkosi names it in output files (device.toml arch), e.g. root-<arch>.raw
    rpm_arch: str      # the architecture as the running system and the update feed name it (build.rpm_arch)
    root: str          # mkosi output (root profile): the root filesystem, its dm-verity tree, the kernel image, the root hash
    verity: str
    uki: str
    roothash: str
    archive: str       # the update archive `foundation update install` reads: ecp_<version>-<device>.tar.zst (the model is in the name)
    feed: str          # the file the update window reads
    installer: str     # the installer medium, as released
    image_dir: str     # where mkosi writes the disk image and the installer medium (relative to the repository)
    root_dir: str      # where it writes the root profile's files


def payload_names(dev, version):
    arch, rpm = dev.get("arch", str), dev.get("build.rpm_arch", str)
    stem = f"ecp_{version}"
    return Payload(arch=arch, rpm_arch=rpm, root=f"{stem}.root-{arch}.raw", verity=f"{stem}.root-{arch}-verity.raw",
                   uki=f"{stem}.efi", roothash=f"{stem}.roothash", archive=f"{stem}-{dev.codename}.tar.zst", feed=f"latest-{rpm}.json",
                   installer=f"ecp-installer_{version}-{dev.codename}.raw.zst",
                   image_dir=f"out/{dev.codename}/image", root_dir=f"out/{dev.codename}/root")


@registry.provides("delivery", "fastboot-bundle")
class FastbootBundle:
    def bundle(self, dev, output=None, debug=False):
        from ..bundle import main
        main([dev.codename, *(["--output", str(output)] if output else []), *(["--debug"] if debug else [])])

    def deliver(self, dev, output=None, debug=False):
        self.bundle(dev, output, debug)

    def payload(self, dev, version):
        raise CharonError(f"{dev.codename} is delivered as a fastboot bundle; it has no update archive (updates are staged by the device's own layout)")


@registry.provides("delivery", "disk-image")
class DiskImage:
    def bundle(self, dev, output=None, debug=False):
        from ..disk_bundle import bundle
        bundle(dev.codename, output, debug=debug)

    def payload(self, dev, version):
        return payload_names(dev, version)

    def deliver(self, dev, output=None, debug=False):
        writer = dev.get("delivery.writer", str, default="raw") if hasattr(dev, "get") else "raw"
        if writer == "uuu":
            self.bundle(dev, output, debug)
            bundle_dir = output.resolve() if output else dev.root / "flash" / dev.codename
            print(f"Flash the individual partitions with: cd {bundle_dir} && sudo uuu flash.uuu")
            print("The device must be in U-Boot fastboot mode. The script replaces the GPT and eMMC boot firmware before flashing ECP partitions.")
            return
        if output or debug:
            raise CharonError("--output and --debug require a device that generates a flash bundle")
        images = sorted(p for p in dev.output_dir("image").glob("*.raw*")
                        if ".root-" not in p.name and ".verity" not in p.name)
        if not images:
            raise CharonError(f"no disk image in {dev.output_dir('image')}; build one first")
        print(f"disk image: {images[-1]}")
        if writer == "raw":
            print("Write it to the intended disk using scripts/install-raw --erase IMAGE /dev/DISK after checking the target.")
        else:
            raise CharonError(f"delivery.writer {writer!r} is not supported")
