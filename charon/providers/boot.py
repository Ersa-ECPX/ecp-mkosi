"""Boot methods: what mkosi must do so the device's boot loader can start the image."""
import re
from dataclasses import dataclass, field

from ..registry import CharonError, registry

KEY = "%D/secure-boot/ersa-secure-boot.key"
CRT = "%D/secure-boot/ersa-secure-boot.crt"


@dataclass
class Boot:
    content: list = field(default_factory=list)        # [Content] lines
    validation: list = field(default_factory=list)     # [Validation] lines
    split: list = field(default_factory=list)          # SplitArtifacts of the update image
    installer_split: list = None                       # of the installer medium; None: no installer profile
    el_torito: bool = True
    extra: dict = field(default_factory=dict)          # files for the image, generated from device.toml: path in the image -> content


@registry.provides("boot", "uefi")
class Uefi:
    def settings(self, dev):
        tries, secure, tpm = dev.get("boot.tries", int), dev.get("boot.secure_boot", bool), dev.get("security.tpm", str)
        image_id = re.search(r"^ImageId=(\S+)", (dev.root / "mkosi.conf").read_text(), re.M)
        if not image_id:
            raise CharonError("mkosi.conf has no ImageId=")
        if tries < 1:
            raise CharonError("boot.tries must be a positive integer")
        b = Boot(content=["Bootable=yes", "Bootloader=systemd-boot", "UnifiedKernelImages=unsigned",
                          f"UnifiedKernelImageFormat={image_id[1]}_%v+{tries}"],
                 split=["uki", "partitions"], installer_split=["uki"],
                 # kernel-install's initial boot counter: the same number as in the kernel image's name above
                 extra={"etc/kernel/tries": f"{tries}\n"})
        # A board DTB must follow the kernel through the UKI handoff. Without this,
        # systemd-boot launches a UKI that can inherit an unsuitable firmware DTB.
        # mkosi resolves this path inside the installed kernel package's DTB tree
        # and ukify embeds the selected blob as the UKI .dtb section.
        dtb = dev.get("boot.dtb", str, default=None)
        if dtb:
            b.content.append(f"Devicetrees={dtb}")
        if secure:
            b.validation = ["SecureBoot=yes", f"SecureBootKey={KEY}", f"SecureBootCertificate={CRT}", "SecureBootAutoEnroll=yes"]
            if tpm != "none":
                b.validation += ["SignExpectedPcr=yes", f"SignExpectedPcrKey={KEY}", f"SignExpectedPcrCertificate={CRT}"]
        elif tpm != "none":
            raise CharonError("security.tpm is set but boot.secure_boot is false: the PCR signature uses the Secure Boot key")
        return b


@registry.provides("boot", "lk2nd")
class Lk2nd:
    def settings(self, dev):
        if dev.get("security.tpm", str) != "none":
            raise CharonError("boot.method lk2nd has no PCR signature path: security.tpm must be none")
        # the split `initrd` already ends with the modules' cpio archive; no ESP, so no El Torito boot catalog
        return Boot(content=["Bootable=yes", "Bootloader=none", "UnifiedKernelImages=none"],
                    split=["kernel", "initrd", "partitions"], el_torito=False)


@registry.provides("boot", "u-boot")
class UBoot:
    def settings(self, dev):
        # The Mecha fork provides an EFI loader. Its variable persistence and boot counting
        # still need a power-cycle test before this can be considered a working A/B path.
        boot = Uefi().settings(dev)
        boot.el_torito = False
        if not dev.get("delivery.installer", bool, default=True):
            boot.installer_split = None
        return boot
