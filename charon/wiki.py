"""Render device manifests as Markdown pages for the Ersa Compute Platform wiki."""

import re
import tomllib
from pathlib import Path


def _read(path: Path) -> dict:
    with path.open("rb") as source:
        return tomllib.load(source)


def _cell(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def _table(headers: tuple[str, ...], rows: list[tuple[object, ...]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    lines.extend("| " + " | ".join(_cell(value) for value in row) + " |" for row in rows)
    return "\n".join(lines)


def _size(value: object) -> str:
    if not isinstance(value, int) or isinstance(value, bool):
        return str(value)
    for unit, scale in (("TiB", 1 << 40), ("GiB", 1 << 30), ("MiB", 1 << 20), ("KiB", 1 << 10)):
        if value >= scale:
            amount = value / scale
            return f"{amount:g} {unit}" if value % scale == 0 else f"{amount:.2f} {unit}"
    return f"{value} bytes"


def _field(rows: list[tuple[str, str]], label: str, data: dict, key: str, *, size: bool = False) -> None:
    if key in data and data[key] is not None:
        value = _size(data[key]) if size else data[key]
        if isinstance(value, bool):
            value = "yes" if value else "no"
        rows.append((label, f"`{value}`" if not size and not isinstance(data[key], bool) else str(value)))


def _bytes(value):
    from .disk import parse_size
    return _size(parse_size(value, "size"))


def _partitions(data: dict) -> list[tuple[str, str, str]]:
    storage = data.get("storage", {})
    layout = data.get("layout", {})
    kind = layout.get("kind")
    rows = []
    if kind == "gpt-repart":
        gpt = storage.get("gpt", {})
        slots = ("A", "B") if layout.get("mode") == "ab" else ("A",)
        rows.append(("ESP", _bytes(gpt["esp"]), "EFI boot files"))
        if "recovery" in gpt:
            rows.append(("Recovery", _bytes(gpt["recovery"]), "Recovery image"))
        for slot in slots:
            rows += [(f"Root {slot}", _bytes(gpt["root"]), "Read-only root image"),
                     (f"Verity {slot}", _bytes(gpt["verity"]), "Root hash tree")]
        rows.append(("Data", _bytes(gpt["data"]), "Persistent data (minimum)"))
    elif kind == "android-partitions":
        parts = storage.get("partitions", {})
        specs = (("root", "Root image"), ("verity", "Root hash tree"),
                 ("bootfs", "Boot files"), ("data", "Persistent data"), ("boot", "Boot loader"))
        for prefix, purpose in specs:
            name = parts.get(f"{prefix}_name")
            if name:
                rows.append((f"`{name}`", _size(parts[f"{prefix}_bytes"]) if f"{prefix}_bytes" in parts else "—", purpose))
        if "data_min_bytes" in parts and parts.get("data_name"):
            rows.append((f"`{parts['data_name']}` minimum", _size(parts["data_min_bytes"]), "Minimum persistent data"))
    elif kind == "android-super":
        super_part = storage.get("super", {})
        if "size_bytes" in super_part:
            rows.append(("`super`", _size(super_part["size_bytes"]), "Logical root slots"))
        for kept in super_part.get("keep", []):
            if "name" in kept:
                rows.append((f"`{kept['name']}`", _size(kept["size_bytes"]) if "size_bytes" in kept else "—", "Kept logical partition"))
        if "image_max_bytes" in layout:
            slots = ("A", "B") if layout.get("mode") == "ab" else ("",)
            rows.extend((f"Root slot {slot}".strip(), _size(layout["image_max_bytes"]), "Root image inside super") for slot in slots)
        data_part = storage.get("data", {})
        if "partition" in data_part:
            rows.append((f"`{data_part['partition']}`", "—", "Persistent data"))
    return rows


def _page(codename: str, data: dict, packages: dict | None) -> str:
    name = data.get("name", codename)
    lines = [f"# {name}", "", f"Device codename: `{codename}`."]
    if "status" in data:
        lines.append(f"Manifest status: **{data['status']}**. Hardware checks are listed under Validation.")
    summary = []
    _field(summary, "Architecture", data, "arch")
    _field(summary, "Shell variant", data.get("software", {}), "variant")
    if summary:
        lines += ["", _table(("Field", "Value"), summary)]

    boot = data.get("boot", {})
    boot_rows = []
    for label, key in (("Method", "method"), ("Second stage package", "second_stage_package"),
                       ("Initrd mode", "initrd"), ("Boot partition", "partition_bytes"),
                       ("Memory window", "ram_window_bytes"), ("Boot slots", "slotted_boot")):
        _field(boot_rows, label, boot, key, size=key.endswith("_bytes"))
    if "cmdline" in boot:
        boot_rows.append(("Kernel command line", "`" + " ".join(boot["cmdline"]) + "`"))
    if boot_rows:
        lines += ["", "## Boot", "", _table(("Field", "Value"), boot_rows)]

    layout = data.get("layout", {})
    layout_rows = []
    for label, key in (("Kind", "kind"), ("Mode", "mode"), ("Verity", "verity"),
                       ("Maximum root image", "image_max_bytes")):
        _field(layout_rows, label, layout, key, size=key.endswith("_bytes"))
    _field(layout_rows, "Disk capacity", data.get("storage", {}).get("gpt", {}), "disk_bytes", size=True)
    partitions = _partitions(data)
    if layout_rows or partitions:
        lines += ["", "## Disk layout", ""]
        if layout_rows:
            lines += [_table(("Field", "Value"), layout_rows), ""]
        if partitions:
            lines += [_table(("Partition", "Size", "Use"), partitions)]

    kernel = data.get("kernel", {})
    kernel_rows = []
    _field(kernel_rows, "Source", kernel, "source")
    _field(kernel_rows, "Package", kernel, "package")
    if kernel_rows:
        lines += ["", "## Kernel", "", _table(("Field", "Value"), kernel_rows)]

    software = data.get("software", {})
    software_paths = ["software/common"]
    if data.get("arch"):
        software_paths.append(f"software/{data['arch']}")
    if data.get("boot", {}).get("method"):
        software_paths.append(f"software/boot/{data['boot']['method']}")
    if data.get("security", {}).get("tpm", "none") != "none":
        software_paths.append(f"software/tpm/{data['security']['tpm']}")
    software_paths.extend(f"software/platform/{platform}" for platform in software.get("platforms", []))
    if software.get("variant"):
        software_paths.append(f"software/{software['variant']}")
    if packages is not None:
        software_paths.append(f"devices/{codename}/packages.toml")
    lines += ["", "## Software lists", ""]
    lines.extend(f"- `{path}`" for path in software_paths)

    validated = data.get("validated", {})
    if validated:
        rows = [(key.replace("_", " ").capitalize(), "yes" if value else "no — not tested")
                for key, value in validated.items()]
        lines += ["", "## Validation", "", _table(("Check", "Validated on hardware"), rows)]

    lines += ["", "## Build", ""]
    if data.get("status") == "template":
        lines.append("This manifest is a template and is not a build target. Fill and check it with "
                     f"`scripts/charon plan {codename}` before building.")
    elif not data.get("boot", {}).get("secure_boot", False):
        lines.append("Build blocked: this device has no signed boot-image path yet. Add and validate signing in its boot provider first.")
    else:
        lines.append(f"Check `scripts/charon plan {codename}`, then run `scripts/build {codename}`. "
                     f"Build outputs land in `out/{codename}/image/`.")
    lines.append("")
    return "\n".join(lines)


def _notes(text: str) -> str:
    """Nest hand-authored notes under a generated heading without altering fenced examples."""
    result = []
    fence = False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            fence = not fence
        if not fence:
            match = re.match(r"^(#{1,5}) (.*)$", line)
            if match:
                if len(match[1]) == 1:
                    continue  # NOTES.md may have its own title; the generated page has one already.
                if len(match[1]) == 2:
                    line = "#" + line
        result.append(line)
    return "\n".join(result).strip()


def _sources(data: dict) -> str:
    rows = []
    for name, source in data.get("sources", {}).items():
        if isinstance(source, dict):
            url = source.get("url", "")
            ref = source.get("ref", "")
            commit = source.get("commit", "")
            location = f"[{name}]({url})" if isinstance(url, str) and url.startswith(("https://", "http://")) else name
            rows.append((location, f"`{ref}`" if ref else "—", f"`{commit}`" if commit else "—"))
        else:
            rows.append((name, str(source), "—"))
    return _table(("Component", "Ref", "Commit"), rows) if rows else "No source pins recorded in the manifest."


def _port_page(codename: str, data: dict, packages: dict | None, notes: str = "") -> str:
    """A source-backed status page; never promote a planned manifest into a working port."""
    name, status = data.get("name", codename), data.get("status", "unknown")
    lines = [f"# {name} port", "", f"Device: `{codename}`. Manifest status: **{status}**.", ""]
    if status == "template":
        lines.append("**Build availability:** blocked. This manifest is an unverified template; no image or deployment is ready.")
    elif status == "planned":
        lines.append("**Build availability:** planned. The manifest must pass `charon plan` and the image must boot on hardware before this page can claim support.")
    elif status == "boots":
        lines.append("**Build availability:** boots on hardware according to the manifest; remaining validation checks are below.")
    elif status == "target":
        lines.append("**Build availability:** target according to the manifest's hardware validation checks.")
    else:
        lines.append("**Build availability:** unknown; inspect the manifest before building.")

    lines += ["", "## Current status", ""]
    rows = []
    for label, section, key in (("Architecture", data, "arch"), ("Software variant", data.get("software", {}), "variant"),
                                ("Boot method", data.get("boot", {}), "method"), ("Initrd", data.get("boot", {}), "initrd"),
                                ("Layout", data.get("layout", {}), "kind"), ("Slot mode", data.get("layout", {}), "mode"),
                                ("Delivery", data.get("delivery", {}), "method"), ("Kernel package", data.get("kernel", {}), "package")):
        value = section.get(key)
        rows.append((label, f"`{value}`" if value not in (None, "") else "not set"))
    lines.append(_table(("Field", "Manifest value"), rows))
    device_packages = []
    if packages:
        for group in packages.get("group", []):
            device_packages.extend((name, "planned" if group.get("planned") else "selected")
                                   for name in group.get("packages", []))
        device_packages.extend((item.get("name", "—"), "planned" if item.get("planned") else "selected")
                               for item in packages.get("package", []))
    lines += ["", "## Device packages", ""]
    lines.append(_table(("Package", "Manifest state"), device_packages) if device_packages
                 else "No device-specific packages are selected yet.")

    checks = data.get("validated", {})
    lines += ["", "## Hardware validation", ""]
    if checks:
        lines.append(_table(("Check", "Status"), [(key.replace("_", " ").capitalize(),
                    "passed" if value is True else "not validated") for key, value in checks.items()]))
    else:
        lines.append("No hardware validation checks recorded.")
    lines += ["", "An A/B layout is considered recovered only after the failed-boot and interrupted-update checks pass on this device."]

    lines += ["", "## Source revisions", "", _sources(data)]
    lines += ["", "## Build", ""]
    if status == "template":
        lines += ["The build is blocked until the manifest is completed from hardware evidence and its components are verified.", "",
                  f"`scripts/charon plan {codename}` currently fails intentionally, and `scripts/build {codename}` is unavailable."]
    elif not data.get("boot", {}).get("secure_boot", False):
        lines.append("The build is blocked because this device has no signed boot-image path. Implement and validate signing in its boot provider before building an OS image.")
    else:
        lines += [f"Inspect the plan with `scripts/charon plan {codename}`. If it passes, run "
                  f"`scripts/build {codename} --dry-run`, then `scripts/build {codename}`.",
                  f"The image output directory is `out/{codename}/image/`. These commands describe the build path; the validation table records what has actually run on hardware."]

    lines += ["", "## Deployment and updates", ""]
    delivery = data.get("delivery", {}).get("method", "")
    if status == "template":
        lines.append("No deployment procedure is available while the manifest is a template. Do not flash generated artifacts from it.")
    elif not data.get("boot", {}).get("secure_boot", False):
        lines.append("Deployment is blocked until a signed OS image can be built for this device.")
    elif delivery == "disk-image" and data.get("delivery", {}).get("writer") == "uuu":
        lines.append(f"After building, `scripts/charon deliver {codename}` prepares the UUU flash bundle under `flash/{codename}/`. "
                     "Review `FLASH.txt` and the partition layout before flashing.")
    elif delivery == "disk-image":
        lines.append(f"After building, `scripts/charon deliver {codename}` identifies the disk image and prints its installation path. "
                     "Check the target disk and hardware boot firmware before writing it.")
    elif delivery == "fastboot-bundle":
        lines.append(f"After building, `scripts/charon deliver {codename}` prepares flash files and instructions. "
                     "Review the generated instructions and device partition layout before flashing.")
    else:
        lines.append("A deployment provider has not been recorded.")
    mode = data.get("layout", {}).get("mode", "")
    if mode == "ab":
        lines.append("The manifest requests A/B root slots. OTA, boot selection and fallback remain unverified until the validation checks above pass.")
    elif mode:
        lines.append(f"The manifest requests `{mode}` root mode; inspect its update support before publishing an update.")

    if notes.strip():
        lines += ["", "## Investigation notes", "", _notes(notes)]
    return "\n".join(lines).rstrip() + "\n"


def render_ports(root: Path) -> dict[str, str]:
    """Return docs/ports pages from manifests and optional devices/DEVICE/NOTES.md."""
    pages = {}
    for manifest in sorted((root / "devices").glob("*/device.toml")):
        if manifest.parent.name.startswith("_"):
            continue
        codename = manifest.parent.name
        package_file = manifest.parent / "packages.toml"
        notes_file = manifest.parent / "NOTES.md"
        pages[f"docs/ports/{codename}.md"] = _port_page(
            codename, _read(manifest), _read(package_file) if package_file.is_file() else None,
            notes_file.read_text() if notes_file.is_file() else "")
    return pages


def write_ports(root: Path) -> list[Path]:
    """Refresh generated Markdown before the wiki converter discovers its pages."""
    written = []
    for relative, content in render_ports(root).items():
        destination = root / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        if not destination.is_file() or destination.read_text() != content:
            destination.write_text(content)
        written.append(destination)
    return written


def render_devices(root: Path) -> dict[str, str]:
    """Return wiki paths and Markdown generated from device manifests."""
    pages = {}
    rows = []
    for manifest in sorted((root / "devices").glob("*/device.toml")):
        if manifest.parent.name.startswith("_"):
            continue
        data = _read(manifest)
        codename = manifest.parent.name
        package_file = manifest.parent / "packages.toml"
        packages = _read(package_file) if package_file.is_file() else None
        pages[f"devices/{codename}.md"] = _page(codename, data, packages)
        rows.append((f"[{codename}]({codename}.md)", data.get("name", "—"),
                     data.get("status", "—"), data.get("arch", "—"),
                     data.get("software", {}).get("variant", "—"),
                     data.get("boot", {}).get("method", "—"),
                     data.get("layout", {}).get("kind", "—")))
    pages["devices/index.md"] = "\n".join(("# Ersa Compute Platform devices", "",
        "Hardware validation is listed on each device page.", "",
        _table(("Codename", "Name", "Status", "Architecture", "Shell variant", "Boot method", "Layout kind"), rows), ""))
    return pages
