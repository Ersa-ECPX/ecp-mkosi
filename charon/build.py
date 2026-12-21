"""Build preparation and mkosi invocation."""
import os
import shlex
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

from .device import ROOT, Device, all_devices
from . import ecp
from .dependencies import ensure as ensure_dependencies
from .packages import layers, render as package_files
from .registry import CharonError
from .render import render


def progress(message):
    print(f"[build] {message}", file=sys.stderr, flush=True)


def resolve(target, root=ROOT, environ=None):
    env = os.environ if environ is None else environ
    names = all_devices(root)
    if target in names:
        return Device(target, root)
    if not (root / "software" / target / "packages.toml").is_file():
        raise CharonError(f"unknown target {target!r}: a device ({', '.join(names)}) or an architecture with a software list")
    chosen = env.get("ECP_DEVICE")
    if chosen:
        if chosen not in names:
            raise CharonError(f"ECP_DEVICE={chosen!r} is not a device")
        dev = Device(chosen, root)
        if dev.get("arch", str) != target:
            raise CharonError(f"device {chosen} is {dev.get('arch')}, not {target}")
        return dev
    defaults = [Device(name, root) for name in names if Device(name, root).get("arch", str) == target
                and Device(name, root).get("default_for_arch", default=False) is True]
    if len(defaults) > 1:
        raise CharonError(f"more than one device is the default for {target}: {', '.join(d.codename for d in defaults)}")
    if not defaults:
        raise CharonError(f"no device for {target} (the generic PC for it does not exist yet)")
    return defaults[0]


def sandbox_files(dev):
    """Files a layer adds to the build's package manager configuration (mkosi.sandbox/), such as extra repositories."""
    files = {}
    for rel in layers(dev):
        base = dev.root / rel / "mkosi.sandbox"
        for path in sorted(base.rglob("*")) if base.is_dir() else []:
            if path.is_file():
                files[f"mkosi.sandbox/{path.relative_to(base)}"] = path.read_text()
    return files


def generated(dev):
    files = {**render(dev), **package_files(dev)}
    extra = sandbox_files(dev)
    clash = sorted(set(files) & set(extra))
    if clash:
        raise CharonError(f"a layer's mkosi.sandbox/ would replace generated file(s): {', '.join(clash)}")
    return {**files, **extra}


def write_generated(dev, files):
    base = dev.config_dir
    if base.exists():
        shutil.rmtree(base)
    for rel, content in files.items():
        dst = base / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(content)
    return base


def image_version(args, root):
    """--image-version if given, else [release] version of ecp.toml (the only place the image version is written down)."""
    for i, arg in enumerate(args):
        if arg.startswith("--image-version="):
            version = arg.partition("=")[2]
            break
        if arg == "--image-version" and i + 1 < len(args):
            version = args[i + 1]
            break
    else:
        return ecp.load(root).get("release.version")
    if not ecp.VERSION_FORMAT.match(version):
        raise CharonError(f"{version!r} is not a usable image version (letters, digits and . _ + ~ -)")
    return version


def command(dev, args, base, files=None, env=None, euid=None):
    env = os.environ if env is None else env
    euid = os.geteuid() if euid is None else euid
    includes = [f"--include={base}"]
    includes += [f"--include={base / rel / 'mkosi.conf.d' / '10-packages.conf'}" for rel in layers(dev)]
    # a layer (common, architecture, platform, variant, device) can ship files for the image in its mkosi.extra/, general to specific
    includes += [f"--extra-tree={dev.root / rel / 'mkosi.extra'}" for rel in layers(dev) if (dev.root / rel / "mkosi.extra").is_dir()]
    # files generated from device.toml (for example the boot counter), last so that they win
    if any(rel.startswith("mkosi.extra/") for rel in files or {}):
        includes.append(f"--extra-tree={base / 'mkosi.extra'}")
    work = Path(env.get("ECP_WORK_DIR", ecp.load(dev.root).get("build.work_dir")))
    run = [] if euid == 0 or env.get("ECP_NO_SUDO") == "1" else ["sudo", "env", f"PATH={env.get('PATH', '')}",
                                                                         f"TMPDIR={work / 'tmp'}", f"XDG_CACHE_HOME={work / 'cache'}"]
    return run + ["mkosi", f"--architecture={dev.get('arch', str)}", *includes,
                  f"--image-version={image_version(args, dev.root)}", *args, "build"]


def profile_installer(args):
    return any(arg == "--profile=installer" or (arg in ("--profile", "-p") and i + 1 < len(args) and args[i + 1] == "installer")
               for i, arg in enumerate(args))


def profile_name(args):
    for i, arg in enumerate(args):
        if arg.startswith("--profile="):
            return arg.partition("=")[2]
        if arg in ("--profile", "-p") and i + 1 < len(args):
            return args[i + 1]
    return "image"


def with_profile(args, profile):
    """`args` with the --profile replaced (or added)."""
    out, skip = [], False
    for i, arg in enumerate(args):
        if skip:
            skip = False
        elif arg in ("--profile", "-p") and i + 1 < len(args):
            skip = True
        elif not arg.startswith("--profile="):
            out.append(arg)
    return out + ["--profile", profile]


def root_built(dev, args):
    """Whether the root profile's files for this version exist: the installer carries them as its payload."""
    from .providers import load
    load()
    try:
        names = dev.provider("delivery").payload(dev, image_version(args, dev.root))
    except CharonError:
        return True            # a device with no update archive has no payload to wait for
    base = dev.root / names.root_dir
    return (base / names.roothash).is_file() and any(base.glob(f"{names.root}*"))


def prepare(dev):
    root = dev.root
    progress("Checking source repositories from ersa.dependencies")
    ensure_dependencies(root, update=os.environ.get("ECP_UPDATE") == "1")
    steps = (
        ("build-branding", "Rendering branding"),
        ("build-splash-package", "Building the boot splash RPM"),
        ("build-foundation-package", "Building Foundation RPMs and running their package checks"),
    )
    for name, label in steps:
        progress(label)
        subprocess.run([str(root / "tools" / "build" / name)], cwd=root, check=True)
    progress("Checking device RPMs")
    missing = []
    for rel in layers(dev):
        data = tomllib.loads((root / rel / "packages.toml").read_text())
        items = [p for p in data.get("package", []) if p.get("source") == "ecp" and not p.get("planned")]
        items += [{"name": n} for g in data.get("group", []) if g.get("source") == "ecp" and not g.get("planned") for n in g["packages"]]
        for item in items:
            name = item["name"]
            matches = list((root / "packages" / "recipes").glob(f"*/{name}/{name}.spec"))
            if len(matches) != 1:
                raise CharonError(f"expected one recipe for {name}, found {len(matches)}")
            spec = matches[0]
            parsed = subprocess.run(["rpmspec", "-P", str(spec)], capture_output=True, text=True, check=True).stdout
            arch = next((line.split()[1] for line in parsed.splitlines() if line.startswith("ExclusiveArch:")), dev.get("build.rpm_arch", str))
            rpm = subprocess.run(["rpmspec", "-q", "--qf", "%{name}-%{version}-%{release}.%{arch}.rpm\n",
                                  "--target", arch, str(spec)], capture_output=True, text=True, check=True).stdout.splitlines()[0]
            if not (root / "mkosi.packages.d" / dev.codename / rpm).is_file():
                missing.append(name)
    if missing:
        progress(f"Building {len(missing)} device RPM(s): {', '.join(missing)}")
        subprocess.run([str(root / "tools/build/build-rpms"), "--device", dev.codename, *missing], cwd=root, check=True)
    else:
        progress("Device RPMs are already available")


def build(target, args, dry_run=False):
    dev = resolve(target)
    if profile_installer(args) and not dev.get("delivery.installer", bool, default=True):
        raise CharonError(f"{dev.codename} has no installer medium; build its disk image instead")
    files = generated(dev)
    base = dev.config_dir
    cmd = command(dev, args, base, files)
    if dry_run:
        for rel in sorted(files):
            print(base / rel)
        print(shlex.join(cmd))
        return
    # A planned device may have no signed boot path yet. Do not silently build an
    # unsigned OS image when the selected boot provider cannot sign its output.
    if "SecureBoot=yes" not in dev.provider("boot").settings(dev).validation:
        raise CharonError(f"{dev.codename} has no signed boot-image path; enable and validate signing in its boot provider before building")
    if any(arg == "--secure-boot" or arg.startswith("--secure-boot=") for arg in args):
        raise CharonError("--secure-boot cannot override the device's required signing settings")
    if not shutil.which("mkosi"):
        raise CharonError("mkosi is required; see README.md")
    version = subprocess.run(["mkosi", "--version"], capture_output=True, text=True).stdout.splitlines()
    wanted = ecp.load(dev.root).get("build.mkosi_version")
    if not version or version[0] != f"mkosi {wanted}":
        raise CharonError(f"expected mkosi {wanted}; found {version[0] if version else 'mkosi unavailable'}")
    profile = profile_name(args)
    progress(f"Building {dev.codename} ({profile}, version {image_version(args, dev.root)})")
    progress("Checking device layout")
    # The planner checks incomplete devices before any preparation is attempted.
    from .plan import main as plan
    if plan([dev.codename]):
        raise CharonError(f"plan for {dev.codename} failed: not a build target yet")
    if profile_installer(args) and not root_built(dev, args):
        # The installer's payload is the root profile's update archive, and its system extension takes SELinux labels from the packages
        # the root build downloaded: build the root first.
        progress("Installer needs this version's root payload; building the root profile first")
        build(target, with_profile(args, "root"))
    progress(f"Writing generated mkosi settings to {base.relative_to(dev.root)}")
    write_generated(dev, files)
    (dev.root / "mkosi.packages.d" / dev.codename).mkdir(parents=True, exist_ok=True)
    prepare(dev)
    progress("Selecting signing keys")
    subprocess.run([str(dev.root / "tools/keys/use-security-keys")], cwd=dev.root, check=True)
    defaults = ecp.load(dev.root)
    work = Path(os.environ.get("ECP_WORK_DIR", defaults.get("build.work_dir")))
    for name in ("tmp", "cache"):
        (work / name).mkdir(parents=True, exist_ok=True)
    free_gib = shutil.disk_usage(work).free // (1 << 30)
    if free_gib < defaults.get("build.min_free_gib"):
        print(f"warning: only {free_gib} GiB free in {work}; the build may run out of space (set ECP_WORK_DIR)", file=sys.stderr)
    env = dict(os.environ, TMPDIR=str(work / "tmp"), XDG_CACHE_HOME=str(work / "cache"))
    if profile_installer(args):
        progress("Building the installer extension")
        subprocess.run([str(dev.root / "tools/build/build-installer-sysext"), dev.get("arch", str)], cwd=dev.root, check=True)
        progress("Staging the install payload")
        subprocess.run([str(dev.root / "tools/release/stage-payload"), image_version(args, dev.root), dev.codename], cwd=dev.root, check=True)
    progress("Running mkosi")
    subprocess.run(cmd, cwd=dev.root, env=env, check=True)
    progress(f"Finished {dev.codename} ({profile})")
