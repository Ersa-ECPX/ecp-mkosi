"""Write the files a lk2nd device is flashed with, from the last `scripts/build DEVICE --profile root`.

  scripts/charon deliver CODENAME [--output DIR] [--debug]     (default: flash/CODENAME)

Writes boot.img (ext2: kernel, initrd, device tree, extlinux.conf), data.simg (btrfs data volume), root.img, verity.img and FLASH.txt.
Fails if the initrd does not fit lk2nd's boot memory or an image does not fit its partition. Nothing is flashed. Not tested on a device.
"""
import glob
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

from .device import ROOT, Device
MIB = 1 << 20


def fail(msg):
    print(f"charon deliver: {msg}", file=sys.stderr)
    sys.exit(1)


def arm64_image_memory(header):
    """The memory an arm64 `Image` needs once it has decompressed itself: `image_size` of its 64-byte header (the magic "ARMd" is at offset 56)."""
    size = int.from_bytes(header[16:24], "little")
    if header[56:60] != b"ARMd" or size == 0:
        fail("the kernel is not an arm64 Image with an image_size in its header; cannot work out how much memory it needs")
    return size


# the kernel image formats a device can name in [boot] kernel_image_format; each reads the memory the kernel needs from the file's header
KERNEL_IMAGE_FORMATS = {"arm64-image": arm64_image_memory}


def kernel_memory(image_format, header):
    if image_format not in KERNEL_IMAGE_FORMATS:
        fail(f"boot.kernel_image_format must be one of {', '.join(sorted(KERNEL_IMAGE_FORMATS))} (it is {image_format!r}); "
             "it says how to read the memory the kernel needs from its image")
    return KERNEL_IMAGE_FORMATS[image_format](header)


def one(pattern, what):
    hits = sorted(glob.glob(str(ROOT / pattern)))
    if not hits:
        fail(f"no {what}: nothing matches {pattern} (build it with scripts/build DEVICE --profile root)")
    return Path(hits[-1])


def decompressed(src, dst):
    """Copy src to dst, decompressing a .zst, and keep the file sparse."""
    if src.suffix == ".zst":
        subprocess.run(["zstd", "-d", "-q", "-f", "--sparse", "-o", str(dst), str(src)], check=True)
    else:
        shutil.copyfile(src, dst)


def write_sparse(raw, dst, block=4096, head=1 << 20, zero_fill=False, window=None):
    """Android sparse image of `raw`: data as RAW chunks and holes as DONT_CARE by default.

    With zero_fill=True, holes become FILL chunks of zeroes. This is needed for dm-verity images
    when the target cannot be erased, so old data cannot survive in zero-filled image ranges."""
    size = os.path.getsize(raw)
    nblocks = size // block
    extents, fd = [], os.open(raw, os.O_RDONLY)
    try:
        pos = 0
        while pos < size:
            try:
                start = os.lseek(fd, pos, os.SEEK_DATA)
            except OSError:
                break
            end = os.lseek(fd, start, os.SEEK_HOLE)
            extents.append((start // block, -(-end // block)))
            pos = end
    finally:
        os.close(fd)
    extents = sorted(extents + [(0, head // block)])
    merged = []
    for s, e in extents:
        if merged and s <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    window_start, window_end = window or (0, nblocks)
    window_start = max(0, min(window_start, nblocks))
    window_end = max(window_start, min(window_end, nblocks))
    chunks, at = [], 0
    if window_start:
        chunks.append(("skip", window_start))
        at = window_start
    for s, e in merged:
        s, e = max(s, window_start), min(e, window_end)
        if e <= s:
            continue
        if s > at:
            chunks.append(("fill" if zero_fill else "skip", s - at))
        chunks.append(("raw", e - s, s))
        at = e
    if at < window_end:
        chunks.append(("fill" if zero_fill else "skip", window_end - at))
    if window_end < nblocks:
        chunks.append(("skip", nblocks - window_end))
    with open(raw, "rb") as src, open(dst, "wb") as out:
        out.write((0xED26FF3A).to_bytes(4, "little") + (1).to_bytes(2, "little") + (0).to_bytes(2, "little") + (28).to_bytes(2, "little")
                  + (12).to_bytes(2, "little") + block.to_bytes(4, "little") + nblocks.to_bytes(4, "little")
                  + len(chunks).to_bytes(4, "little") + (0).to_bytes(4, "little"))
        for c in chunks:
            if c[0] == "skip":
                out.write((0xCAC3).to_bytes(2, "little") + (0).to_bytes(2, "little") + c[1].to_bytes(4, "little") + (12).to_bytes(4, "little"))
            elif c[0] == "fill":
                out.write((0xCAC2).to_bytes(2, "little") + (0).to_bytes(2, "little") + c[1].to_bytes(4, "little") + (16).to_bytes(4, "little") + b"\0\0\0\0")
            else:
                n = c[1]
                out.write((0xCAC1).to_bytes(2, "little") + (0).to_bytes(2, "little") + n.to_bytes(4, "little") + (12 + n * block).to_bytes(4, "little"))
                src.seek(c[2] * block)
                left = n * block
                while left:
                    buf = src.read(min(left, 8 << 20))
                    out.write(buf)
                    left -= len(buf)


def main(argv):
    argv = list(argv)
    out = None
    debug = "--debug" in argv
    argv = [a for a in argv if a != "--debug"]
    if "--output" in argv:                      # --output takes a value: remove both before counting the positional arguments
        i = argv.index("--output")
        if i + 1 >= len(argv):
            fail("--output needs a directory")
        out = Path(argv[i + 1]).resolve()
        del argv[i:i + 2]
    args = [a for a in argv if not a.startswith("--")]
    if len(args) != 1 or len(args) != len(argv):
        fail("usage: scripts/charon deliver CODENAME [--output DIR] [--debug]")
    codename = args[0]
    out = out or ROOT / "flash" / codename
    m = tomllib.loads((ROOT / "devices" / codename / "device.toml").read_text())
    boot, parts = m["boot"], m["storage"]["partitions"]
    if not parts.get("bootfs_name") or parts.get("bootfs_fs") != "ext2":
        fail("storage.partitions.bootfs_name must be set and bootfs_fs must be ext2 (lk2nd's only filesystem driver)")
    dtb_rel = boot.get("dtb")
    if not dtb_rel:
        fail("boot.dtb is not set in device.toml")
    for tool in ("mkfs.ext2", "mkfs.btrfs", "veritysetup", "rpm2cpio", "cpio", "zstd"):
        if not shutil.which(tool):
            fail(f"{tool} is required")

    kernel = one(f"out/{codename}/root/*.vmlinuz", "kernel image")
    initrd = one(f"out/{codename}/root/*.initrd", "initrd")   # the base initrd (zstd) followed by the modules' cpio archive
    roothash = one(f"out/{codename}/root/*.roothash", "root hash").read_text().strip()
    verity_img = one(f"out/{codename}/root/*.root-*verity*.raw*", "hash tree image")
    roots = [p for p in sorted((ROOT / "out" / codename / "root").glob("*.root-*.raw*")) if "verity" not in p.name]
    if not roots:
        fail(f"no root image: nothing matches out/{codename}/root/*.root-*.raw* without 'verity' in its name")
    root_img = roots[-1]
    rpm = one(f"mkosi.packages.d/{codename}/kernel-*.rpm", "kernel RPM of this device")

    out.mkdir(parents=True, exist_ok=True)
    decompressed(root_img, out / "root.img")
    decompressed(verity_img, out / "verity.img")
    initrd_provider = Device(codename).provider("initrd")
    with tempfile.TemporaryDirectory() as tmp:
        tree = Path(tmp) / "bootfs"
        (tree / "extlinux").mkdir(parents=True)
        shutil.copyfile(kernel, tree / "vmlinuz")
        initrd_provider.make(Device(codename), initrd, out / "root.img", tree / "initrd")
        # the device tree, from the kernel package
        ex = Path(tmp) / "rpm"
        ex.mkdir()
        subprocess.run(f"rpm2cpio {rpm} | cpio -idm --quiet", shell=True, cwd=ex, check=True)
        dtbs = list(ex.glob(f"usr/lib/modules/*/dtb/{dtb_rel}"))
        if not dtbs:
            fail(f"{dtb_rel} is not in {rpm.name}")
        (tree / "dtb").mkdir()
        shutil.copyfile(dtbs[0], tree / "dtb" / Path(dtb_rel).name)
        cmdline = initrd_provider.cmdline(Device(codename), roothash, out / "root.img", out / "verity.img")
        # no UEFI: the data volume cannot be found through a boot loader
        cmdline.append(f"ecp.data=/dev/disk/by-partlabel/{parts['data_name']}")
        if debug:   # messages on screen, and a panic stays on screen instead of rebooting
            cmdline = [c for c in cmdline if c not in ("quiet", "splash") and not c.startswith(("loglevel=", "panic="))]
            cmdline += ["loglevel=7", "panic=0", "systemd.show_status=1", "systemd.log_level=info", "ecp.debug=usb"]
        (tree / "extlinux" / "extlinux.conf").write_text(
            "default ecp\ntimeout 1\n\nlabel ecp\n"
            "\tkernel /vmlinuz\n"
            f"\tfdt /dtb/{Path(dtb_rel).name}\n"
            "\tinitrd /initrd\n"
            "\tappend " + " ".join(cmdline) + "\n")
        # lk2nd needs kernel + device tree (2 MiB) + initramfs inside its boot window, or it falls back to fastboot (lk2nd/boot/extlinux.c)
        window = boot.get("ram_window_bytes")
        if not isinstance(window, int) or window <= 0:
            fail("boot.ram_window_bytes is not set in device.toml (lk2nd's boot memory for extlinux boots)")
        image_size = kernel_memory(boot.get("kernel_image_format"), (tree / "vmlinuz").read_bytes()[:64])
        initrd_size = (tree / "initrd").stat().st_size
        tags = Device(codename).get("boot.dtb_budget_bytes", int)
        if tags < 0:
            fail("boot.dtb_budget_bytes must not be negative")
        free = window - image_size - tags
        print(f"lk2nd memory: window {window / MIB:.0f} MiB = kernel {image_size / MIB:.1f} + device tree {tags / MIB:.0f} + initrd room {free / MIB:.1f}; "
              f"the initrd is {initrd_size / MIB:.1f} MiB")
        if initrd_size > free:
            fail(f"the initrd ({initrd_size / MIB:.1f} MiB) does not fit lk2nd's boot memory: {free / MIB:.1f} MiB are left after the kernel "
                 f"({image_size / MIB:.1f} MiB) and the device tree. lk2nd would not boot and would fall back to fastboot. "
                 f"Make the initrd {(initrd_size - free) / MIB:.1f} MiB smaller (device.toml [boot] splash = false, fewer modules, ...)")
        used = sum(f.stat().st_size for f in tree.rglob("*") if f.is_file())
        size = -(-(used + 24 * MIB) // (8 * MIB)) * 8 * MIB      # room for the file system's own structures
        if size > parts["bootfs_bytes"]:
            fail(f"the boot files need {used / MIB:.0f} MiB ({size / MIB:.0f} MiB with the filesystem), "
                 f"{parts['bootfs_name']} holds {parts['bootfs_bytes'] / MIB:.0f} MiB")
        img = out / "boot.img"
        img.unlink(missing_ok=True)
        subprocess.run(["truncate", "-s", str(size), str(img)], check=True)
        subprocess.run(["mkfs.ext2", "-q", "-F", "-L", "ECP-BOOT", "-d", str(tree), str(img)], check=True)
        print(f"boot files: {used / MIB:.1f} MiB in a {size / MIB:.0f} MiB ext2 image ({parts['bootfs_name']} is {parts['bootfs_bytes'] / MIB:.0f} MiB)")

    # the data volume
    data_dir = parts["data_name"]
    with tempfile.TemporaryDirectory() as tmp:
        seed = Path(tmp) / "seed"
        upper, work = seed / "var/lib/ecp/etc/upper", seed / "var/lib/ecp/etc/work"
        upper.mkdir(parents=True, mode=0o755)
        work.mkdir(parents=True, mode=0o700)
        (seed / "home").mkdir(mode=0o755)
        labelled = True
        for d in (upper, work):                       # as the installer's seed does; refused without root, in which case the files stay unlabelled
            try:
                os.setxattr(d, "security.selinux", b"system_u:object_r:etc_t:s0\0")
            except OSError:
                labelled = False
        size = parts["data_bytes"] // 4096 * 4096
        raw = Path(tmp) / "data.raw"
        subprocess.run(["truncate", "-s", str(size), str(raw)], check=True)
        # mkfs.btrfs writes the owner of the seed files; run as an ordinary user they would belong to that user, and systemd-tmpfiles refuses
        # to create anything under a /var that is not root's. A user namespace that maps the user to root writes uid 0.
        as_root = [] if os.geteuid() == 0 else ["unshare", "--map-root-user"]
        subprocess.run([*as_root, "mkfs.btrfs", "-q", "-f", "-L", "ECP-DATA", "--rootdir", str(seed), "--subvol", "rw:var", "--subvol", "rw:home", str(raw)],
                       check=True)
        (out / "data.simg").unlink(missing_ok=True)
        write_sparse(raw, out / "data.simg")
        print(f"data volume: btrfs ECP-DATA, {size / (1 << 30):.2f} GiB ({data_dir} is {parts['data_bytes'] / (1 << 30):.2f} GiB), "
              f"{(out / 'data.simg').stat().st_size / MIB:.1f} MiB as a sparse image; "
              + ("SELinux labels set" if labelled else "NOT SELinux-labelled (run as root to label)"))

    for name, part in (("root.img", parts["root_bytes"]), ("verity.img", parts["verity_bytes"])):
        real = (out / name).stat().st_size
        if real > part:
            fail(f"{name} is {real} bytes, larger than its partition ({part})")
    flash = (f"# Flash order for {m['name']} ({codename}). lk2nd is already in `{parts['boot_name']}`.\n"
             f"# This erases what is on these partitions, including {parts['data_name']}. Nothing here has been run on a device.\n"
             f"fastboot flash {parts['root_name']} root.img\n"
             f"fastboot flash {parts['verity_name']} verity.img\n"
             f"fastboot flash {parts['bootfs_name']} boot.img\n"
             f"fastboot flash {parts['data_name']} data.simg\n")
    (out / "FLASH.txt").write_text(flash)
    print(f"wrote {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out}: boot.img root.img verity.img FLASH.txt")
    print(f"root hash {roothash}")


