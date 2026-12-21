import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from charon.dependencies import ensure, repositories
from charon.registry import CharonError


class Dependencies(unittest.TestCase):
    def manifest(self, root, entries):
        (root / "ersa.dependencies").write_text(json.dumps({"schema": 1, "repositories": entries}))

    def test_clones_to_declared_path_and_reuses_checkout(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source.git"
            subprocess.run(["git", "init", "--bare", "-q", str(source)], check=True)
            self.manifest(root, [{"url": str(source), "path": "sources/one"}])
            ensure(root)
            checkout = root / "sources/one"
            self.assertTrue((checkout / ".git").is_dir())
            # A checkout can have local work. Ensuring dependencies must leave it alone.
            (checkout / "local-work").write_text("keep me")
            ensure(root)
            self.assertEqual((checkout / "local-work").read_text(), "keep me")

    def test_refuses_occupied_or_unsafe_paths(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "occupied").mkdir()
            self.manifest(root, [{"url": "https://example.invalid/repo.git", "path": "occupied"}])
            with self.assertRaisesRegex(CharonError, "not a git checkout"):
                ensure(root)
            for path in ("../outside", "/tmp/outside", "."):
                self.manifest(root, [{"url": "https://example.invalid/repo.git", "path": path}])
                with self.assertRaises(CharonError):
                    repositories(root)


if __name__ == "__main__":
    unittest.main()
