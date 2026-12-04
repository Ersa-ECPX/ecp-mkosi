"""A device: its device.toml, with lookups that fail with the field's name instead of a KeyError."""
import tomllib
from pathlib import Path

from .registry import CharonError, registry

ROOT = Path(__file__).resolve().parent.parent


class Device:
    def __init__(self, codename, root=ROOT):
        self.codename = codename
        self.root = Path(root)
        self.dir = self.root / "devices" / codename
        src = self.dir / "device.toml"
        if not src.is_file():
            raise CharonError(f"{src} not found")
        try:
            self.data = tomllib.loads(src.read_text())
        except tomllib.TOMLDecodeError as e:
            raise CharonError(f"{src}: {e}") from None

    # Everything a device produces lives under out/<codename>/: config/ (rendered mkosi settings), image/ (the disk image and the
    # installer medium), root/ (the root profile: the files an update or a boot image is made from).
    @property
    def out(self):
        return self.root / "out" / self.codename

    @property
    def config_dir(self):
        return self.out / "config"

    def output_dir(self, kind):
        return self.out / kind

    def get(self, field, kind=None, default=...):
        node = self.data
        for part in field.split("."):
            if not isinstance(node, dict) or part not in node:
                if default is not ...:
                    return default
                raise CharonError(f"devices/{self.codename}/device.toml: {field} is required")
            node = node[part]
        if kind is not None and (not isinstance(node, kind) or (kind is int and isinstance(node, bool))):
            raise CharonError(f"devices/{self.codename}/device.toml: {field} must be {kind.__name__}")
        return node

    def provider(self, kind):
        value = self.get(registry.kinds[kind].selector)
        if isinstance(value, list):
            return [registry.get(kind, name) for name in value]
        if not isinstance(value, str):
            raise CharonError(f"{registry.kinds[kind].selector} must be a string or list of strings")
        return registry.get(kind, value)


def all_devices(root=ROOT):
    return sorted(p.parent.name for p in (root / "devices").glob("*/device.toml") if not p.parent.name.startswith("_"))
