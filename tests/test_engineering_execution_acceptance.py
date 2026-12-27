"""Acceptance tests for the real task-scoped patch execution path."""
from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

from dw_engine.contracts import Task
from dw_engine.execution import ExecutionDenied, execute_task_patches
from dw_engine.patches import FilePatch, sha256_text


class EngineeringExecutionAcceptanceTests(unittest.TestCase):
    def make_repo(self, root: Path) -> None:
        subprocess.run(["git", "init", "-q"], cwd=root, check=True, timeout=10)
        (root / "src").mkdir()
        (root / "src" / "module.py").write_text("VALUE = 1\n", encoding="utf-8")

    def test_authorized_patch_executes_against_real_git_repository(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.make_repo(root)
            target = root / "src" / "module.py"
            patch = FilePatch("src/module.py", sha256_text(target.read_text()), "VALUE = 2\n")
            changed = execute_task_patches(
                root, Task("update-value", "Update value", allowed_paths=("src/*.py",)),
                [patch],
            )
            self.assertEqual(changed, ["src/module.py"])
            self.assertEqual(target.read_text(encoding="utf-8"), "VALUE = 2\n")

    def test_stale_precondition_blocks_entire_patch_set_before_any_write(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.make_repo(root)
            first = root / "src" / "module.py"
            second = root / "src" / "second.py"
            second.write_text("VALUE = 10\n", encoding="utf-8")
            patches = [
                FilePatch("src/module.py", sha256_text(first.read_text()), "VALUE = 2\n"),
                FilePatch("src/second.py", "0" * 64, "VALUE = 20\n"),
            ]
            with self.assertRaisesRegex(RuntimeError, "Stale patch precondition"):
                execute_task_patches(
                    root, Task("two-file-change", "Change two files", allowed_paths=("src/*.py",)),
                    patches,
                )
            self.assertEqual(first.read_text(encoding="utf-8"), "VALUE = 1\n")
            self.assertEqual(second.read_text(encoding="utf-8"), "VALUE = 10\n")

    def test_path_escape_is_denied_before_writing(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.make_repo(root)
            outside = root.parent / (root.name + "-escape.py")
            patch = FilePatch("../" + outside.name, "__DW_NEW_FILE__", "unsafe = True\n")
            with self.assertRaises(ExecutionDenied):
                execute_task_patches(
                    root, Task("escape", "Try path escape", allowed_paths=("src/*",)),
                    [patch],
                )
            self.assertFalse(outside.exists())

    def test_symlink_target_is_denied(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.make_repo(root)
            outside = root.parent / (root.name + "-outside.py")
            outside.write_text("SAFE = True\n", encoding="utf-8")
            try:
                try:
                    (root / "src" / "linked.py").symlink_to(outside)
                except (OSError, NotImplementedError):
                    self.skipTest("Symlinks are unavailable on this runner.")
                patch = FilePatch("src/linked.py", sha256_text("SAFE = True\n"), "SAFE = False\n")
                with self.assertRaises(Exception):
                    execute_task_patches(
                        root, Task("symlink", "Try symlink target", allowed_paths=("src/*.py",)),
                        [patch],
                    )
                self.assertEqual(outside.read_text(encoding="utf-8"), "SAFE = True\n")
            finally:
                outside.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
