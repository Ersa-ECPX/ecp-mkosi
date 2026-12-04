"""Render device manifests as Markdown pages for the Ersa Compute Platform wiki."""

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


def _partitions(data: dict) -> list[tuple[str, str, str]]:
    storage = data.get("storage", {})
    layout = data.get("layout", {})
    kind = layout.get("kind")
    rows = []
    if kind == "gpt-repart":
        gpt = storage.get("gpt", {})
        specs = (("esp_bytes", "ESP", "EFI boot files"),
                 ("recovery_bytes", "Recovery", "Recovery image"),
                 ("root_slot_bytes", "Root", "Read-only root image"),
                 ("verity_slot_bytes", "Verity", "Root hash tree"),
                 ("data_min_bytes", "Data", "Persistent data (minimum)"))
        for key, name, purpose in specs:
            if key not in gpt:
                continue
            slots = ("A", "B") if layout.get("mode") == "ab" and key in ("root_slot_bytes", "verity_slot_bytes") else ("",)
            rows.extend((f"{name} {slot}".strip(), _size(gpt[key]), purpose) for slot in slots)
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

    lines += ["", "## Build", "", f"Run `scripts/build {codename}`. Build outputs land in `out/{codename}/image/`.", ""]
    return "\n".join(lines)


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
