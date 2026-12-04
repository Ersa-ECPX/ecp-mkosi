"""The GPT disk model: a device describes each disk layout as a list of partitions in device.toml, and this module turns it into
systemd-repart definitions and into the numbers `charon plan` checks.

    [[storage.gpt.system]]          # one array per layout; "system" is the normal image, other names are mkosi profiles
    name   = "esp"                  # identifies the partition (file name of the repart definition)
    type   = "esp"                  # a systemd-repart Type= (esp, root, root-verity, linux-generic, ...)
    label  = "ECP-ESP"
    format = "vfat"                 # filesystem made at build time: vfat, erofs, btrfs, ext4, xfs, empty (unformatted); omit for none
    size   = "1G"                   # fixed size; or min/max, or minimize = true (exactly as large as the contents)
    copy   = ["/boot:/", "/efi:/"]  # CopyFiles=
    exclude = ["/var/"]             # ExcludeFiles=
    subvolumes = ["/var", "/home"]  # btrfs subvolumes
    read_only = true
    verity = "data"                 # or "hash"; the data and hash partition of one key are a pair (verity_match, default "root")
    split  = true                   # the partition is written out as its own file (the update payload); default false
    why    = "text"                 # becomes the comment of the generated file

Sizes are bytes or a number with K, M, G or T (powers of 1024), exactly as systemd-repart reads them.
"""
import re
import textwrap

from .registry import CharonError

SIZE = re.compile(r"^(\d+)([KMGT]?)$")
UNITS = {"": 1, "K": 1 << 10, "M": 1 << 20, "G": 1 << 30, "T": 1 << 40}
KEYS = {"name", "type", "label", "format", "size", "min", "max", "minimize", "copy", "exclude", "subvolumes", "read_only", "verity",
        "verity_match", "split", "why"}
FORMATS = ("vfat", "erofs", "btrfs", "ext4", "xfs", "empty", "swap")
BLOCK = 4096


def parse_size(value, where):
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise CharonError(f"{where}: a size is bytes or a number with K, M, G or T")
    match = SIZE.fullmatch(str(value))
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


def layouts(data, codename="?"):
    """The layouts of a manifest dict: {layout name: [partition, ...]}, each partition checked and with its sizes in bytes."""
    table = data.get("storage", {}).get("gpt")
    where = f"devices/{codename}/device.toml: storage.gpt"
    if not isinstance(table, dict) or "system" not in table:
        raise CharonError(f"{where}.system is required: the partitions of the normal image, as [[storage.gpt.system]]")
    result = {}
    for layout, parts in table.items():
        if not isinstance(parts, list) or not parts or not all(isinstance(p, dict) for p in parts):
            raise CharonError(f"{where}.{layout} must be a list of partitions ([[storage.gpt.{layout}]])")
        seen_names, seen_labels, out = set(), set(), []
        for i, part in enumerate(parts):
            here = f"{where}.{layout}[{i}]"
            unknown = sorted(set(part) - KEYS)
            if unknown:
                raise CharonError(f"{here}: unknown key(s) {', '.join(unknown)} (known: {', '.join(sorted(KEYS))})")
            for key in ("name", "type", "label"):
                if not isinstance(part.get(key), str) or not part[key]:
                    raise CharonError(f"{here}: {key} is required")
            if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", part["name"]):
                raise CharonError(f"{here}: name must be lowercase letters, digits and hyphens")
            if part["name"] in seen_names or part["label"] in seen_labels:
                raise CharonError(f"{here}: name and label must be unique within a layout")
            seen_names.add(part["name"])
            seen_labels.add(part["label"])
            if part.get("format", "none") not in FORMATS + ("none",):
                raise CharonError(f"{here}: format must be one of {', '.join(FORMATS)}")
            for key in ("copy", "exclude", "subvolumes"):
                if key in part and not (isinstance(part[key], list) and all(isinstance(x, str) and x for x in part[key])):
                    raise CharonError(f"{here}: {key} must be a list of strings")
            for key in ("minimize", "read_only", "split"):
                if key in part and not isinstance(part[key], bool):
                    raise CharonError(f"{here}: {key} must be true or false")
            if part.get("verity", "data") not in ("data", "hash"):
                raise CharonError(f"{here}: verity must be \"data\" or \"hash\"")
            if "size" in part and ("min" in part or "max" in part):
                raise CharonError(f"{here}: size is both minimum and maximum; do not combine it with min or max")
            sizes = {k: parse_size(part[k], f"{here}.{k}") for k in ("size", "min", "max") if k in part}
            lo = sizes.get("size", sizes.get("min"))
            hi = sizes.get("size", sizes.get("max"))
            if lo is not None and hi is not None and lo > hi:
                raise CharonError(f"{here}: min is larger than max")
            if part.get("minimize") and (lo is not None or hi is not None) and "max" not in part:
                raise CharonError(f"{here}: minimize makes the partition as small as its contents; only max can go with it")
            out.append({**part, "min_bytes": lo, "max_bytes": hi})
        pairs = {}
        for part in out:
            if "verity" in part:
                key = part.get("verity_match", "root")
                pairs.setdefault(key, {})
                if part["verity"] in pairs[key]:
                    raise CharonError(f"devices/{codename}/device.toml: storage.gpt.{layout}: two verity {part['verity']} partitions share the match key {key!r}")
                pairs[key][part["verity"]] = part
        for key, pair in pairs.items():
            if set(pair) != {"data", "hash"}:
                raise CharonError(f"devices/{codename}/device.toml: storage.gpt.{layout}: verity key {key!r} needs a data and a hash partition")
        result[layout] = out
    return result


def definition(part, header):
    """One systemd-repart definition file."""
    lines = [header.rstrip("\n")]
    lines += textwrap.wrap((part.get("why") or "").strip(), 118, initial_indent="# ", subsequent_indent="# ")
    lines += ["[Partition]", f"Type={part['type']}", f"Label={part['label']}"]
    if part.get("format", "none") != "none":
        lines.append(f"Format={part['format']}")
    lines += [f"CopyFiles={x}" for x in part.get("copy", [])]
    lines += [f"ExcludeFiles={x}" for x in part.get("exclude", [])]
    if part.get("subvolumes"):
        lines.append("Subvolumes=" + " ".join(part["subvolumes"]))
    if part.get("read_only"):
        lines.append("ReadOnly=yes")
    if part.get("minimize"):
        lines.append("Minimize=best")
    for key, field in (("SizeMinBytes", "min"), ("SizeMaxBytes", "max")):
        if part.get("min_bytes" if field == "min" else "max_bytes") is not None:
            raw = part.get("size", part.get(field))
            lines.append(f"{key}={raw}")
    if not part.get("split"):
        lines.append("SplitName=-")
    if "verity" in part:
        lines += [f"Verity={part['verity']}", f"VerityMatchKey={part.get('verity_match', 'root')}"]
    return "\n".join(lines) + "\n"


def files(dev, header):
    """The repart directories and the mkosi settings that select one per profile, as rendered files."""
    model = layouts(dev.data, dev.codename)
    out = {}
    for layout, parts in model.items():
        for i, part in enumerate(parts):
            out[f"mkosi.repart.{layout}/{i * 5:02d}-{part['name']}.conf"] = definition(part, header)
        others = sorted(n for n in model if n != "system")
        if layout == "system":
            match = "".join(f"Profiles=!{n}\n" for n in others)
            name = "mkosi.conf.d/20-repart.conf"
            why = ("# The normal image: no layout profile is active (the others are named after their profile).\n")
        else:
            match = f"Profiles={layout}\n"
            name = f"mkosi.conf.d/30-repart-{layout}.conf"
            why = f"# The layout of the {layout} profile.\n"
        out[name] = f"{header}{why}[Match]\n{match}\n[Output]\nRepartDirectories=%C/../mkosi.repart.{layout}\n"
    return out
