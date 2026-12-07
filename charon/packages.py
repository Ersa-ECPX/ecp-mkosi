"""Render the layered package lists used by a device into mkosi fragments."""
import re
import tomllib

from .providers import load
from .registry import CharonError, registry

NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9+._-]*$")
CATEGORIES = ("kernel", "firmware", "boot", "hardware", "service")


def required(entry, field, where):
    value = entry.get(field)
    if not isinstance(value, str) or not value.strip():
        raise CharonError(f"{where}: {field} is required")
    return value


def package_name(value, where):
    if not isinstance(value, str) or not NAME.fullmatch(value):
        raise CharonError(f"{where}: invalid package name {value!r}")
    return value


def layers(dev):
    variant = dev.get("software.variant", str)
    platforms = dev.get("software.platforms", list, default=[])
    if not all(isinstance(x, str) for x in platforms):
        raise CharonError("software.platforms must be a list of names")
    boot_layers = dev.get("boot.layers", list, default=[])
    if not all(isinstance(name, str) and name and "/" not in name for name in boot_layers):
        raise CharonError("boot.layers must be a list of boot method names")
    paths = ["software/common", f"software/{dev.get('arch', str)}", f"software/boot/{dev.get('boot.method', str)}"]
    paths += [f"software/boot/{name}" for name in boot_layers]
    tpm = dev.get("security.tpm", str, default="none")
    if tpm != "none":
        paths.append(f"software/tpm/{tpm}")
    paths += [f"software/platform/{name}" for name in platforms]
    paths += [f"software/{variant}", f"devices/{dev.codename}"]
    for rel in paths:
        if not (dev.root / rel / "packages.toml").is_file():
            raise CharonError(f"{rel}/packages.toml does not exist (listed by devices/{dev.codename}/device.toml)")
    return paths


def entries(data, rel):
    result = []
    for item in data.get("package", []):
        where = f"{rel} [[package]] {item.get('name', '?')}"
        for field in ("name", "source", "group", "why"):
            required(item, field, where)
        if item["group"] not in CATEGORIES:
            raise CharonError(f"{where}: group must be one of {', '.join(CATEGORIES)}")
        result.append(item)
    for group in data.get("group", []):
        where = f"{rel} [[group]] {group.get('name', '?')}"
        for field in ("name", "source", "why"):
            required(group, field, where)
        names = group.get("packages")
        if not isinstance(names, list) or not names:
            raise CharonError(f"{where}: packages must be a non-empty list")
        result.extend({"name": name, "source": group["source"], "planned": group.get("planned", False)} for name in names)
    seen = set()
    for item in result:
        name = package_name(item["name"], rel)
        item["provider"] = registry.get("source", item["source"])
        if name in seen:
            raise CharonError(f"{rel}: {name} is listed twice")
        seen.add(name)
    return result


def fragment(data, rel):
    pk = entries(data, rel)
    removed = data.get("remove", [])
    names = {item["name"] for item in pk}
    for item in removed:
        name = package_name(required(item, "name", f"{rel} [[remove]]"), rel)
        required(item, "why", f"{rel} [[remove]] {name}")
        if name in names:
            raise CharonError(f"{rel}: {name} is both installed and removed")
    extensions = data.get("extension", [])
    for item in extensions:
        for field in ("name", "image", "why"):
            required(item, field, f"{rel} [[extension]]")
    live = [item for item in pk if not item.get("planned")]
    out = [f"# Generated from {rel}/packages.toml by charon. Do not edit."]
    body = []
    if live:
        body.append("Packages=" + "\n         ".join(item["name"] for item in live))
    if removed:
        body.append("RemovePackages=" + "\n         ".join(item["name"] for item in sorted(removed, key=lambda item: item["name"])))
    if body:
        out += ["[Content]", *body]
    for provider in registry.providers["source"].values():
        note = provider.note
        if note:
            selected = [item["name"] for item in live if isinstance(item["provider"], provider)]
            if selected:
                out.append(f"# {note}: " + ", ".join(selected))
    planned = [item["name"] for item in pk if item.get("planned")]
    if planned:
        out.append("# PLANNED, not installed: " + ", ".join(planned))
    if extensions:
        out.append("# System extensions built elsewhere, not installed here: " +
                   ", ".join(f"{item['name']} ({item['image']})" for item in extensions))
    return "\n".join(out) + "\n", pk


def render(dev):
    load()
    result = {}
    owner = {}
    for rel in layers(dev):
        src = dev.root / rel / "packages.toml"
        try:
            data = tomllib.loads(src.read_text())
        except tomllib.TOMLDecodeError as error:
            raise CharonError(f"{src}: {error}") from None
        if data.get("schema") != 1:
            raise CharonError(f"{src}: unsupported schema")
        content, pk = fragment(data, rel)
        for item in pk:
            name = item["name"]
            if name in owner and not item.get("planned") and not owner[name][1]:
                raise CharonError(f"{name} is listed in both {owner[name][0]} and {rel.rsplit('/', 1)[-1]}")
            owner[name] = (rel.rsplit("/", 1)[-1], bool(item.get("planned")))
        result[f"{rel}/mkosi.conf.d/10-packages.conf"] = content
    return result
