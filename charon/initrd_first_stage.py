"""Make the first-stage initramfs of a device: a static busybox (from the root image) and firststage/init, as one zstd cpio archive.

  charon first-stage provider CODENAME ROOT_IMAGE OUTPUT

Reads [boot] first_stage_busybox and first_stage_applets from device.toml. See devices/README.md.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

from .device import ROOT
DIR, REG, CHR, LNK = 0o040000, 0o100000, 0o020000, 0o120000


def fail(msg):
    print(f"charon first-stage: {msg}", file=sys.stderr)
    sys.exit(1)


def newc(entries):
    """entries: (name, mode, data, rdev) -> a cpio newc archive."""
    out, ino = bytearray(), 1
    for name, mode, data, rdev in entries + [("TRAILER!!!", 0, b"", (0, 0))]:
        raw = name.encode() + b"\0"
        nlink = 2 if (mode & 0o170000) == DIR else 1
        fields = (ino if name != "TRAILER!!!" else 0, mode, 0, 0, nlink, 0, len(data), 0, 0, rdev[0], rdev[1], len(raw), 0)
        out += b"070701" + b"".join(b"%08X" % v for v in fields) + raw
        out += b"\0" * (-(110 + len(raw)) % 4) + data + b"\0" * (-len(data) % 4)
        ino += 1
    return bytes(out)


def main(argv):
    if len(argv) != 3:
        fail("usage: charon first-stage provider CODENAME ROOT_IMAGE OUTPUT")
    codename, image, dst = argv[0], Path(argv[1]), Path(argv[2])
    boot = tomllib.loads((ROOT / "devices" / codename / "device.toml").read_text())["boot"]
    path = boot.get("first_stage_busybox")
    applets = boot.get("first_stage_applets")
    if not path or not applets:
        fail("boot.first_stage_busybox and boot.first_stage_applets must be set in device.toml")
    if not shutil.which("dump.erofs") or not shutil.which("zstd"):
        fail("dump.erofs (erofs-utils) and zstd are required")
    override = os.environ.get("ECP_FIRST_STAGE_BUSYBOX_FILE")      # for tests: an image that does not have busybox-static yet
    if override:
        busybox, r = Path(override).read_bytes(), subprocess.CompletedProcess([], 0)
    else:
        r = subprocess.run(["dump.erofs", "--cat", f"--path={path}", str(image)], capture_output=True)
        busybox = r.stdout
    if r.returncode != 0 or busybox[:4] != b"\x7fELF":
        fail(f"{path} is not in {image.name}: add busybox-static to the package list of the device")
    if b"ld-linux" in busybox[:4096] or b"/lib/ld" in busybox[:4096]:
        fail(f"{path} is dynamically linked; the first stage has no libraries")
    init = (ROOT / "firststage" / "init").read_bytes()
    entries = []
    for d in ("bin", "sbin", "dev", "proc", "sys", "run", "tmp", "etc", "sysroot"):
        entries.append((d, DIR | 0o755, b"", (0, 0)))
    entries += [("dev/console", CHR | 0o600, b"", (5, 1)), ("dev/null", CHR | 0o666, b"", (1, 3))]
    entries.append(("bin/busybox", REG | 0o755, busybox, (0, 0)))
    for a in applets:
        entries.append((f"bin/{a}", LNK | 0o777, b"busybox", (0, 0)))
    entries.append(("init", REG | 0o755, init, (0, 0)))
    r = subprocess.run(["zstd", "-19", "-q", "-c"], input=newc(entries), capture_output=True)
    if r.returncode != 0:
        fail("zstd failed")
    dst.write_bytes(r.stdout)
    print(f"charon first-stage: {len(r.stdout) / 2**20:.2f} MiB (busybox {len(busybox) / 2**20:.1f} MiB, {len(applets)} applets, init {len(init)} bytes)")


