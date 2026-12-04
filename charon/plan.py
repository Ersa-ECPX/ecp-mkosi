"""Check a device manifest (devices/<codename>/device.toml) and plan its disk layout.

  scripts/charon plan CODENAME [--json]

Layout kinds: gpt-repart (the partitions are modelled in device.toml and rendered as repart files; sizes are checked there), android-super (slots inside `super`; prints the lpmake command) and
android-partitions (existing partitions, no repartitioning). Exit status: 0 consistent, 1 does not fit or incomplete, 2 invalid.
"""
import json
import re
import sys
import tomllib
from pathlib import Path

from .device import ROOT
from .registry import CharonError
MIB = 1 << 20
BLOCK = 4096
LP_RESERVED = 4096  # liblp: LP_PARTITION_RESERVED_BYTES
LP_GEOMETRY = 4096  # liblp: LP_METADATA_GEOMETRY_SIZE, stored twice
STATUSES = ("template", "planned", "boots", "target")
BOOT_METHODS = ("android-boot-img", "lk2nd", "uefi", "u-boot")
KERNEL_SOURCES = ("distribution", "mainline", "vendor", "pmos")
KINDS = ("gpt-repart", "android-super", "android-partitions")
MODES = ("ab", "staged", "single")
CHECKS = ("boot", "display", "input", "network", "storage", "suspend", "recovery", "interrupted_update")
UNITS = {"": 1, "K": 1 << 10, "M": 1 << 20, "G": 1 << 30, "T": 1 << 40}


def up(n, a):
    return -(-n // a) * a


def rel(p):
    """A path for messages: relative to the repository when inside it."""
    p = Path(p)
    return str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p)


def gib(n):
    return f"{n / (1 << 30):.2f} GiB"


def size(text):
    """A systemd-repart size (bytes, or K/M/G/T with base 1024)."""
    m = re.fullmatch(r"(\d+)([KMGT]?)", text.strip())
    if not m:
        raise ValueError(text)
    return int(m[1]) * UNITS[m[2]]


def verity_bytes(data):
    """dm-verity hash area for `data` bytes: sha256, 4096-byte blocks and 128 hashes per block, plus the superblock block."""
    blocks, total = data // BLOCK, 1
    while blocks > 1:
        blocks = -(-blocks // 128)
        total += blocks
    return total * BLOCK


def fail(msg, code=2):
    print(f"charon plan: {msg}", file=sys.stderr)
    sys.exit(code)


def load(arg):
    path = Path(arg)
    if not path.suffix:
        path = ROOT / "devices" / arg / "device.toml"
    if not path.is_file():
        fail(f"{path} not found")
    try:
        m = tomllib.loads(path.read_text())
    except tomllib.TOMLDecodeError as e:
        fail(f"{path}: {e}")
    return path, m


def get(m, dotted, kind):
    cur = m
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            fail(f"missing {dotted}")
        cur = cur[part]
    if not isinstance(cur, kind) or (kind is int and isinstance(cur, bool)):
        fail(f"{dotted} must be {kind.__name__}")
    return cur


def validate(path, m):
    if get(m, "schema", int) != 1:
        fail("unsupported schema")
    codename = get(m, "codename", str)
    if path.parent.name != codename:
        fail(f"codename {codename!r} must equal its directory name {path.parent.name!r}")
    get(m, "name", str)
    status = get(m, "status", str)
    for key, allowed in (("status", STATUSES), ("boot.method", BOOT_METHODS),
                         ("kernel.source", KERNEL_SOURCES), ("layout.kind", KINDS), ("layout.mode", MODES)):
        if get(m, key, str) not in allowed:
            fail(f"{key} must be one of {', '.join(allowed)}")
    get(m, "kernel.package", str)
    variant = get(m, "software.variant", str)
    if not (ROOT / "software" / variant / "packages.toml").is_file():
        fail(f"software.variant {variant!r}: software/{variant}/packages.toml does not exist")
    platforms = m["software"].get("platforms", [])
    if not isinstance(platforms, list) or not all(isinstance(x, str) for x in platforms):
        fail("software.platforms must be a list of names")
    for x in platforms:
        if not (ROOT / "software" / "platform" / x / "packages.toml").is_file():
            fail(f"software.platforms {x!r}: software/platform/{x}/packages.toml does not exist")
    arch = get(m, "arch", str)
    if not (ROOT / "software" / arch / "packages.toml").is_file():
        fail(f"arch {arch!r}: software/{arch}/packages.toml does not exist, so no software list is defined for it")
    method = m["boot"]["method"]
    if not (ROOT / "software" / "boot" / method / "packages.toml").is_file():
        fail(f"boot.method {method!r}: software/boot/{method}/packages.toml does not exist")
    tpm = m.get("security", {}).get("tpm", "none")
    if tpm != "none" and not (ROOT / "software" / "tpm" / tpm / "packages.toml").is_file():
        fail(f"security.tpm {tpm!r}: software/tpm/{tpm}/packages.toml does not exist")
    if get(m, "layout.image_max_bytes", int) < 0:
        fail("layout.image_max_bytes must not be negative")
    get(m, "layout.verity", bool)
    kind = m["layout"]["kind"]
    if kind == "android-partitions":
        if m["layout"]["mode"] == "ab":
            fail("layout.mode must be single or staged for android-partitions: the device has one root partition, so there is no second slot")
        if m["boot"]["method"] == "lk2nd":
            # lk2nd lives in `boot` and reads extlinux.conf, the kernel, the device tree and the initrd from a filesystem
            if get(m, "storage.partitions.bootfs_name", str) == "" and m["status"] != "template":
                fail("boot.method lk2nd needs storage.partitions.bootfs_name: the partition holding the kernel, device tree and initrd")
            if get(m, "storage.partitions.bootfs_bytes", int) < 0:
                fail("storage.partitions.bootfs_bytes must not be negative")
            if get(m, "storage.partitions.bootfs_fs", str) not in ("ext4", "ext2", "fat"):
                fail("storage.partitions.bootfs_fs must be ext4, ext2 or fat: the filesystems lk2nd is expected to read (not btrfs)")
        names = [m["storage"]["partitions"][k] for k in ("root_name", "verity_name", "data_name", "boot_name", "bootfs_name")
                 if m["storage"]["partitions"].get(k)]
        if len(names) != len(set(names)):
            fail("storage.partitions: one partition is given two roles: " + ", ".join(names))
        for key in ("boot.partition_bytes", "boot.header_version"):
            if get(m, key, int) < 0:
                fail(f"{key} must not be negative")
        get(m, "boot.slotted_boot", bool)
        for key in ("root_name", "verity_name", "data_name", "boot_name"):
            get(m, f"storage.partitions.{key}", str)
        if status != "template":
            if m["layout"]["verity"] and not m["storage"]["partitions"]["verity_name"]:
                fail("layout.verity is true but storage.partitions.verity_name is empty: the hash tree needs a partition")
            if not m["layout"]["verity"] and m["storage"]["partitions"]["verity_name"]:
                fail("storage.partitions.verity_name is set but layout.verity is false")
        for key in ("root_bytes", "verity_bytes", "data_bytes", "data_min_bytes"):
            if get(m, f"storage.partitions.{key}", int) < 0:
                fail(f"storage.partitions.{key} must not be negative")
    elif kind == "android-super":
        for key in ("storage.super.size_bytes", "storage.super.metadata_size", "storage.super.metadata_slots",
                    "storage.super.alignment", "boot.partition_bytes", "boot.header_version"):
            if get(m, key, int) < 0:
                fail(f"{key} must not be negative")
        for key in ("storage.super.group", "storage.data.partition"):
            get(m, key, str)
        for key in ("boot.slotted_boot", "storage.super.virtual_ab"):
            get(m, key, bool)
        for k in get(m, "storage.super.keep", list):
            if not (isinstance(k, dict) and isinstance(k.get("name"), str) and isinstance(k.get("size_bytes"), int)):
                fail("storage.super.keep entries need name (string) and size_bytes (integer)")
    else:
        from .gpt import layouts
        try:
            layouts(m, m["codename"])
        except CharonError as error:
            fail(str(error))
    if status != "template":
        for key in ("build.container_platform", "build.rpm_arch"):
            if not get(m, key, str):
                fail(f"{key} must be set: the compiled packages of this device are built for it")
        if not m["build"]["container_platform"].startswith("linux/"):
            fail("build.container_platform must be a podman platform such as linux/arm64")
    v = get(m, "validated", dict)
    for c in CHECKS:
        if not isinstance(v.get(c), bool):
            fail(f"validated.{c} must be true or false")
    if status == "target" and not all(v[c] for c in CHECKS):
        fail("status target needs every [validated] check true")
    if status in ("boots", "target") and not (v["boot"] and v["storage"]):
        fail(f"status {status} needs validated.boot and validated.storage")
    return status


def kernel_problem(path, m):
    """kernel.package must be installed by one of the device's package lists, or the image would have no kernel."""
    lists = [ROOT / "software" / "common", ROOT / "software" / m["arch"],
             *[ROOT / "software" / "platform" / x for x in m["software"].get("platforms", [])],
             ROOT / "software" / m["software"]["variant"], path.parent]
    names = set()
    for d in lists:
        f = d / "packages.toml"
        if f.is_file():
            t = tomllib.loads(f.read_text())
            names |= {e.get("name") for e in t.get("package", []) if not e.get("planned")}
            for g in t.get("group", []):
                if not g.get("planned"):
                    names |= set(g.get("packages", []))
    if m["kernel"]["package"] not in names:
        return f"kernel.package {m['kernel']['package']!r} is not installed by any of: " + ", ".join(rel(d) for d in lists)
    return None


def plan_super(m):
    s = m["storage"]["super"]
    align = max(s["alignment"], BLOCK)
    reserve = up(LP_RESERVED + 2 * LP_GEOMETRY + 2 * s["metadata_slots"] * s["metadata_size"], align)
    root = up(m["layout"]["image_max_bytes"], align)
    verity = up(verity_bytes(root), align)
    keep = [(k["name"], up(k["size_bytes"], align)) for k in s["keep"]]
    slots = ("a", "b") if m["layout"]["mode"] == "ab" else ("a",)
    parts = (("root", root), ("verity", verity)) if m["layout"]["verity"] else (("root", root),)
    ours = [(f"ecp_{p}_{x}", sz) for x in slots for p, sz in parts]
    used = sum(sz for _, sz in keep) + sum(sz for _, sz in ours)
    usable = s["size_bytes"] - reserve
    p = {"kind": "android-super", "super_bytes": s["size_bytes"], "metadata_reserve": reserve, "usable": usable,
         "kept": keep, "ours": ours, "used": used, "free": usable - used, "problems": []}
    p["fits"] = p["free"] >= 0
    if not p["fits"]:
        p["problems"].append("the partitions do not fit in super")
        if m["layout"]["mode"] == "ab":
            one = used - sum(sz for _, sz in ours[2:])
            p["staged_free"] = usable - one
            p["staged_fits"] = usable - one >= 0
    return p


def repart_partitions(directory):
    """Label -> {SizeMinBytes, SizeMaxBytes} from the .conf files of a systemd-repart directory."""
    parts = {}
    for f in sorted(directory.glob("*.conf")):
        kv = {}
        for line in f.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith(("#", "[")) and "=" in line:
                k, _, v = line.partition("=")
                kv.setdefault(k.strip(), v.strip())
        if "Label" in kv:
            parts[kv["Label"]] = {k: size(kv[k]) for k in ("SizeMinBytes", "SizeMaxBytes") if k in kv}
    return parts


def plan_partitions(m):
    p = m["storage"]["partitions"]
    verity = m["layout"]["verity"]
    need = verity_bytes(m["layout"]["image_max_bytes"]) if verity else 0
    problems = []
    if m["layout"]["image_max_bytes"] > p["root_bytes"]:
        problems.append(f"the root image limit ({m['layout']['image_max_bytes']}) is larger than {p['root_name']} ({p['root_bytes']})")
    if verity and need > p["verity_bytes"]:
        problems.append(f"the hash tree ({need}) is larger than {p['verity_name']} ({p['verity_bytes']})")
    if p["data_bytes"] < p["data_min_bytes"]:
        problems.append(f"{p['data_name']} ({p['data_bytes']}) is smaller than the data volume minimum ({p['data_min_bytes']})")
    if m["boot"]["method"] == "lk2nd" and p.get("bootfs_name") and m["boot"].get("files_max_bytes", 0) > p["bootfs_bytes"]:
        problems.append(f"the kernel, device tree and initrd budget ({m['boot']['files_max_bytes']}) is larger than {p['bootfs_name']} ({p['bootfs_bytes']})")
    return {"kind": "android-partitions", "problems": problems, "fits": not problems, "space_ok": not problems,
            "bootfs": (p.get("bootfs_name", ""), p.get("bootfs_bytes", 0), p.get("bootfs_fs", "")), "hash_needed": need,
            "root": (p["root_name"], p["root_bytes"]), "verity": (p["verity_name"], p["verity_bytes"]),
            "data": (p["data_name"], p["data_bytes"], p["data_min_bytes"]), "boot": (p["boot_name"], m["boot"]["partition_bytes"])}


def plan_gpt(path, m):
    """Check the `system` layout of storage.gpt: the root slots against the image limit, the hash partitions against the roots."""
    from .gpt import layouts, verity_bytes as hash_area
    parts = layouts(m, m["codename"])["system"]
    roots = [p for p in parts if p["type"] == "root"]
    hashes = {p.get("verity_match", "root"): p for p in parts if p.get("verity") == "hash"}
    problems = []
    slots = {"ab": 2, "staged": 1, "single": 1}[m["layout"]["mode"]]
    if len(roots) != slots:
        problems.append(f"layout.mode {m['layout']['mode']} needs {slots} root partition(s) in storage.gpt.system, found {len(roots)}")
    unsized = [p["label"] for p in roots if p["max_bytes"] is None]
    if unsized:
        problems.append(f"root partition(s) without a size: {', '.join(unsized)}")
    root_size = min((p["max_bytes"] for p in roots if p["max_bytes"]), default=0)
    if m["layout"]["image_max_bytes"] > root_size:
        problems.append("layout.image_max_bytes is larger than the root slot")
    need = 0
    for p in parts:
        if p.get("verity") == "data" and p["max_bytes"]:
            need = max(need, hash_area(p["max_bytes"]))
            partner = hashes.get(p.get("verity_match", "root"))
            if partner["min_bytes"] is not None and partner["min_bytes"] < hash_area(p["max_bytes"]):
                problems.append(f"the hash partition {partner['label']} ({partner['min_bytes']}) is smaller than {p['label']} needs ({hash_area(p['max_bytes'])})")
    if m["layout"]["verity"] and not hashes:
        problems.append("layout.verity is true but storage.gpt.system has no verity hash partition")
    listing = [(p["label"] + ("" if p["max_bytes"] else " (minimum, grows)"), p["max_bytes"] or p["min_bytes"] or 0) for p in parts if p["min_bytes"] or p["max_bytes"]]
    return {"kind": "gpt-repart", "partitions": listing, "minimum_disk": sum(sz for _, sz in listing),
            "hash_needed": need, "image_max_bytes": m["layout"]["image_max_bytes"], "root_slot_bytes": root_size,
            "problems": problems, "fits": not problems}


def lpmake(m, p):
    s = m["storage"]["super"]
    args = ["lpmake", f"--device-size={s['size_bytes']}", f"--metadata-size={s['metadata_size']}",
            f"--metadata-slots={s['metadata_slots']}", f"--alignment={s['alignment']}",
            f"--group={s['group']}:{sum(sz for _, sz in p['ours'])}"]
    args += [f"--partition={n}:readonly:{sz}:{s['group']}" for n, sz in p["ours"]]
    if s["virtual_ab"]:
        args.append("--virtual-ab")
    args.append(f"--output=super_{m['codename']}.img")
    return " \\\n  ".join(args)


def main(args):
    argv = [a for a in args if not a.startswith("--")]
    flags = {a for a in args if a.startswith("--")}
    if len(argv) != 1 or flags - {"--json"}:
        fail("usage: scripts/charon plan CODENAME [--json]")
    path, m = load(argv[0])
    status = validate(path, m)
    kind = m["layout"]["kind"]
    missing = []
    if m["layout"]["image_max_bytes"] == 0:
        missing.append("layout.image_max_bytes")
    if kind == "android-super" and m["storage"]["super"]["size_bytes"] == 0:
        missing.append("storage.super.size_bytes")
    if kind == "android-partitions":
        p = m["storage"]["partitions"]
        missing += [f"storage.partitions.{k}" for k in ("root_bytes", "data_bytes") if p[k] == 0]
    if status == "template" or missing:
        print(f"{m['codename']}: not filled in (status {status}); set {', '.join(missing) or 'status'} from the device")
        return 1
    p = {"android-super": lambda: plan_super(m), "android-partitions": lambda: plan_partitions(m),
         "gpt-repart": lambda: plan_gpt(path, m)}[kind]()
    kp = kernel_problem(path, m)
    if kp:
        p["problems"].append(kp)
        p["fits"] = False
    if "--json" in flags:
        print(json.dumps(p, indent=2))
        return 0 if p["fits"] else 1
    print(f"{m['name']} ({m['codename']}), {m['arch']}, status {status}, {kind}, mode {m['layout']['mode']}")
    if kind == "android-partitions":
        print(f"  no repartitioning: the device's partitions are used as they are, one root slot (mode {m['layout']['mode']})")
        print(f"  root image       {gib(m['layout']['image_max_bytes'])} limit -> {p['root'][0]} ({gib(p['root'][1])})")
        if m["layout"]["verity"]:
            print(f"  hash tree        {gib(p['hash_needed'])} needed -> {p['verity'][0]} ({gib(p['verity'][1])})")
        else:
            print("  dm-verity        off (layout.verity = false)")
        print(f"  data volume      {p['data'][0]} ({gib(p['data'][1])}), minimum {gib(p['data'][2])}")
        if m["boot"]["method"] == "lk2nd":
            print(f"  second stage     lk2nd in {p['boot'][0]} ({p['boot'][1] / MIB:.0f} MiB); kernel, device tree and initrd on "
                  f"{p['bootfs'][0]} ({p['bootfs'][1] / MIB:.0f} MiB, {p['bootfs'][2]})")
        elif p["boot"][1]:
            print(f"  boot image       {p['boot'][0]}, {p['boot'][1] / MIB:.0f} MiB for the kernel and initrd")
        for line in p["problems"]:
            print(f"  PROBLEM: {line}")
        print(f"  partitions       {'fit' if p['space_ok'] else 'DO NOT FIT'}" + ("" if p["fits"] or not p["space_ok"] else "; the plan is not ready (see above)"))
    elif kind == "android-super":
        print(f"  super            {gib(p['super_bytes'])}")
        print(f"  LP metadata      {p['metadata_reserve'] / MIB:.0f} MiB")
        for n, sz in p["kept"]:
            print(f"  {n:<16} {gib(sz)}  (Android partition kept)")
        for n, sz in p["ours"]:
            print(f"  {n:<16} {gib(sz)}")
        print(f"  free in super    {gib(p['free'])}  ->  {'fits' if p['fits'] else 'DOES NOT FIT'}")
        if "staged_fits" in p:
            print(f"  one slot only    {gib(p['staged_free'])} free  ->  "
                  f"{'staged updates would fit' if p['staged_fits'] else 'still does not fit'}")
        for line in p["problems"]:
            print(f"  PROBLEM: {line}")
    else:
        for n, sz in p["partitions"]:
            print(f"  {n:<26} {gib(sz) if sz >= (1 << 30) else f'{sz / MIB:.0f} MiB'}")
        print(f"  smallest disk              {gib(p['minimum_disk'])} plus the partition table")
        print(f"  largest root image         {gib(p['image_max_bytes'])} (slot {gib(p['root_slot_bytes'])})")
        for line in p["problems"]:
            print(f"  PROBLEM: {line}")
        if not [x for x in p["problems"] if "kernel.package" not in x] and p["fits"]:
            print("  partition model is consistent")
    print("  validated        " + ", ".join(f"{c} {'yes' if m['validated'][c] else 'no'}" for c in CHECKS))
    if kind == "android-super" and p["fits"]:
        print("\nlpmake (not run; check the result with lpdump):\n  " + lpmake(m, p))
    return 0 if p["fits"] else 1



