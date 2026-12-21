"""Start a new device: copy devices/_template/ to devices/CODENAME/ with the identity filled in. Nothing else is guessed."""
import re
import shutil
import tomllib

from .device import ROOT
from .registry import CharonError

NAME = re.compile(r"^[a-z0-9][a-z0-9-]*$")


def known_platforms():
    """{RPM architecture: podman platform} as the existing devices spell them, so a new device copies a value that is already in use."""
    found = {}
    for manifest in sorted((ROOT / "devices").glob("*/device.toml")):
        if manifest.parent.name.startswith("_"):
            continue
        build = tomllib.loads(manifest.read_text()).get("build", {})
        if build.get("rpm_arch") and build.get("container_platform"):
            found.setdefault(build["rpm_arch"], build["container_platform"])
    return found


def clone(source, codename, name, force=False):
    """A new device that starts as a copy of one that builds: its manifest, package list and own files, under a new identity.
    Not a default of any kind: the copy says what the source says, so check every value that differs on your hardware."""
    src, dst = ROOT / "devices" / source, ROOT / "devices" / codename
    if not (src / "device.toml").is_file() or source.startswith("_"):
        raise CharonError(f"--like {source}: there is no such device (see `ls devices/`)")
    if dst.exists() and not force:
        raise CharonError(f"devices/{codename} exists (--force overwrites it)")
    shutil.copytree(src, dst, dirs_exist_ok=True, ignore=shutil.ignore_patterns("NOTES.md"))
    text = (dst / "device.toml").read_text()
    # the copy is a different machine: it is not the default of its architecture and none of its hardware checks are done
    text = re.sub(r"^(#[^\n]*\n)?default_for_arch\s*=.*\n", "", text, flags=re.M)
    text = re.sub(r"^(\[validated\][^\[]*)", lambda m: re.sub(r"= true", "= false", m[1]), text, flags=re.M)
    text = set_values(text, {("", "codename"): quote(codename), ("", "name"): quote(name or codename), ("", "status"): quote("planned")})
    (dst / "device.toml").write_text(text)
    return dst


def known_arches():
    """{software architecture: RPM architecture} as the existing devices pair them."""
    found = {}
    for manifest in sorted((ROOT / "devices").glob("*/device.toml")):
        if not manifest.parent.name.startswith("_"):
            data = tomllib.loads(manifest.read_text())
            if data.get("arch") and data.get("build", {}).get("rpm_arch"):
                found.setdefault(data["arch"], data["build"]["rpm_arch"])
    return found


def set_values(text, values):
    """Replace `key = ...` inside [section] for each ("section", "key") of values, keeping the line's comment."""
    section, done = "", set()
    out = []
    for line in text.splitlines(True):
        head = re.match(r"^\[([^\]]+)\]", line)
        if head:
            section = head[1]
        m = re.match(r"^(\w+)(\s*=\s*)(.*?)(\s+#.*)?$", line.rstrip("\n"))
        if m and (section, m[1]) in values:
            done.add((section, m[1]))
            line = f'{m[1]}{m[2]}{values[(section, m[1])]}{m[4] or ""}\n'
        out.append(line)
    missing = set(values) - done
    if missing:
        raise CharonError(f"devices/_template/device.toml has no {', '.join('.'.join(k) for k in sorted(missing))}")
    return "".join(out)


def quote(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def scaffold(codename, name=None, arch=None, variant=None, boot=None, layout=None, force=False, kernel_source=None, delivery=None,
             tpm=None, platforms=None, rpm_arch=None, like=None):
    if not NAME.match(codename):
        raise CharonError("a codename is lowercase letters, digits and hyphens (xiaomi-rosy)")
    if like:
        return clone(like, codename, name, force)
    src, dst = ROOT / "devices" / "_template", ROOT / "devices" / codename
    if dst.exists() and not force:
        raise CharonError(f"devices/{codename} exists (--force overwrites device.toml and packages.toml)")
    values = {("", "codename"): quote(codename), ("", "status"): quote("template")}
    for key, val in ((("", "name"), name), (("", "arch"), arch), (("software", "variant"), variant),
                     (("boot", "method"), boot), (("layout", "kind"), layout), (("kernel", "source"), kernel_source),
                     (("delivery", "method"), delivery), (("security", "tpm"), tpm), (("build", "rpm_arch"), rpm_arch)):
        if val:
            values[key] = quote(val)
    if platforms:
        values[("software", "platforms")] = "[" + ", ".join(quote(x) for x in platforms) + "]"
    if arch and not rpm_arch:   # the RPM architecture the existing devices of this architecture use
        rpm_arch = known_arches().get(arch)
        if rpm_arch:
            values[("build", "rpm_arch")] = quote(rpm_arch)
    if rpm_arch:   # podman's platform for compiled packages follows the RPM architecture
        values[("build", "container_platform")] = quote(known_platforms().get(rpm_arch, ""))
    if boot or layout or delivery:   # a typo fails here, not at `charon plan`
        from .providers import load
        from .registry import registry
        load()
        for kind, val in (("boot", boot), ("layout", layout), ("delivery", delivery)):
            if val:
                registry.get(kind, val)
    dst.mkdir(parents=True, exist_ok=True)
    (dst / "device.toml").write_text(set_values((src / "device.toml").read_text(), values))
    shutil.copyfile(src / "packages.toml", dst / "packages.toml")
    return dst


def choices(dev_root=None):
    """What the questions offer, found in the repository and the registry: nothing is listed by hand here."""
    from .device import Device, all_devices
    from .providers import load
    from .registry import registry
    load()
    root = dev_root or ROOT
    arches = sorted({Device(n, root).get("arch", str) for n in all_devices(root)})
    skip = {"common", "platform", *arches}
    return {"arch": arches,
            "variant": sorted(p.parent.name for p in (root / "software").glob("*/packages.toml") if p.parent.name not in skip),
            "platforms": sorted(p.name for p in (root / "software" / "platform").glob("*") if p.is_dir()),
            "boot": sorted(registry.providers["boot"]),
            "layout": sorted(registry.providers["layout"]),
            "delivery": sorted(registry.providers["delivery"]),
            "tpm": ["none", "tpm2", "ftpm-tee", "discrete"],
            "kernel": ["distribution", "mainline", "vendor", "pmos"]}


def ask(prompt, options=None, default=None, many=False, ask_fn=input, say=print):
    """One question. With options the answer must be one of them (or, with many, a comma-separated list of them)."""
    hint = f" [{', '.join(options)}]" if options else ""
    while True:
        answer = ask_fn(f"{prompt}{hint}{f' ({default})' if default else ''}: ").strip() or (default or "")
        picked = [x.strip() for x in answer.split(",") if x.strip()] if many else [answer]
        if not many and not answer:
            say("an answer is required")
        elif options and any(x not in options for x in picked):
            say(f"choose from: {', '.join(options)}")
        else:
            return picked if many else answer


def guided(ask_fn=input, say=print, dev_root=None):
    """The questions of `charon scaffold` without arguments. Returns the keyword arguments for scaffold()."""
    from .device import all_devices
    c = choices(dev_root)
    say("New device. Only its identity is asked; sizes and partitions come from the device itself afterwards.\n")
    while True:
        codename = ask("Codename (directory name, e.g. xiaomi-rosy)", ask_fn=ask_fn, say=say)
        if NAME.match(codename):
            break
        say("lowercase letters, digits and hyphens")
    starts = sorted(n for n in all_devices(dev_root or ROOT))
    like = ask("Start from a device that already builds? (none: an empty template)", ["none", *starts], "none", ask_fn=ask_fn, say=say) if starts else "none"
    if like != "none":
        return {"codename": codename, "name": ask("Name as people know it", ask_fn=ask_fn, say=say), "like": like}
    r = {"codename": codename,
         "name": ask("Name as people know it", ask_fn=ask_fn, say=say),
         "arch": ask("Architecture (the software/ARCH list)", c["arch"] or None, c["arch"][0] if c["arch"] else None, ask_fn=ask_fn, say=say),
         "variant": ask("Software variant", c["variant"] or None, ask_fn=ask_fn, say=say) if c["variant"] else None,
         "boot": ask("Boot method", c["boot"], ask_fn=ask_fn, say=say),
         "layout": ask("Disk layout", c["layout"], ask_fn=ask_fn, say=say),
         "kernel_source": ask("Kernel source", c["kernel"], "mainline", ask_fn=ask_fn, say=say),
         "delivery": ask("How an image gets onto it", c["delivery"], ask_fn=ask_fn, say=say),
         "tpm": ask("TPM", c["tpm"], "none", ask_fn=ask_fn, say=say)}
    if c["platforms"]:
        say("Platforms in software/platform/ (general to specific); leave empty for none.")
        r["platforms"] = [p for p in ask("Platforms", c["platforms"], "", many=True, ask_fn=ask_fn, say=say) if p]
    known = sorted(known_platforms())
    r["rpm_arch"] = ask("RPM architecture of its packages" + (f" (in use: {', '.join(known)})" if known else ""), ask_fn=ask_fn, say=say)
    return r
