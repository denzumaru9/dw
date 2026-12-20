import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from deterministic_worker import TaskError, apply_next_task


class DeterministicWorkerTests(unittest.TestCase):
    def make_repo(self, root):
        subprocess.run(["git", "init", "-q", str(root)], check=True)
        subprocess.run(["git", "-C", str(root), "config", "user.email", "worker@example.invalid"], check=True)
        subprocess.run(["git", "-C", str(root), "config", "user.name", "Worker Test"], check=True)
        source = root / "engineering_memory.py"
        source.write_text("VALUE = 1\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(root), "add", "engineering_memory.py"], check=True)
        return source

    def test_applies_one_exact_predefined_patch_without_ai(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = self.make_repo(root)
            manifest = root / "tasks.json"
            manifest.write_text(json.dumps({"tasks": [{
                "id": "test-exact-patch", "path": "engineering_memory.py",
                "before": "VALUE = 1", "after": "VALUE = 2",
                "expected_occurrences": 1,
            }]}), encoding="utf-8")
            result = apply_next_task(root, manifest)
            self.assertEqual("applied", result["status"])
            self.assertEqual("VALUE = 2\n", source.read_text(encoding="utf-8"))

    def test_skips_already_applied_task(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = self.make_repo(root)
            source.write_text("VALUE = 2\n", encoding="utf-8")
            manifest = root / "tasks.json"
            manifest.write_text(json.dumps({"tasks": [{
                "id": "already-done", "path": "engineering_memory.py",
                "before": "VALUE = 1", "after": "VALUE = 2",
            }]}), encoding="utf-8")
            self.assertEqual("no_pending_task", apply_next_task(root, manifest)["status"])

    def test_rejects_paths_outside_allowlist(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make_repo(root)
            manifest = root / "tasks.json"
            manifest.write_text(json.dumps({"tasks": [{
                "id": "unsafe", "path": "../outside.py", "before": "x", "after": "y",
            }]}), encoding="utf-8")
            with self.assertRaises(TaskError):
                apply_next_task(root, manifest)

    def test_rejects_ambiguous_replacement(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = self.make_repo(root)
            source.write_text("VALUE = 1\nVALUE = 1\n", encoding="utf-8")
            manifest = root / "tasks.json"
            manifest.write_text(json.dumps({"tasks": [{
                "id": "ambiguous", "path": "engineering_memory.py",
                "before": "VALUE = 1", "after": "VALUE = 2",
                "expected_occurrences": 1,
            }]}), encoding="utf-8")
            with self.assertRaises(TaskError):
                apply_next_task(root, manifest)


if __name__ == "__main__":
    unittest.main()
