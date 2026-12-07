"""Check a kernel .config against device.toml requirements."""
from pathlib import Path

from .registry import CharonError


def check(dev, config):
    path = Path(config)
    if not path.is_file():
        raise CharonError(f"kernel config {path} does not exist")
    fragments = []
    platforms = dev.get("software.platforms", list, default=[])
    fragments += [dev.root / "software/kernel/platform" / name / "platform.config" for name in platforms]
    fragments += [dev.dir / "device.config", dev.root / "software/kernel/common/ecp.config"]
    required = []
    seen = {}
    for fragment in fragments:
        if not fragment.exists():
            continue
        for line in fragment.read_text().splitlines():
            line = line.strip()
            if line.startswith("CONFIG_") and "=" in line:
                key, value = line.split("=", 1)
                seen[key] = value
                required.append(line)
            elif line.startswith("# CONFIG_") and line.endswith(" is not set"):
                key = line[2:-11]
                seen[key] = "n"
    required = [f"{key}={value}" for key, value in seen.items()]
    values = {}
    for line in path.read_text(errors="replace").splitlines():
        if line.startswith("CONFIG_") and "=" in line:
            key, value = line.split("=", 1)
            values[key] = value
        elif line.startswith("# CONFIG_") and line.endswith(" is not set"):
            values[line[2:-11]] = "n"
    errors = []
    for item in required:
        key, wanted = item.split("=", 1)
        actual = values.get(key, "n")
        if actual != wanted:
            errors.append(f"{key}: required {wanted}, found {actual}")
    if errors:
        raise CharonError(f"{path}: kernel configuration check failed:\n  " + "\n  ".join(errors))
    print(f"{dev.codename}: kernel config OK ({len(required)} requirements)")
