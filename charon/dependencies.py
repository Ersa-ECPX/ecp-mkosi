"""Ensure the source repositories listed in ersa.dependencies exist locally."""
import json
import subprocess
import sys
from pathlib import Path

from .registry import CharonError


def repositories(root: Path):
    manifest = root / "ersa.dependencies"
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise CharonError(f"cannot read {manifest}: {error}") from error
    if not isinstance(data, dict) or data.get("schema") != 1 or not isinstance(data.get("repositories"), list):
        raise CharonError(f"{manifest}: expected schema 1 with a repositories list")
    seen = set()
    result = []
    for index, entry in enumerate(data["repositories"], 1):
        if not isinstance(entry, dict) or not isinstance(entry.get("url"), str) or not entry["url"] or not isinstance(entry.get("path"), str):
            raise CharonError(f"{manifest}: repository {index} needs a url and path")
        relative = Path(entry["path"])
        if relative.is_absolute() or not relative.parts or any(part in (".", "..") for part in relative.parts):
            raise CharonError(f"{manifest}: repository {index} has an unsafe path: {entry['path']!r}")
        destination = root / relative
        if not destination.resolve().is_relative_to(root.resolve()):
            raise CharonError(f"{manifest}: repository {index} points outside this checkout: {entry['path']!r}")
        if relative in seen:
            raise CharonError(f"{manifest}: duplicate repository path {entry['path']!r}")
        seen.add(relative)
        result.append((entry["url"], destination, relative))
    return result


def ensure(root: Path, update: bool = False):
    """Clone missing repositories; leave existing work alone unless update is explicit."""
    for url, destination, relative in repositories(root):
        if destination.exists():
            valid = subprocess.run(["git", "-C", str(destination), "rev-parse", "--is-inside-work-tree"],
                                   capture_output=True, text=True)
            if not destination.is_dir() or not (destination / ".git").exists() or valid.returncode != 0 or valid.stdout.strip() != "true":
                raise CharonError(f"{relative} exists but is not a git checkout; move it aside or correct ersa.dependencies")
            print(f"[sources] Using {relative}", file=sys.stderr, flush=True)
            if update:
                print(f"[sources] Fast-forwarding {relative}", file=sys.stderr, flush=True)
                try:
                    subprocess.run(["git", "-C", str(destination), "pull", "--ff-only"], check=True)
                except subprocess.CalledProcessError as error:
                    raise CharonError(f"could not fast-forward {relative}; inspect the checkout") from error
            continue
        destination.parent.mkdir(parents=True, exist_ok=True)
        print(f"[sources] Cloning {url} into {relative}", file=sys.stderr, flush=True)
        try:
            subprocess.run(["git", "clone", url, str(destination)], check=True)
        except subprocess.CalledProcessError as error:
            raise CharonError(f"could not clone {relative} from ersa.dependencies") from error
