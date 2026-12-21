"""Trim the systemd initrd of a device by the lists in its device.toml ([boot] initrd_remove, initrd_modules, initrd_zstd_level).

  charon initrd provider CODENAME INPUT OUTPUT

INPUT is the split initrd from mkosi (a zstd archive, then a cpio archive of kernel modules); OUTPUT is one zstd stream. Fails if a kept
program loses a shared library or a kept module loses a dependency. Devices with a first-stage initrd do not use it.
"""
import fnmatch
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

from .device import ROOT


def fail(msg):
    print(f"charon initrd: {msg}", file=sys.stderr)
    sys.exit(1)


class Entry:
    __slots__ = ("ino", "mode", "uid", "gid", "nlink", "mtime", "devmajor", "devminor", "rdevmajor", "rdevminor", "name", "data")


def parse_newc(buf):
    """-> (entries, bytes consumed). Stops after the TRAILER of the first archive."""
    out, pos = [], 0
    while pos + 110 <= len(buf) and buf[pos:pos + 6] == b"070701":
        f = [int(buf[pos + 6 + 8 * i:pos + 14 + 8 * i], 16) for i in range(13)]
        e = Entry()
        e.ino, e.mode, e.uid, e.gid, e.nlink, e.mtime = f[0], f[1], f[2], f[3], f[4], f[5]
        size = f[6]
        e.devmajor, e.devminor, e.rdevmajor, e.rdevminor, nsz = f[7], f[8], f[9], f[10], f[11]
        e.name = buf[pos + 110:pos + 110 + nsz - 1].decode("utf-8", "surrogateescape")
        p = (pos + 110 + nsz + 3) & ~3
        e.data = buf[p:p + size]
        pos = (p + size + 3) & ~3
        if e.name == "TRAILER!!!":
            return out, pos
        e.name = e.name.removeprefix("./").lstrip("/")
        out.append(e)
    return out, pos


def unlink_hardlinks(entries):
    """Give every name of a hard-linked file its own copy of the data and nlink 1."""
    data = {}
    for e in entries:
        key = (e.devmajor, e.devminor, e.ino)
        if e.nlink > 1 and (e.mode & 0o170000) == 0o100000 and e.data:
            data[key] = e.data
    for e in entries:
        key = (e.devmajor, e.devminor, e.ino)
        if e.nlink > 1 and (e.mode & 0o170000) == 0o100000:
            e.data = data.get(key, e.data)
            e.nlink = 1


def write_newc(entries):
    out = bytearray()
    inode = 1
    for e in entries + [None]:
        if e is None:
            name, mode, data, nlink, uid, gid, mtime, rmaj, rmin = "TRAILER!!!", 0, b"", 1, 0, 0, 0, 0, 0
        else:
            name, mode, data, nlink, uid, gid, mtime, rmaj, rmin = e.name, e.mode, e.data, 1 if (e.mode & 0o170000) != 0o040000 else 2, e.uid, e.gid, e.mtime, e.rdevmajor, e.rdevminor
        raw = name.encode("utf-8", "surrogateescape") + b"\0"
        out += b"070701" + b"".join(b"%08X" % v for v in (inode if e else 0, mode, uid, gid, nlink, mtime, len(data), 0, 0, rmaj, rmin, len(raw), 0))
        out += raw
        out += b"\0" * (-(110 + len(raw)) % 4)
        out += data
        out += b"\0" * (-len(data) % 4)
        inode += 1
    return bytes(out)


def split_initrd(path):
    """The base initrd (decompressed) and the rest, which is a plain cpio archive."""
    try:
        from compression import zstd
    except ImportError:
        fail("Python 3.14 (compression.zstd) is required to read the initrd")
    raw = path.read_bytes()
    if raw[:4] != b"\x28\xb5\x2f\xfd":
        fail(f"{path} does not start with a zstd archive")
    d = zstd.ZstdDecompressor()
    base = d.decompress(raw)
    rest = d.unused_data.lstrip(b"\0")        # the second archive follows after padding
    return base, rest


def is_symlink(e):
    return (e.mode & 0o170000) == 0o120000


def resolves(entries_by_name, path, target, depth=0):
    """Does the symlink at `path` point at an entry that exists?"""
    if depth > 16:
        return False
    if target.startswith("/"):
        full = posixpath.normpath(target.lstrip("/"))
    else:
        full = posixpath.normpath(posixpath.join(posixpath.dirname(path), target))
    parts = full.split("/")
    for i in range(1, len(parts) + 1):
        prefix = "/".join(parts[:i])
        e = entries_by_name.get(prefix)
        if e is not None and is_symlink(e) and i < len(parts):
            return resolves(entries_by_name, prefix, e.data.decode(), depth + 1) and \
                posixpath.normpath("/".join([posixpath.join(posixpath.dirname(prefix), e.data.decode())] + parts[i:])) in entries_by_name
    e = entries_by_name.get(full)
    if e is None:
        return False
    if is_symlink(e):
        return resolves(entries_by_name, full, e.data.decode(), depth + 1)
    return True


def removed(name, patterns):
    return any(fnmatch.fnmatchcase(name, p) or name.startswith(p.rstrip("/") + "/") for p in patterns)


def elf_needed(path):
    r = subprocess.run(["readelf", "-d", str(path)], capture_output=True, text=True)
    return re.findall(r"\(NEEDED\)\s+Shared library: \[([^\]]+)\]", r.stdout)


def main(argv):
    if len(argv) != 3:
        fail("usage: charon initrd provider CODENAME INPUT OUTPUT")
    codename, src, dst = argv[0], Path(argv[1]), Path(argv[2])
    m = tomllib.loads((ROOT / "devices" / codename / "device.toml").read_text())
    boot = m["boot"]
    patterns = list(boot.get("initrd_remove", []))
    patterns += [x for x in os.environ.get("ECP_INITRD_EXTRA_REMOVE", "").split("\n") if x]   # for tests only
    keep_modules = {x.replace("-", "_") for x in boot.get("initrd_modules", [])}
    level = int(boot.get("initrd_zstd_level", 19))
    if not shutil.which("readelf") or not shutil.which("depmod") or not shutil.which("zstd"):
        fail("readelf, depmod and zstd are required")

    base_raw, rest = split_initrd(src)
    base, _ = parse_newc(base_raw)
    mods, _ = parse_newc(rest) if rest else ([], 0)
    unlink_hardlinks(base)
    before = sum(len(e.data) for e in base)

    kept = [e for e in base if not removed(e.name, patterns)]
    # drop symlinks that now point at nothing, repeatedly
    while True:
        by = {e.name: e for e in kept}
        gone = [e for e in kept if is_symlink(e) and not resolves(by, e.name, e.data.decode())]
        if not gone:
            break
        names = {e.name for e in gone}
        kept = [e for e in kept if e.name not in names]
    by = {e.name: e for e in kept}

    # every kept ELF file must find the libraries it names
    libnames = {posixpath.basename(n) for n, e in by.items() if (e.mode & 0o170000) in (0o100000, 0o120000)
                and re.search(r"\.so(\.|$)", posixpath.basename(n))}
    problems = {}
    with tempfile.TemporaryDirectory() as tmp:
        for i, (n, e) in enumerate(sorted(by.items())):
            if (e.mode & 0o170000) != 0o100000 or e.data[:4] != b"\x7fELF":
                continue
            f = Path(tmp) / f"f{i}"
            f.write_bytes(e.data)
            miss = [lib for lib in elf_needed(f) if lib not in libnames]
            if miss:
                problems[n] = miss
    if problems:
        print("charon initrd: these kept files name shared libraries that are not in the initrd:", file=sys.stderr)
        for n, miss in sorted(problems.items())[:40]:
            print(f"  {n}: {', '.join(miss)}", file=sys.stderr)
        fail("add the files to boot.initrd_remove too, or stop removing the library")

    # the kernel modules: the ones asked for and what they depend on
    new_mods = []
    if mods:
        mbn = {e.name: e for e in mods}
        dep = next((e for e in mods if e.name.endswith("/modules.dep")), None)
        if dep is None:
            fail("the modules archive has no modules.dep")
        libdir = dep.name.rsplit("/", 1)[0]
        deps = {}
        for line in dep.data.decode().splitlines():
            path, _, rest_ = line.partition(":")
            deps[path.strip()] = rest_.split()
        def stem(p):
            return posixpath.basename(p).split(".ko")[0].replace("-", "_")
        want = {p for p in deps if stem(p) in keep_modules}
        missing = keep_modules - {stem(p) for p in want}
        if missing:
            fail(f"modules in boot.initrd_modules that are not in the initrd's modules archive: {', '.join(sorted(missing))}")
        todo = list(want)
        absent = {}
        while todo:
            cur = todo.pop()
            for d in deps.get(cur, []):
                if f"{libdir}/{d}" not in mbn:
                    absent.setdefault(d, []).append(posixpath.basename(cur))
                elif d not in want:
                    want.add(d)
                    todo.append(d)
        if absent:
            for d, who in sorted(absent.items()):
                print(f"charon initrd: {posixpath.basename(d)} is needed by {', '.join(sorted(set(who)))} but is not in the initrd's modules", file=sys.stderr)
            fail("add these modules to boot.initrd_modules in device.toml so that mkosi includes them (it does not follow dependencies that "
                 "modules.dep knows by symbol)")
        with tempfile.TemporaryDirectory() as tmp:
            version = libdir.rsplit("/", 1)[-1]
            tree = Path(tmp) / "usr/lib/modules" / version
            for p in sorted(want):
                e = mbn.get(f"{libdir}/{p}")
                if e is None:
                    fail(f"{p} is in modules.dep but not in the archive")
                (tree / p).parent.mkdir(parents=True, exist_ok=True)
                (tree / p).write_bytes(e.data)
            for aux in ("modules.order", "modules.builtin", "modules.builtin.modinfo"):
                if f"{libdir}/{aux}" in mbn:
                    (tree / aux).write_bytes(mbn[f"{libdir}/{aux}"].data)
            # kmod builds differ: /lib/modules or /usr/lib/modules
            os.symlink("usr/lib", Path(tmp) / "lib")
            r = subprocess.run(["depmod", "-b", tmp, "-a", version], capture_output=True, text=True)
            if r.returncode != 0:
                fail("depmod failed: " + r.stderr.strip()[:300])
            def mk(name, mode, data=b""):
                e = Entry()
                e.ino = e.nlink = 1
                e.mode = mode
                e.uid = e.gid = 0
                e.mtime = 0
                e.devmajor = e.devminor = e.rdevmajor = e.rdevminor = 0
                e.name = name
                e.data = data
                return e
            seen = set()
            for path in sorted(tree.rglob("*"), key=lambda q: (len(q.parts), str(q))):
                rel = f"usr/lib/modules/{version}/{path.relative_to(tree)}"
                parts = rel.split("/")
                for i in range(1, len(parts)):
                    d = "/".join(parts[:i])
                    if d not in seen:
                        seen.add(d)
                        new_mods.append(mk(d, 0o040755))
                if path.is_file():
                    new_mods.append(mk(rel, 0o100644, path.read_bytes()))
            keep_names = {e.name for e in new_mods}
            if "usr/lib/modules" not in keep_names:
                new_mods.insert(0, mk("usr/lib/modules", 0o040755))
    else:
        print("charon initrd: note: the initrd has no modules archive", file=sys.stderr)

    payload = write_newc(kept) + write_newc(new_mods)
    r = subprocess.run(["zstd", f"-{level}", "--ultra" if level > 19 else "-q", "-q", "-c"], input=payload, capture_output=True)
    if r.returncode != 0:
        fail("zstd failed: " + r.stderr.decode()[:200])
    dst.write_bytes(r.stdout)
    print(f"charon initrd: base {before / 2**20:.0f} -> {sum(len(e.data) for e in kept) / 2**20:.0f} MiB unpacked "
          f"({len(base) - len(kept)} entries removed), modules {len(mods and [e for e in mods if e.name.endswith('.ko')])} -> "
          f"{len([e for e in new_mods if e.name.endswith('.ko')])}; {src.stat().st_size / 2**20:.1f} MiB -> {len(r.stdout) / 2**20:.1f} MiB "
          f"(zstd -{level})")


