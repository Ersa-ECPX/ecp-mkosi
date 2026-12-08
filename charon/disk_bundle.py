"""Create per-partition UUU artifacts for a GPT/repart device."""
import json
import os
import shutil
import re
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

from .bundle import write_sparse
from .device import ROOT, Device
from .disk import parse_size, slots

MIB = 1 << 20


def fail(message):
    print(f"charon deliver: {message}", file=sys.stderr)
    raise SystemExit(1)


def latest_image(codename):
    images = sorted(p for p in (ROOT / "out" / codename / "image").glob("*.raw*")
                    if ".root-" not in p.name and ".verity" not in p.name)
    if not images:
        fail(f"no disk image in out/{codename}/image; build one first")
    return images[-1]


def extract_partition(image, dst, start, size):
    """Extract a sector-aligned range while preserving filesystem holes."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    fd_in = os.open(image, os.O_RDONLY)
    fd_out = os.open(dst, os.O_CREAT | os.O_TRUNC | os.O_WRONLY, 0o644)
    try:
        os.ftruncate(fd_out, size)
        end, pos = start + size, start
        while pos < end:
            try:
                data = os.lseek(fd_in, pos, os.SEEK_DATA)
            except OSError:
                break
            if data >= end:
                break
            hole = os.lseek(fd_in, data, os.SEEK_HOLE)
            stop = min(hole, end)
            offset = data - start
            os.lseek(fd_out, offset, os.SEEK_SET)
            os.lseek(fd_in, data, os.SEEK_SET)
            left = stop - data
            while left:
                block = os.read(fd_in, min(left, 8 * MIB))
                if not block:
                    raise OSError("unexpected end of disk image")
                view = memoryview(block)
                while view:
                    written = os.write(fd_out, view)
                    view = view[written:]
                left -= len(block)
            pos = stop
    finally:
        os.close(fd_in)
        os.close(fd_out)


def sparse_partition_images(raw, out, stem, zero_fill=False, window_bytes=512 * MIB):
    """Split one partition into sparse windows below the board's Fastboot download limit."""
    block = 4096
    total_blocks = os.path.getsize(raw) // block
    window_blocks = window_bytes // block
    result = []
    for index, start in enumerate(range(0, total_blocks, window_blocks)):
        end = min(total_blocks, start + window_blocks)
        path = out / f"{stem}-{index:02d}.img" if total_blocks > window_blocks else out / f"{stem}.img"
        write_sparse(raw, path, block=block, zero_fill=zero_fill, window=(start, end))
        result.append(path)
    return result


def make_data_image(out, capacity, label):
    if not shutil.which("mkfs.btrfs"):
        fail("mkfs.btrfs is required to create the seeded data volume")
    with tempfile.TemporaryDirectory() as tmp:
        seed = Path(tmp) / "seed"
        (seed / "var/lib/ecp/etc/upper").mkdir(parents=True)
        (seed / "var/lib/ecp/etc/work").mkdir(parents=True, mode=0o700)
        (seed / "home").mkdir()
        for directory in (seed / "var/lib/ecp/etc/upper", seed / "var/lib/ecp/etc/work"):
            try:
                os.setxattr(directory, "security.selinux", b"system_u:object_r:etc_t:s0\0")
            except OSError:
                pass
        raw = Path(tmp) / "data.raw"
        os.close(os.open(raw, os.O_CREAT | os.O_WRONLY, 0o600))
        os.truncate(raw, capacity)
        as_root = [] if os.geteuid() == 0 else ["unshare", "--map-root-user"]
        subprocess.run([*as_root, "mkfs.btrfs", "-q", "-f", "-L", label, "--rootdir", str(seed),
                        "--subvol", "rw:var", "--subvol", "rw:home", str(raw)], check=True)
        write_sparse(raw, out)


def make_gpt_image(out, codename, manifest):
    """Use sfdisk to build GPT metadata for the measured eMMC size, then keep its primary 1 MiB."""
    if not shutil.which("sfdisk"):
        fail("sfdisk is required to create the eMMC GPT image")
    gpt = manifest["storage"]["gpt"]
    disk_bytes = parse_size(gpt.get("disk_bytes"), f"devices/{codename}/storage.gpt.disk_bytes")
    sector = 512
    if disk_bytes % sector:
        fail(f"devices/{codename}/storage.gpt.disk_bytes must be a multiple of {sector}")
    # The device's GPT needs all partitions plus GPT metadata and at least the configured data minimum.
    layout = [("ECP-BOOT-FIRMWARE", gpt.get("bootloader", "0"), "0FC63DAF-8483-4772-8E79-3D69D8477DE4"),
              ("ECP-ESP", gpt["esp"], "C12A7328-F81F-11D2-BA4B-00A0C93EC93B")]
    if "recovery" in gpt:
        layout.append(("ECP-RECOVERY", gpt["recovery"], "0FC63DAF-8483-4772-8E79-3D69D8477DE4"))
    for slot in slots(manifest):
        layout.extend([(f"ecp-root-{slot}", gpt["root"], "B921B045-1DF0-41C3-AF44-4C6F280D3FAE"),
                       (f"ecp-verity-{slot}", gpt["verity"], "DF3300CE-D69F-4C92-978C-9BFB0F38D820")])
    layout.append(("ECP-DATA", gpt["data"], "0FC63DAF-8483-4772-8E79-3D69D8477DE4"))
    start = 2048
    lines = ["label: gpt", "unit: sectors", "first-lba: 2048", ""]
    for name, size_text, type_guid in layout:
        size_sectors = parse_size(size_text, f"devices/{codename}/storage.gpt.{name}") // sector
        lines.append(f"start={start}, size={size_sectors}, type={type_guid}, name=\"{name}\"")
        start = ((start + size_sectors + 2047) // 2048) * 2048
    if start + 34 >= disk_bytes // sector:
        fail(f"partition layout does not fit measured eMMC size ({disk_bytes} bytes)")
    with tempfile.TemporaryDirectory() as tmp:
        whole = Path(tmp) / "gpt-device.raw"
        with whole.open("wb") as target:
            target.truncate(disk_bytes)
        subprocess.run(["sfdisk", "--no-reread", str(whole)], input="\n".join(lines) + "\n", text=True,
                       capture_output=True, check=True)
        with whole.open("rb") as src, (out / "gpt.img").open("wb") as dest:
            dest.write(src.read(1 << 20))


def extract_bootloader(codename, manifest, out):
    package = manifest["boot"].get("firmware_package")
    member = Path(manifest["boot"].get("firmware_image", ""))
    if not package or not member.parts or member.is_absolute() or ".." in member.parts:
        fail("boot.firmware_package and a safe boot.firmware_image path are required")
    rpms = sorted((ROOT / "mkosi.packages.d" / codename).glob(f"{package}-*.rpm"))
    if len(rpms) != 1:
        fail(f"expected one {package} RPM in mkosi.packages.d/{codename}; build the boot firmware first")
    try:
        archive = subprocess.run(["rpm2cpio", str(rpms[0])], check=True, capture_output=True).stdout
        image = subprocess.run(["cpio", "-i", "--to-stdout", "--quiet", f"./{member.as_posix()}"], input=archive,
                               check=True, capture_output=True).stdout
    except FileNotFoundError as error:
        fail(f"{error.filename} is required to extract U-Boot from {rpms[0].name}")
    except subprocess.CalledProcessError as error:
        detail = error.stderr.decode(errors="replace").strip()
        fail(f"cannot extract {member} from {rpms[0].name}" + (f": {detail}" if detail else ""))
    if not image:
        fail(f"{member} is empty or missing from {rpms[0].name}")
    reservation = parse_size(manifest["storage"]["gpt"].get("bootloader", "0"),
                             f"devices/{codename}/storage.gpt.bootloader")
    if len(image) > reservation:
        fail(f"{member} is {len(image)} bytes, larger than the {reservation}-byte bootloader reservation")
    (out / "phone-boot.img").write_bytes(image)


def install_uboot_splash(raw_esp, device_dir, boot):
    """Render the device's configured splash as a U-Boot BMP in the ESP."""
    asset_name = boot.get("uboot_splash_asset")
    esp_name = boot.get("uboot_splash_path")
    if not asset_name and not esp_name:
        return
    if not asset_name or not esp_name:
        fail("boot.uboot_splash_asset and boot.uboot_splash_path must be set together")
    asset_rel = Path(asset_name)
    esp_rel = Path(esp_name)
    if asset_rel.is_absolute() or ".." in asset_rel.parts or not asset_rel.parts:
        fail("boot.uboot_splash_asset must be a safe path relative to the device directory")
    if esp_rel.is_absolute() or ".." in esp_rel.parts or not esp_rel.parts:
        fail("boot.uboot_splash_path must be a safe path inside the ESP")
    asset = device_dir / asset_rel
    if not asset.is_file():
        fail(f"U-Boot splash source {asset} is missing")
    for command in ("rsvg-convert", "magick", "mmd", "mcopy"):
        if not shutil.which(command):
            fail(f"{command} is required to add the configured U-Boot splash")
    with tempfile.TemporaryDirectory() as tmp:
        png = Path(tmp) / "splash.png"
        bmp = Path(tmp) / "logo.bmp"
        subprocess.run(["rsvg-convert", str(asset), "-o", str(png)], check=True)
        subprocess.run(["magick", str(png), "-type", "TrueColor", "-depth", "8", f"BMP3:{bmp}"], check=True)
        parent = Path("::")
        for component in esp_rel.parts[:-1]:
            parent = parent / component
            subprocess.run(["mmd", "-i", str(raw_esp), parent.as_posix()], check=True)
        destination = (parent / esp_rel.name).as_posix()
        subprocess.run(["mcopy", "-i", str(raw_esp), str(bmp), destination], check=True)


def patch_dm_init_uki(raw_esp, image, manifest, partitions, sector_size, debug=False):
    """Rebuild the initial UKI with a kernel-created dm-verity root and its original initrd.

    This only changes the ESP partition image in the delivery bundle. The mkosi disk image and its
    release UKI remain untouched; the ESP image is the artifact flashed by flash.uuu.
    """
    if not manifest["boot"].get("dm_init", False):
        return False
    if manifest["boot"].get("secure_boot", False):
        fail("dm_init UKI delivery currently requires secure_boot = false; rebuilding an unsigned UKI would invalidate signatures")
    codename = manifest["codename"]
    slot = slots(manifest)[0]
    root_name, verity_name, data_name = f"ecp-root-{slot}", f"ecp-verity-{slot}", "ECP-DATA"
    for name in (root_name, verity_name, data_name):
        if name not in partitions:
            fail(f"dm_init UKI needs GPT partition {name}")

    uki_source = image.with_suffix(".efi")
    if not uki_source.is_file():
        fail(f"UKI source is missing: {uki_source}")
    objcopy = shutil.which("llvm-objcopy") or shutil.which("objcopy")
    if not objcopy:
        fail("llvm-objcopy or objcopy with PE/COFF support is required to inspect the UKI")

    device = Device(codename)
    from .providers.initrd import FirstStage
    provider = FirstStage()
    # Infer ukify's EFI architecture from the existing UKI's PE/COFF machine field.
    with uki_source.open("rb") as stream:
        if stream.read(2) != b"MZ":
            fail(f"{uki_source.name} is not a PE/COFF UKI")
        stream.seek(0x3C)
        pe_offset = int.from_bytes(stream.read(4), "little")
        stream.seek(pe_offset)
        if stream.read(4) != b"PE\0\0":
            fail(f"{uki_source.name} has an invalid PE/COFF header")
        stream.seek(pe_offset + 4)
        machine = int.from_bytes(stream.read(2), "little")
    efi_arch = {0xAA64: "aa64", 0x8664: "x64"}.get(machine)
    if not efi_arch:
        fail(f"unsupported UKI PE/COFF machine type: 0x{machine:04x}")
    stub_path = f"/usr/lib/systemd/boot/efi/linux{efi_arch}.efi.stub"
    with tempfile.TemporaryDirectory(prefix="ecp-dm-init-") as tmp:
        tmp = Path(tmp)
        source_uki = tmp / uki_source.name
        shutil.copyfile(uki_source, source_uki)
        cmdline_file = tmp / "cmdline"
        subprocess.run([objcopy, "--dump-section", f".cmdline={cmdline_file}", str(source_uki)],
                       check=True, capture_output=True, text=True)
        original = cmdline_file.read_bytes().split(b"\0", 1)[0].decode("utf-8", "strict").split()
        match = re.search(r"(?:^|\s)roothash=([0-9a-fA-F]{64})(?:\s|$)", " " + " ".join(original) + " ")
        if not match:
            fail(f"{uki_source.name} has no 64-character roothash= in its .cmdline section")
        roothash = match.group(1).lower()

        root_part, hash_part = partitions[root_name], partitions[verity_name]
        root_raw, hash_raw = tmp / "root.img", tmp / "verity.img"
        extract_partition(image, root_raw, root_part["start"] * sector_size, root_part["size"] * sector_size)
        extract_partition(image, hash_raw, hash_part["start"] * sector_size, hash_part["size"] * sector_size)
        initrd = tmp / "systemd.initrd"
        try:
            subprocess.run([objcopy, "--dump-section", f".initrd={initrd}", str(source_uki)],
                           check=True, capture_output=True, text=True)
        except subprocess.CalledProcessError as error:
            fail(f"could not extract the existing systemd initrd from the UKI: {error.stderr.strip()}")
        if not initrd.is_file() or not initrd.stat().st_size:
            fail("the source UKI has no non-empty .initrd section to preserve")
        parts = {"root_name": root_name, "verity_name": verity_name, "data_name": data_name}
        dm_args = provider.dm_args(device, roothash, root_raw, hash_raw, parts)

        # Keep board options, remove duplicate systemd verity activation and kernel root hints,
        # then direct systemd's initrd to the mapping created by CONFIG_DM_INIT.
        discard = ("roothash=", "root=", "systemd.verity_root_data=", "systemd.verity_root_hash=",
                   "systemd.verity=", "ecp.data=", "dm-mod.create=", "dm-mod.waitfor=")
        cmdline = [word for word in original if not word.startswith(discard)]
        cmdline.extend(dm_args)
        cmdline.append("root=/dev/dm-0")
        if debug:
            cmdline = [word for word in cmdline if word != "quiet" and not word.startswith(("loglevel=", "rd.systemd.log_level="))]
            cmdline.extend(("loglevel=7", "ignore_loglevel", "rd.systemd.log_level=debug"))
        cmdline_file.write_text(" ".join(cmdline) + "\n")

        sections = {}
        for name in ("linux", "osrel", "dtb", "uname"):
            path = tmp / name
            try:
                subprocess.run([objcopy, "--dump-section", f".{name}={path}", str(source_uki)],
                               check=True, capture_output=True, text=True)
            except subprocess.CalledProcessError as error:
                fail(f"could not extract the UKI .{name} section: {error.stderr.strip()}")
            sections[name] = path
        stub = tmp / f"linux{efi_arch}.efi.stub"
        try:
            with stub.open("wb") as output:
                subprocess.run(["dump.erofs", "--cat", f"--path={stub_path}", str(root_raw)],
                               check=True, stdout=output, stderr=subprocess.PIPE)
        except (FileNotFoundError, subprocess.CalledProcessError) as error:
            fail(f"could not extract the {efi_arch} systemd-stub from the root image: {error}")
        if stub.stat().st_size == 0:
            fail(f"the root image has an empty {stub_path}")

        ukify = shutil.which("ukify")
        env = os.environ.copy()
        if ukify:
            ukify_cmd = [ukify]
        else:
            ukify_path = ROOT / "mkosi.tools" / "usr" / "bin" / "ukify"
            site = sorted((ROOT / "mkosi.tools" / "usr" / "lib").glob("python*/site-packages"))
            if not ukify_path.is_file() or not site:
                fail("ukify is required (install systemd-ukify or build mkosi.tools)")
            env["PYTHONPATH"] = os.pathsep.join([str(site[-1]), env.get("PYTHONPATH", "")]).rstrip(os.pathsep)
            ukify_cmd = [sys.executable, str(ukify_path)]

        updated = tmp / f"{uki_source.stem}.dm-init.efi"
        ukify_args = [*ukify_cmd, "build", f"--efi-arch={efi_arch}", f"--stub={stub}",
                      f"--linux={sections['linux']}", f"--initrd={initrd}",
                      f"--os-release=@{sections['osrel']}", f"--cmdline=@{cmdline_file}",
                      f"--devicetree={sections['dtb']}", f"--uname=@{sections['uname']}",
                      f"--output={updated}"]
        try:
            subprocess.run(ukify_args, check=True, capture_output=True, text=True, env=env)
        except (FileNotFoundError, subprocess.CalledProcessError) as error:
            detail = getattr(error, "stderr", "") or str(error)
            fail(f"ukify could not rebuild the dm-init UKI: {detail.strip()}")
        check_file = tmp / "cmdline-check"
        subprocess.run([objcopy, "--dump-section", f".cmdline={check_file}", str(updated)],
                       check=True, capture_output=True, text=True)
        installed = check_file.read_bytes().split(b"\0", 1)[0].decode().split()
        if not any(word.startswith("dm-mod.create=") for word in installed):
            fail("updated UKI is missing dm-mod.create= after rebuild")
        if "root=/dev/dm-0" not in installed:
            fail("updated UKI is missing root=/dev/dm-0")
        if any(word.startswith(("systemd.verity_root_data=", "systemd.verity_root_hash=")) for word in installed):
            fail("updated UKI still requests systemd verity-root activation")
        initrd_check = tmp / "initrd-check"
        subprocess.run([objcopy, "--dump-section", f".initrd={initrd_check}", str(updated)],
                       check=True, capture_output=True, text=True)
        if initrd_check.read_bytes() != initrd.read_bytes():
            fail("the rebuilt UKI does not preserve the source systemd initrd")

        tries = manifest["boot"].get("tries", 1)
        filename = f"{uki_source.stem}+{tries}.efi"
        listing = subprocess.run(["mdir", "-i", str(raw_esp), "::/EFI/Linux"], check=True,
                                 capture_output=True, text=True).stdout
        if filename.lower() not in listing.lower():
            fail(f"{filename} was not found in ECP-ESP:/EFI/Linux; refusing to add a second UKI")
        subprocess.run(["mcopy", "-o", "-i", str(raw_esp), str(updated), f"::/EFI/Linux/{filename}"], check=True)
        print(f"dm-init: rebuilt {filename} in the delivery ECP-ESP image with its systemd initrd preserved (release UKI unchanged)")
    return True


def bundle(codename, output=None, debug=False):
    manifest = tomllib.loads((ROOT / "devices" / codename / "device.toml").read_text())
    image = latest_image(codename)
    out = Path(output).resolve() if output else ROOT / "flash" / codename
    out.mkdir(parents=True, exist_ok=True)
    try:
        table = json.loads(subprocess.run(["sfdisk", "--json", str(image)], check=True, capture_output=True,
                                          text=True).stdout)["partitiontable"]
    except (FileNotFoundError, subprocess.CalledProcessError, KeyError, json.JSONDecodeError) as error:
        fail(f"cannot read GPT from {image}: {error}")
    sector_size = table["sectorsize"]
    partitions = {p["name"]: p for p in table["partitions"]}
    gpt = manifest["storage"]["gpt"]
    names = {
        "esp": "ECP-ESP", "recovery": "ECP-RECOVERY", "root-a": "ecp-root-a", "verity-a": "ecp-verity-a",
        "root-b": "ecp-root-b", "verity-b": "ecp-verity-b", "data": "ECP-DATA",
    }
    required = [names["esp"], names["root-a"], names["verity-a"], names["data"]]
    missing = [name for name in required if name not in partitions]
    if missing:
        fail("disk image is missing expected partition labels: " + ", ".join(missing))
    outputs = []
    # Remove the earlier unsplit root image if a bundle is regenerated after the payload grew
    # past Fastboot's per-download limit.
    (out / f"{names['root-a']}.img").unlink(missing_ok=True)
    for name in (names["esp"], names["root-a"], names["verity-a"]):
        part = partitions[name]
        raw_path = out / f".{name}.raw"
        extract_partition(image, raw_path, part["start"] * sector_size, part["size"] * sector_size)
        if name == names["esp"]:
            install_uboot_splash(raw_path, ROOT / "devices" / codename, manifest["boot"])
            patch_dm_init_uki(raw_path, image, manifest, partitions, sector_size, debug=debug)
        paths = sparse_partition_images(raw_path, out, name, zero_fill=True)
        raw_path.unlink()
        outputs.extend((name, path) for path in paths)
    data_part = partitions[names["data"]]
    data_bytes = data_part["size"] * sector_size
    configured_minimum = parse_size(gpt["data"], f"devices/{codename}/storage.gpt.data")
    if data_bytes < configured_minimum:
        fail(f"ECP-DATA partition ({data_bytes} bytes) is below configured minimum ({configured_minimum} bytes)")
    data_path = out / "ECP-DATA.simg"
    make_data_image(data_path, data_bytes, names["data"])
    outputs.append((names["data"], data_path))
    make_gpt_image(out, codename, manifest)
    extract_bootloader(codename, manifest, out)

    download_limit = int(manifest["boot"].get("fastboot_max_download_bytes", 0))
    if not download_limit:
        fail("boot.fastboot_max_download_bytes must be set from fastboot getvar max-download-size")
    oversized = [(path.name, path.stat().st_size) for _, path in outputs if path.stat().st_size > download_limit]
    if oversized:
        name, size = max(oversized, key=lambda item: item[1])
        fail(f"{name} is {size} bytes, larger than Fastboot's {download_limit}-byte download limit")

    script = ["uuu_version 1.2.39", "# Mecha Comet Rev3 initial flash / recovery bundle.",
              "# Replaces the GPT and boot firmware, then writes the populated partitions.",
              "# This is destructive: it replaces existing ECP labels and erases ECP-DATA contents.", "",
              "FB: ucmd setenv fastboot_dev mmc", "FB: ucmd setenv mmcdev ${emmc_dev}", "FB: ucmd mmc dev ${emmc_dev}",
              "FB: flash gpt gpt.img", "FB: flash -scanterm -scanlimited 0x800000 bootloader phone-boot.img",
              "FB: ucmd if env exists emmc_ack; then ; else setenv emmc_ack 0; fi;",
              "FB: ucmd mmc partconf ${emmc_dev} ${emmc_ack} 1 0", ""]
    for label, path in outputs:
        # Sparse windows use FILL(0) inside their range and DONT_CARE elsewhere. All windows
        # together replace the complete partition without relying on unsupported fastboot erase.
        script.append(f"FB: flash {label} {path.name}")
    (out / "flash.uuu").write_text("\n".join(script) + "\n")

    flash_text = (f"{manifest['name']} per-partition flash bundle\n\n"
                  f"Source disk image: {image}\n")
    if manifest["boot"].get("dm_init", False):
        flash_text += ("The ECP-ESP payload contains a delivery-only UKI with a CONFIG_DM_INIT verity table and the original systemd initrd; "
                       "the source disk image's UKI is unchanged. Flash ECP-ESP.img from this bundle to use it.\n")
    if debug:
        flash_text += "Debug UKI: full kernel and initrd logging is enabled on the serial console.\n"
    flash_text += (f"GPT: rebuilt for {parse_size(gpt['disk_bytes'], f'devices/{codename}/storage.gpt.disk_bytes')} bytes, including the ECP partition labels.\n"
        f"Boot firmware: phone-boot.img from {manifest['boot']['firmware_package']}, flashed to the eMMC boot partition.\n"
        f"Data image: seeded Btrfs, {data_bytes / MIB:.0f} MiB; initrd is configured to grow the last ECP-DATA partition.\n\n"
        f"Put the board in U-Boot fastboot mode, then run from this directory:\n"
        f"  sudo uuu flash.uuu\n\n"
        f"The partition payloads are Android sparse images, with zero-filled holes in root/verity so dm-verity does not depend on stale bytes.\n"
        f"This script has not been tested on hardware.\n")
    (out / "FLASH.txt").write_text(flash_text)
    print(f"wrote {out}: gpt.img phone-boot.img, " + ", ".join(path.name for _, path in outputs) + ", flash.uuu, FLASH.txt")
