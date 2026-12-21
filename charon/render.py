"""Render a device's mkosi fragments (mkosi.conf.d/*, sandbox, repart files) from device.toml through its providers."""
from . import ecp
from .providers import load
from .registry import CharonError

TPM = ("none", "tpm2", "ftpm-tee", "discrete")


def render(dev):
    load()
    header = f"# Generated from devices/{dev.codename}/device.toml by charon. Do not edit.\n"
    cmdline = dev.get("boot.cmdline", list)
    if not (cmdline and all(isinstance(w, str) and w and " " not in w for w in cmdline)):
        raise CharonError("boot.cmdline must be a non-empty list of words without spaces")
    mods = dev.get("boot.initrd_modules", list, default=[])
    tpm = dev.get("security.tpm", str)
    if tpm not in TPM:
        raise CharonError(f"security.tpm must be one of {', '.join(TPM)}")
    if not isinstance(dev.get("boot.splash"), bool):
        raise CharonError("boot.splash must be true or false")
    sector_size = dev.get("storage.gpt.sector_size", int, default=None)
    rpm_arch = dev.get("build.rpm_arch", str)
    boot = dev.provider("boot").settings(dev)

    out = ["[Content]", f"PackageDirectories=%D/mkosi.packages.d/{dev.codename}", "KernelCommandLine=" + " ".join(cmdline)]
    modules = list(mods) + (["/drivers/char/tpm/"] if tpm != "none" else [])
    if modules:
        out.append("KernelInitrdModules=" + " ".join(modules))
    if dev.get("boot.splash"):
        out += ["InitrdProfiles=plymouth",
                "InitrdPackages=plymouth-plugin-script plymouth-plugin-label ersa-boot-splash fontconfig libcryptsetup12"]
    out += boot.content + ["", "[Output]", f"OutputDirectory=%D/out/{dev.codename}/image", "SplitArtifacts=" + ",".join(boot.split)]
    if sector_size is not None:
        out.append(f"SectorSize={sector_size}")
    if not boot.el_torito:
        out.append("ElTorito=no")
    out += ["", "[Build]", f"SandboxTrees=%D/out/{dev.codename}/config/mkosi.sandbox"]
    if boot.validation:
        out += ["", "[Validation]"] + boot.validation

    settings = ecp.load(dev.root)
    ecp_header = "# Generated from ecp.toml by charon. Do not edit.\n"
    files = {"mkosi.conf.d/00-ecp.conf": ecp_header + ecp.mkosi_fragment(settings),
             "mkosi.extra/usr/lib/foundation/defaults.d/10-ecp.conf": ecp_header + ecp.foundation_defaults(settings),
             "mkosi.conf.d/00-device.conf": header + "\n".join(out) + "\n",
             "mkosi.sandbox/etc/zypp/zypp.conf": header + f"[main]\narch = {rpm_arch}\n",
             "mkosi.conf.d/10-profile-root.conf": header + "# The update payload profile also writes the root hash\n[Match]\nProfiles=root\n\n"
             f"[Output]\nOutputDirectory=%D/out/{dev.codename}/root\nSplitArtifacts=\nSplitArtifacts=" + ",".join(boot.split + ["roothash"]) + "\n"}
    if boot.installer_split:
        files["mkosi.conf.d/10-profile-installer.conf"] = (header + "[Match]\nProfiles=installer\n\n[Output]\nSplitArtifacts=\n"
                                                           "SplitArtifacts=" + ",".join(boot.installer_split) + "\n")
    files.update({f"mkosi.extra/{rel}": content for rel, content in boot.extra.items()})
    files.update({f"mkosi.extra/{rel}": content for rel, content in dev.provider("layout").image_files(dev).items()})
    files.update(dev.provider("layout").files(dev, header))
    # Repart definitions that are maintained by hand remain inputs to the rendered tree.
    for directory in sorted(dev.dir.glob("mkosi.repart.*")):
        for path in sorted(directory.glob("*.conf")):
            rel = f"{directory.name}/{path.name}"
            if rel not in files:
                files[rel] = path.read_text()
    for path in sorted((dev.dir / "mkosi.conf.d").glob("*.conf")):
        rel = f"mkosi.conf.d/{path.name}"
        if rel not in files and not path.name.startswith(("00-", "10-packages")):
            files[rel] = path.read_text()
    return files
