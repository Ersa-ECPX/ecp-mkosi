"""The platform's own defaults (ecp.toml): the release, the distribution, the locale, the build settings and foundation's image defaults."""
import json
import re
import tomllib

from .device import ROOT
from .registry import CharonError

VERSION_FORMAT = re.compile(r"^[0-9A-Za-z][0-9A-Za-z._+~-]*$")
ID_FORMAT = re.compile(r"^[a-z][a-z0-9-]*$")
WORD = re.compile(r"^[A-Za-z0-9._:/@+-]+$")

# every key the build reads: name -> (type, pattern the string must match in full)
KEYS = {
    "release.version": (str, VERSION_FORMAT),
    "platform.id": (str, ID_FORMAT),
    "distribution.name": (str, WORD), "distribution.release": (str, WORD),
    "distribution.tools_name": (str, WORD), "distribution.tools_release": (str, WORD),
    "locale.language": (str, WORD), "locale.keymap": (str, WORD),
    "build.mkosi_version": (str, WORD), "build.work_dir": (str, re.compile(r"^/[^\s]*$")),
    "build.min_free_gib": (int, None), "build.rpm_container": (str, WORD),
}


class Settings:
    def __init__(self, data, path):
        self.data, self.path = data, path

    def get(self, key):
        node = self.data
        for part in key.split("."):
            if not isinstance(node, dict) or part not in node:
                raise CharonError(f"{self.path}: {key} is required")
            node = node[part]
        return node

    @property
    def foundation(self):
        return self.data.get("foundation", {})


def foundation_schema(root):
    """{key: type name} of foundation's configuration keys, from its checkout, or None when there is no checkout."""
    found = {}
    for path in sorted((root / "foundation" / "data" / "config" / "schema.d").glob("*.json")):
        data = json.loads(path.read_text())
        for name, spec in (data.get("keys", data)).items():
            if isinstance(spec, dict) and "type" in spec:
                found[name] = spec["type"]
    return found or None


def load(root=ROOT):
    path = root / "ecp.toml"
    if not path.is_file():
        raise CharonError(f"{path} not found: it holds the release and the platform defaults")
    try:
        settings = Settings(tomllib.loads(path.read_text()), path)
    except tomllib.TOMLDecodeError as error:
        raise CharonError(f"{path}: {error}") from None
    for key, (kind, pattern) in KEYS.items():
        value = settings.get(key)
        if not isinstance(value, kind) or isinstance(value, bool):
            raise CharonError(f"{path}: {key} must be {kind.__name__}")
        if pattern is not None and not pattern.match(value):
            raise CharonError(f"{path}: {value!r} is not a usable {key}")
        if kind is int and value < 1:
            raise CharonError(f"{path}: {key} must be positive")
    schema = foundation_schema(root)
    for name, value in settings.foundation.items():
        if isinstance(value, (dict, list)) or (isinstance(value, str) and "\n" in value):
            raise CharonError(f"{path}: foundation.{name} must be a boolean, a number or a one-line string")
        if schema is None:
            continue       # no foundation checkout (a build checks the dependencies first, so there is one)
        if name not in schema:
            raise CharonError(f"{path}: foundation has no configuration key {name!r}")
        expected = {"boolean": bool, "integer": int, "string": str}[schema[name]]
        if not isinstance(value, expected) or (expected is int and isinstance(value, bool)):
            raise CharonError(f"{path}: foundation.{name} must be {schema[name]}")
    return settings


def mkosi_fragment(settings):
    """The mkosi settings the platform defaults stand for."""
    g = settings.get
    return "\n".join([
        "[Distribution]", f"Distribution={g('distribution.name')}", f"Release={g('distribution.release')}", "",
        "[Output]", f"ImageId={g('platform.id')}", "",
        "[Content]", f"Locale={g('locale.language')}", f"Keymap={g('locale.keymap')}", "",
        "[Build]", f"ToolsTreeDistribution={g('distribution.tools_name')}", f"ToolsTreeRelease={g('distribution.tools_release')}", "",
        "[Config]", f"MinimumVersion={g('build.mkosi_version')}", ""])


def foundation_defaults(settings):
    """foundation's image defaults: systemd-style key=value lines, the layer below the administrator's settings."""
    lines = [f"{name}={str(value).lower() if isinstance(value, bool) else value}" for name, value in settings.foundation.items()]
    return "\n".join(lines) + "\n"
