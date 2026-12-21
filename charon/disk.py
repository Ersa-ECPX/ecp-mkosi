"""The disk of a gpt-repart device: five numbers in device.toml become the systemd-repart layouts of the installed disk, the
installer medium and the update payload.

    [storage.gpt]
    esp      = "1G"      # boot loader and kernel images
    recovery = "1G"      # reserved for a recovery system (left unformatted); leave it out for none
    root     = "8G"      # one root slot (EROFS under dm-verity); the device's layout.mode says how many ("ab": two)
    verity   = "96M"     # the dm-verity hash tree of one slot
    data     = "10G"     # /var and /home (btrfs): the minimum; it is the last partition and takes the rest of the disk

    [storage.gpt.installer]
    esp  = "512M"        # the installer medium (and the throwaway disk the update payload is made on)
    data = "512M"        # the live session's writable volume

Sizes are bytes or a number with K, M, G or T (powers of 1024), as systemd-repart reads them. Labels are fixed by the platform
(ECP-ESP, ecp-root-a, ...): foundation finds slots by them.
"""
import json
import re
import textwrap

from .registry import CharonError

UNITS = {"": 1, "K": 1 << 10, "M": 1 << 20, "G": 1 << 30, "T": 1 << 40}
BLOCK = 4096
KEYS = {"bootloader", "esp", "recovery", "root", "verity", "data"}
EROFS = {"format": "erofs", "copy": ["/"], "exclude": ["/var/", "/home/"]}   # the root filesystem, from the image being built
SLOTS = {"ab": "ab", "single": "a"}


def parse_size(value, where):
    match = re.fullmatch(r"(\d+)([KMGT]?)", str(value)) if isinstance(value, (int, str)) and not isinstance(value, bool) else None
    if not match:
        raise CharonError(f"{where}: {value!r} is not a size (bytes, or a number with K, M, G or T)")
    return int(match[1]) * UNITS[match[2]]


def verity_bytes(data):
    """dm-verity hash area for `data` bytes: sha256, 4096-byte blocks and 128 hashes per block, plus the superblock block."""
    blocks, total = data // BLOCK, 1
    while blocks > 1:
        blocks = -(-blocks // 128)
        total += blocks
    return total * BLOCK


def numbers(data, codename="?"):
    """The checked sizes: {name: (text as written, bytes)} for the disk and optional installer."""
    where = f"devices/{codename}/device.toml: storage.gpt"
    gpt = data.get("storage", {}).get("gpt")
    if not isinstance(gpt, dict):
        raise CharonError(f"{where} is required for layout.kind gpt-repart")
    unknown = sorted(set(gpt) - KEYS - {"installer", "disk_bytes", "sector_size"})
    if unknown:
        raise CharonError(f"{where}: unknown key(s) {', '.join(unknown)} (known: {', '.join(sorted(KEYS))}, disk_bytes, sector_size, installer)")
    sector_size = gpt.get("sector_size")
    if sector_size is not None and (not isinstance(sector_size, int) or isinstance(sector_size, bool) or sector_size not in (512, 4096)):
        raise CharonError(f"{where}.sector_size must be 512 or 4096")
    for key in KEYS - {"recovery", "bootloader"}:
        if key not in gpt:
            raise CharonError(f"{where}.{key} is required")
    if "disk_bytes" in gpt:
        disk_bytes = parse_size(gpt["disk_bytes"], f"{where}.disk_bytes")
        if disk_bytes % 512:
            raise CharonError(f"{where}.disk_bytes must be a multiple of 512")
    wants_installer = data.get("delivery", {}).get("installer", True)
    installer = gpt.get("installer", {})
    if wants_installer and (not isinstance(installer, dict) or set(installer) != {"esp", "data"}):
        raise CharonError(f"{where}.installer needs esp and data")
    disk = {k: (gpt[k], parse_size(gpt[k], f"{where}.{k}")) for k in KEYS if k in gpt}
    live = {k: (installer[k], parse_size(installer[k], f"{where}.installer.{k}")) for k in installer} if wants_installer else {}
    return disk, live


def slots(data):
    mode = data.get("layout", {}).get("mode")
    if mode not in SLOTS:
        raise CharonError(f"layout.mode {mode!r}: gpt-repart supports {', '.join(SLOTS)}")
    return SLOTS[mode]


def layouts(data, codename="?"):
    """{layout name: [partition, ...]} for the installed disk (`system`) and the profiles `installer` and `root`."""
    disk, live = numbers(data, codename)
    def sized(pair):
        return {"size": pair[0]}
    esp = {"name": "esp", "type": "esp", "label": "ECP-ESP", "format": "vfat", "copy": ["/boot:/", "/efi:/"]}
    data_vol = {"type": "linux-generic", "format": "btrfs", "subvolumes": ["/var", "/home"], "copy": ["/var:/var", "/home:/home"]}
    system = []
    if "bootloader" in disk:
        system.append({"name": "bootloader", "type": "linux-generic", "label": "ECP-BOOT-FIRMWARE",
                       **sized(disk["bootloader"]),
                       "why": "Reserved for raw boot firmware written near the start of the eMMC user area; never mount or format it."})
    system.append(dict(esp, **sized(disk["esp"]), why="Holds the root slots' kernel images, the recovery image and the loader."))
    if "recovery" in disk:
        system.append({"name": "recovery", "type": "linux-generic", "label": "ECP-RECOVERY", "format": "empty", **sized(disk["recovery"]),
                       "why": "Reserved for the recovery environment; left unformatted until recovery work starts."})
    for slot in slots(data):
        built = slot == "a"       # slot A receives the image; the others stay empty until an update
        root = {"name": f"root-{slot}", "type": "root", "label": f"ecp-root-{slot}", "read_only": True, **sized(disk["root"])}
        tree = {"name": f"verity-{slot}", "type": "root-verity", "label": f"ecp-verity-{slot}", "read_only": True, **sized(disk["verity"])}
        if built:
            root.update(EROFS, verity="data", split=True, why="Root slot A: EROFS under dm-verity, its hash tree in the next partition.")
            tree.update(verity="hash", split=True)
        else:
            root["why"] = f"Root slot {slot.upper()}: empty until an update is written to it."
        system += [root, tree]
    system.append({"name": "data", "label": "ECP-DATA", **data_vol, "min": disk["data"][0],
                   "why": "/var and /home are subvolumes of one volume: shared free space, separate lifecycles, real mounts so SELinux labels /home. "
                          "Last, with no maximum: it grows to fill the disk. Not type var or home: gpt-auto would mount the whole volume there."})
    if live:
        live_esp = dict(esp, **sized(live["esp"]))
        installer = ([dict(system[0], why="Reserved raw boot-firmware area on installer media.")] if "bootloader" in disk else [])
        installer += [live_esp,
                 {"name": "root", "type": "root", "read_only": True, **EROFS, "label": "ecp-live", "minimize": True, "verity": "data",
                  "why": "The medium's own root under dm-verity, found by the kernel image's roothash= on the disk it booted from. Not labelled as a slot, so the installer never offers it."},
                 {"name": "verity", "type": "root-verity", "label": "ecp-live-verity", "read_only": True, **sized(disk["verity"]), "verity": "hash"},
                 {"name": "data", "label": "ECP-LIVE", **data_vol, **sized(live["data"]),
                  "why": "The live session's writable /var and /home. Not named ECP-DATA: an installed disk has that label and would be taken for it."}]
    else:
        installer = []
    payload_esp = dict(esp, **sized(live["esp"])) if live else dict(esp, **sized(disk["esp"]))
    payload = [payload_esp,
               {"name": "root", "type": "root", "read_only": True, **EROFS, "label": "ecp-root-a", "minimize": True,
                "max": str(data["layout"]["image_max_bytes"]), "verity": "data", "split": True,
                "why": "The update payload: the root as small as its contents under dm-verity, split out with the root hash. Throwaway; never installed."},
               {"name": "verity", "type": "root-verity", "label": "ecp-verity-a", "read_only": True, "minimize": True, "verity": "hash", "split": True}]
    result = {"system": system, "root": payload}
    if installer:
        result["installer"] = installer
    return result


def definition(part, header):
    lines = [header.rstrip("\n")]
    lines += textwrap.wrap(part.get("why", ""), 118, initial_indent="# ", subsequent_indent="# ")
    lines += ["[Partition]", f"Type={part['type']}", f"Label={part['label']}"]
    if part.get("format"):
        lines.append(f"Format={part['format']}")
    lines += [f"CopyFiles={x}" for x in part.get("copy", [])]
    lines += [f"ExcludeFiles={x}" for x in part.get("exclude", [])]
    if part.get("subvolumes"):
        lines.append("Subvolumes=" + " ".join(part["subvolumes"]))
    if part.get("read_only"):
        lines.append("ReadOnly=yes")
    if part.get("minimize"):
        lines.append("Minimize=best")
    if "size" in part:
        lines += [f"SizeMinBytes={part['size']}", f"SizeMaxBytes={part['size']}"]
    if "min" in part:
        lines.append(f"SizeMinBytes={part['min']}")
    if "max" in part:
        lines.append(f"SizeMaxBytes={part['max']}")
    if not part.get("split"):
        lines.append("SplitName=-")
    if part.get("verity"):
        lines += [f"Verity={part['verity']}", "VerityMatchKey=root"]
    return "\n".join(lines) + "\n"


def files(dev, header):
    """The repart directories and the mkosi settings that pick one per profile, as rendered files."""
    model = layouts(dev.data, dev.codename)
    out = {}
    for layout, parts in model.items():
        for i, part in enumerate(parts):
            out[f"mkosi.repart.{layout}/{i * 5:02d}-{part['name']}.conf"] = definition(part, header)
        match = "".join(f"Profiles=!{n}\n" for n in model if n != "system") if layout == "system" else f"Profiles={layout}\n"
        name = "mkosi.conf.d/20-repart.conf" if layout == "system" else f"mkosi.conf.d/30-repart-{layout}.conf"
        out[name] = f"{header}[Match]\n{match}\n[Output]\nRepartDirectories=%C/../mkosi.repart.{layout}\n"
    return out


def description(esp, recovery, root, verity, data_min, count):
    """The file the running system reads to know its disk (foundation's layout module): sizes in bytes."""
    table = {"esp": esp, "recovery": recovery, "root": root, "verity": verity, "data_min": data_min, "slots": count}
    return {"usr/share/foundation/disk.json": json.dumps(table, indent=2) + "\n"}


def image_files(dev):
    """The disk description of a gpt-repart device, from the same numbers its disk is made from."""
    disk, _ = numbers(dev.data, dev.codename)
    return description(disk["esp"][1], disk.get("recovery", (0, 0))[1], disk["root"][1], disk["verity"][1], disk["data"][1], len(slots(dev.data)))
