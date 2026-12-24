from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from dw_engine.contracts import Task
from dw_engine.execution import ExecutionDenied, execute_task_patches
from dw_engine.patches import FilePatch, sha256_text


def make_dw_repo(root: Path) -> Path:
    (root / "dw_engine" / "brain").mkdir(parents=True)
    (root / ".github" / "workflows").mkdir(parents=True)
    (root / "dw_engine" / "identity.py").write_text("IDENTITY = True\n", encoding="utf-8")
    (root / "dw_engine" / "execution.py").write_text("# execution marker\n", encoding="utf-8")
    (root / "dw_engine" / "conversation.py").write_text("VALUE = 1\n", encoding="utf-8")
    (root / "gemini_runner.py").write_text("# generator marker\n", encoding="utf-8")
    (root / ".github" / "workflows" / "autonomous-dev.yml").write_text("name: test\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(["git", "-C", str(root), "add", "."], check=True)
    subprocess.run(["git", "-C", str(root), "-c", "user.email=test@example.invalid",
                    "-c", "user.name=Test", "commit", "-qm", "baseline"], check=True)
    return root / "dw_engine" / "conversation.py"


class SelfDevelopmentExecutionTests(unittest.TestCase):
    def test_allowlisted_patch_runs_only_with_trusted_runner_marker(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = make_dw_repo(root)
            old = source.read_text(encoding="utf-8")
            task = Task(id="selfdev", title="Change conversation value",
                        allowed_paths=("dw_engine/conversation.py",), risk="normal")
            patch_item = FilePatch("dw_engine/conversation.py", sha256_text(old), "VALUE = 2\n")
            with patch.dict(os.environ, {"DW_SELF_DEVELOPMENT_MODE": "true"}):
                changed = execute_task_patches(root, task, [patch_item], self_development_context=True)
            self.assertEqual(changed, ["dw_engine/conversation.py"])
            self.assertEqual(source.read_text(encoding="utf-8"), "VALUE = 2\n")

    def test_self_repository_stays_blocked_without_context(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = make_dw_repo(root)
            old = source.read_text(encoding="utf-8")
            task = Task(id="selfdev", title="Change conversation value",
                        allowed_paths=("dw_engine/conversation.py",), risk="normal")
            item = FilePatch("dw_engine/conversation.py", sha256_text(old), "VALUE = 2\n")
            with self.assertRaises(ExecutionDenied):
                execute_task_patches(root, task, [item])

    def test_context_without_runner_marker_is_denied(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = make_dw_repo(root)
            old = source.read_text(encoding="utf-8")
            task = Task(id="selfdev", title="Change conversation value",
                        allowed_paths=("dw_engine/conversation.py",), risk="normal")
            item = FilePatch("dw_engine/conversation.py", sha256_text(old), "VALUE = 2\n")
            with patch.dict(os.environ, {}, clear=True):
                with self.assertRaisesRegex(ExecutionDenied, "trusted runner marker"):
                    execute_task_patches(root, task, [item], self_development_context=True)

    def test_protected_path_is_denied_even_with_context(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = make_dw_repo(root)
            target = root / "dw_engine" / "identity.py"
            old = target.read_text(encoding="utf-8")
            task = Task(id="selfdev", title="Change identity",
                        allowed_paths=("dw_engine/identity.py",), risk="normal")
            item = FilePatch("dw_engine/identity.py", sha256_text(old), "IDENTITY = False\n")
            with patch.dict(os.environ, {"DW_SELF_DEVELOPMENT_MODE": "true"}):
                with self.assertRaises(ExecutionDenied):
                    execute_task_patches(root, task, [item], self_development_context=True)


if __name__ == "__main__":
    unittest.main()
