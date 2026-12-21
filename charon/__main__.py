import argparse
import os
import sys
from pathlib import Path

from .device import ROOT, Device, all_devices
from .providers import load
from .packages import render as render_packages
from .registry import CharonError, registry
from .render import render


def cmd_providers(a):
    load()
    for kind, found in registry.providers.items():
        print(f"{kind:8} ({registry.kinds[kind].selector}): {', '.join(sorted(found))}")


def cmd_var(a):
    from . import ecp
    value = ecp.load(ROOT).get(a.key)
    if isinstance(value, dict):
        raise CharonError(f"{a.key} is a table; name one key of it")
    print(str(value).lower() if isinstance(value, bool) else value)


def cmd_dependencies(a):
    from .dependencies import ensure
    ensure(ROOT, update=os.environ.get("ECP_UPDATE") == "1")


def cmd_render(a):
    for name in (all_devices() if a.device == "all" else [a.device]):
        files = render(Device(name))
        for rel, text in files.items():
            dst = ROOT / "out" / name / "config" / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(text)
            print(f"wrote {dst.relative_to(ROOT)}")


def cmd_packages(a):
    name = a.device
    files = render_packages(Device(name))
    for rel, content in files.items():
        dst = ROOT / "out" / name / "config" / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(content)
        print(f"wrote {dst.relative_to(ROOT)}")


def cmd_kernel_config(a):
    from .kernelconfig import check
    dev = Device(a.device)
    config = a.config or (ROOT / "packages" / "recipes" / "kernel" / dev.get("kernel.package", str) / "ecp.config")
    check(dev, config)


def cmd_wiki(a):
    from .wiki import render_devices, write_ports
    for rel, text in render_devices(ROOT).items():
        dst = ROOT / "out" / "wiki" / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(text)
        print(f"wrote {dst.relative_to(ROOT)}")
    for dst in write_ports(ROOT):
        print(f"wrote {dst.relative_to(ROOT)}")


def cmd_deliver(a):
    load()
    dev = Device(a.device)
    dev.provider("delivery").deliver(dev, a.output, a.debug)


def cmd_test(a):
    load()
    if a.list:
        for name in all_devices():
            dev = Device(name)
            print(f"{name}: {', '.join(dev.get('test.suites', list))}")
        return
    if not a.device:
        raise CharonError("test requires a device, or --list")
    dev = Device(a.device)
    suites = dev.get("test.suites", list)
    if not a.suite:
        print(f"{dev.codename}: {', '.join(suites)}")
        return
    if a.suite not in suites:
        raise CharonError(f"{a.suite!r} is not enabled for {dev.codename} (available: {', '.join(suites)})")
    registry.get("test", a.suite).run(dev, a.suite_args)


def cmd_scaffold(a):
    from .scaffold import guided, scaffold
    like = a.like
    if a.guided or not a.codename:
        if not sys.stdin.isatty():
            raise CharonError("the guided setup needs a terminal; give CODENAME and the options instead")
        try:
            values = guided()
        except (EOFError, KeyboardInterrupt):
            print("\ncancelled; nothing written", file=sys.stderr)
            return 1
        like = values.get("like")
        dst = scaffold(**values, force=a.force)
    else:
        dst = scaffold(a.codename, a.name, a.arch, a.variant, a.boot, a.layout, a.force, like=like)
    if like:
        print(f"wrote {dst.relative_to(ROOT)}/ as a copy of {like}")
        print(f"next: change what differs on your hardware in {dst.relative_to(ROOT)}/device.toml (sizes, kernel command line, packages), then\n"
              f"  scripts/charon plan {dst.name}    checks the numbers\n  scripts/build {dst.name}           builds the image")
    else:
        print(f"wrote {dst.relative_to(ROOT)}/device.toml and packages.toml (status template)")
        print(f"next: fill in every value from the device, then `charon plan {dst.name}`; see devices/README.md")


def cmd_resolve(a):
    from .build import resolve
    dev = resolve(a.target)
    print(dev.codename, dev.get("arch"), dev.get("software.variant"), dev.get("boot.method"))


def cmd_prepare(a):
    from .build import resolve, generated, write_generated, prepare
    dev = resolve(a.target)
    write_generated(dev, generated(dev))
    (ROOT / "mkosi.packages.d" / dev.codename).mkdir(parents=True, exist_ok=True)
    prepare(dev)


def cmd_includes(a):
    from .build import resolve, generated, command
    dev = resolve(a.target)
    base = dev.config_dir
    for arg in command(dev, [], base, generated(dev), env={"ECP_NO_SUDO": "1"}, euid=0):
        if arg.startswith("--include="):
            print(arg.replace(str(ROOT), "/work", 1))


DESCRIPTION = "charon builds Ersa Compute Platform images. Every platform-specific value comes from devices/DEVICE/device.toml, through providers."

EPILOG = """environment:
  ECP_DEVICE          the device `build ARCH` uses for an architecture (default: the device with default_for_arch)
  ECP_WORK_DIR        mkosi's scratch space and caches (default: ecp.toml [build] work_dir; a build warns below min_free_gib)
  ECP_NO_SUDO=1       run mkosi as you instead of through sudo (SELinux labelling needs root)
  ECP_SECURITY_DIR    the Secure Boot and image signing keys (default: the public test keys)
  ECP_REQUIRE_SB_KEY=1  a release: refuse the test keys
  ECP_UPDATE=1       fast-forward source checkouts listed in ersa.dependencies

see also: docs/charon.md, man charon (docs/man/charon.1), devices/README.md"""

# name -> (summary, long description, examples)
COMMANDS = {
    "providers": ("list the providers of every kind",
                  "Prints each provider kind, the device.toml field that selects it, and the providers it knows.",
                  ["charon providers"]),
    "var": ("print one value of ecp.toml",
            "Prints a value of the platform defaults, for scripts: `charon var build.work_dir`, `charon var release.version`.",
            ["charon var release.version", "charon var build.work_dir"]),
    "dependencies": ("clone missing source repositories",
                     "Reads ersa.dependencies and clones repositories that are missing from their declared paths. Existing checkouts\n"
                     "are left alone; ECP_UPDATE=1 fast-forwards them. Builds run this automatically.",
                     ["charon dependencies"]),
    "render": ("write a device's mkosi fragments under out/DEVICE/config/",
               "Renders the device's mkosi settings (kernel command line, boot method, signing, sandbox, repart files) from device.toml.\n"
               "Nothing is committed: `build` renders the same files itself. Use this to inspect them.",
               ["charon render xiaomi-rosy", "charon render all"]),
    "packages": ("write a device's layered package fragments under out/DEVICE/config/",
                 "Renders the package lists in the order common, architecture, platform, variant, device. A package listed twice fails.",
                 ["charon packages xiaomi-rosy"]),
    "kernel-config": ("check a kernel config against device requirements",
                      "Checks the shared, platform and device kernel config fragments against a supplied .config.",
                      ["charon kernel-config mecha-comet-rev3 --config out/kernel/.config"]),
    "wiki": ("write device pages and port pages",
             "Generates device pages under out/wiki/devices/ and status pages under docs/ports/ from device.toml, "
             "package lists and optional devices/DEVICE/NOTES.md. The HTML wiki includes the port pages.",
             ["charon wiki"]),
    "build": ("build an image for a device",
              "Builds the image: renders the fragments, builds the compiled RPMs of the device's lists when they are missing, then runs mkosi.\n"
              "Arguments after the device go to mkosi unchanged (for example --profile installer, --force). With --dry-run it prints the\n"
              "command and the generated files and runs nothing.",
              ["charon build pc-x86-64", "charon build pc-x86-64 --profile installer", "charon build x86-64 --dry-run"]),
    "plan": ("check a device manifest and plan its layout",
             "Validates device.toml (sizes, partition fit, boot window) and prints the plan. A device that fails is not a build target.",
             ["charon plan xiaomi-rosy", "charon plan xiaomi-rosy --json"]),
    "deliver": ("prepare what gets an image onto a device",
                "Prepares flash artifacts for phones and UUU devices, or identifies a raw disk image. --debug adds diagnostic boot\n"
                "messages and USB access on supported devices. It never writes to hardware.",
                ["charon deliver xiaomi-rosy", "charon deliver mecha-comet-rev3", "charon deliver xiaomi-rosy --debug --output /tmp/rosy"]),
    "test": ("run a device's QEMU test suite",
             "With no suite, lists the suites enabled for the device (test.suites in device.toml). Arguments after the suite go to it.\n"
             "--list shows the suites of every device.",
             ["charon test --list", "charon test pc-x86-64", "charon test pc-x86-64 smoke"]),
    "scaffold": ("create devices/CODENAME/ for a new device",
                 "--like DEVICE copies a device that already builds under a new name (a PC: --like pc-x86-64); change what differs, then plan and build.\n"
                 "Without it, copies devices/_template/ and fills in the identity you give. With no CODENAME (or --guided) it asks for each value, offering\n"
                 "the providers, architectures, variants and platforms the repository has. Every other value stays at the template's placeholder:\n"
                 "they come from the device (`fastboot getvar all`, the partition table), never from a default. The device stays\n"
                 "status = template until `charon plan` accepts real numbers.",
                 ["charon scaffold my-laptop --like pc-x86-64 --name \"My Laptop\"", "charon scaffold", "charon scaffold xiaomi-example --name \"Xiaomi Example\" --arch arm64 --boot lk2nd --layout android-partitions"]),
    "resolve": ("print DEVICE ARCH VARIANT BOOT for a device or architecture",
                "A target is a device codename, or an architecture, which means the device with default_for_arch (or ECP_DEVICE).",
                ["charon resolve x86-64"]),
    "prepare": ("build what must exist before mkosi runs",
                "Branding, the splash and foundation packages, fetched sources and the compiled RPMs the device's lists need. `build` does this first.",
                ["charon prepare xiaomi-rosy"]),
    "payload": ("print the release file names of a device",
                "The update archive and installer names, and the files of the `root` profile build they are made from, all derived from\n"
                "the device (architecture, build.rpm_arch). With no DEVICE the only device delivered as a disk image is used. For the release\n"
                "scripts: --field NAME prints one value.",
                ["charon payload pc-x86-64 0.1.2", "charon payload pc-x86-64 0.1.2 --field archive"]),
    "includes": ("print the package-list --include arguments of a device",
                 "For scripts that run mkosi themselves. Paths are relative to /work, the repository inside the container.",
                 ["charon includes xiaomi-rosy"]),
}


def cmd_payload(a):
    from .build import resolve
    from .device import Device, all_devices
    from .providers import load
    load()
    if a.device:
        dev = resolve(a.device)
    else:
        disks = [n for n in all_devices() if Device(n).get("delivery.method", str) == "disk-image"]
        if len(disks) != 1:
            raise CharonError(f"name the device (--device): disk-image devices are {', '.join(disks) or 'none'}")
        dev = Device(disks[0])
    names = dev.provider("delivery").payload(dev, a.version)
    values = {"device": dev.codename, **vars(names)}
    if a.field:
        if a.field not in values:
            raise CharonError(f"no field {a.field!r} (fields: {', '.join(values)})")
        print(values[a.field])
    else:
        for key, value in values.items():
            print(f"{key}={value}")


def build_parser():
    fmt = argparse.RawDescriptionHelpFormatter
    p = argparse.ArgumentParser(prog="charon", description=DESCRIPTION, epilog=EPILOG, formatter_class=fmt)
    sub = p.add_subparsers(dest="cmd", required=True, metavar="COMMAND", title="commands")

    def add(name, **kw):
        summary, text, examples = COMMANDS[name]
        sp = sub.add_parser(name, help=summary, description=f"{summary[0].upper()}{summary[1:]}.\n\n{text}",
                            epilog="examples:\n" + "\n".join(f"  {e}" for e in examples), formatter_class=fmt, **kw)
        return sp

    add("providers").set_defaults(fn=cmd_providers)
    add("dependencies").set_defaults(fn=cmd_dependencies)
    v = add("var")
    v.add_argument("key", metavar="KEY", help="a dotted key of ecp.toml, for example build.work_dir")
    v.set_defaults(fn=cmd_var)
    r = add("render")
    r.add_argument("device", metavar="DEVICE", help="a device codename, or 'all'")
    r.set_defaults(fn=cmd_render)
    pk = add("packages")
    pk.add_argument("device", metavar="DEVICE", help="a device codename")
    pk.set_defaults(fn=cmd_packages)
    kc = add("kernel-config")
    kc.add_argument("device", metavar="DEVICE")
    kc.add_argument("--config", type=Path, help="kernel .config file; default is the recipe's ecp.config")
    kc.set_defaults(fn=cmd_kernel_config)
    add("wiki").set_defaults(fn=cmd_wiki)
    b = add("build")
    b.add_argument("device", metavar="DEVICE|ARCH", help="a device codename, or an architecture (its default device)")
    b.add_argument("--dry-run", action="store_true", help="print the mkosi command and the generated files; run nothing")
    b.set_defaults(fn=lambda a: __import__("charon.build", fromlist=["build"]).build(a.device, a.mkosi_args, a.dry_run))
    pl = add("plan")
    pl.add_argument("device", metavar="DEVICE", help="a device codename")
    pl.add_argument("--json", action="store_true", help="machine-readable output")
    pl.set_defaults(fn=lambda a: __import__("charon.plan", fromlist=["main"]).main([a.device] + (["--json"] if a.json else [])))
    dl = add("deliver")
    dl.add_argument("device", metavar="DEVICE", help="a device codename")
    dl.add_argument("--debug", action="store_true", help="add diagnostic boot logging where supported")
    dl.add_argument("--output", type=Path, metavar="DIR", help="flash bundle directory (default: flash/DEVICE)")
    dl.set_defaults(fn=cmd_deliver)
    t = add("test")
    t.add_argument("device", metavar="DEVICE", nargs="?", help="a device codename")
    t.add_argument("suite", metavar="SUITE", nargs="?", help="a suite from the device's test.suites")
    t.add_argument("suite_args", metavar="ARGS", nargs=argparse.REMAINDER, help="passed to the suite")
    t.add_argument("--list", action="store_true", help="list the suites of every device")
    t.set_defaults(fn=cmd_test)
    sc = add("scaffold")
    sc.add_argument("codename", metavar="CODENAME", nargs="?", help="the directory name: lowercase letters, digits, hyphens (none: guided setup)")
    sc.add_argument("--guided", action="store_true", help="ask for each value; the default when no CODENAME is given")
    sc.add_argument("--name", help="the device's name as people know it")
    sc.add_argument("--arch", help="the name of software/ARCH/")
    sc.add_argument("--variant", help="software variant (desktop, mobile, ...)")
    sc.add_argument("--boot", metavar="METHOD", help="boot.method (a boot provider; see `charon providers`)")
    sc.add_argument("--layout", metavar="KIND", help="layout.kind (a layout provider; see `charon providers`)")
    sc.add_argument("--like", metavar="DEVICE", help="start from a copy of a device that already builds (the easy way: pc-x86-64 for a PC)")
    sc.add_argument("--force", action="store_true", help="overwrite an existing device.toml and packages.toml")
    sc.set_defaults(fn=cmd_scaffold)
    for name, action in (("resolve", cmd_resolve), ("prepare", cmd_prepare), ("includes", cmd_includes)):
        helper = add(name)
        helper.add_argument("target", metavar="DEVICE|ARCH", help="a device codename, or an architecture")
        helper.set_defaults(fn=action)
    py = add("payload")
    py.add_argument("version", metavar="VERSION")
    py.add_argument("--device", metavar="DEVICE|ARCH", help="a device codename or an architecture (default: the only disk-image device)")
    py.add_argument("--field", metavar="NAME", help="print only this value")
    py.set_defaults(fn=cmd_payload)
    h = sub.add_parser("help", help="show the help of a command", description="Show the help of a command (same as COMMAND --help).")
    h.add_argument("topic", metavar="COMMAND", nargs="?")
    h.set_defaults(fn=None)
    m = sub.add_parser("man", help="write the manual page (docs/man/charon.1)",
                       description="Generates the manual page from this parser, so it cannot drift from --help.\nWith no file it prints to stdout.")
    m.add_argument("--output", type=Path, metavar="FILE", help="write here instead of stdout")
    m.set_defaults(fn=lambda a: __import__("charon.man", fromlist=["write"]).write(build_parser(), COMMANDS, DESCRIPTION, EPILOG, a.output))
    return p


def main():
    p = build_parser()
    argv = sys.argv[1:]
    if argv and argv[0] == "build":
        extra = argv[2:]
        dry = "--dry-run" in extra
        argv = argv[:2] + (["--dry-run"] if dry else [])
        a = p.parse_args(argv)
        a.mkosi_args = [x for x in extra if x != "--dry-run"]
    else:
        a = p.parse_args(argv)
    if a.cmd == "help":
        p.parse_args([a.topic, "--help"] if a.topic else ["--help"])
    try:
        return a.fn(a) or 0
    except CharonError as e:
        print(f"charon: {e}", file=sys.stderr)
        return 2


sys.exit(main())
