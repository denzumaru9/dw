from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from dw_engine.contracts import Task
from dw_engine.execution import ExecutionDenied, execute_task_patches
from dw_engine.patches import FilePatch, sha256_text
from dw_engine.self_development import verify_owner_invocation, verify_worktree_context


def make_dw_repo(root: Path) -> Path:
    (root / "dw_engine" / "brain").mkdir(parents=True)
    (root / ".github" / "workflows").mkdir(parents=True)
    (root / "dw_engine" / "identity.py").write_text("IDENTITY = True\n", encoding="utf-8")
    (root / "dw_engine" / "execution.py").write_text("# execution marker\n", encoding="utf-8")
    (root / "dw_engine" / "conversation.py").write_text("VALUE = 1\n", encoding="utf-8")
    (root / "gemini_runner.py").write_text("# generator marker\n", encoding="utf-8")
    (root / ".github" / "workflows" / "autonomous-dev.yml").write_text("name: test\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q", "-b", "feat/controlled-self-development-mode", str(root)], check=True)
    subprocess.run(["git", "-C", str(root), "config", "user.email", "test@example.invalid"], check=True)
    subprocess.run(["git", "-C", str(root), "config", "user.name", "Test"], check=True)
    subprocess.run(["git", "-C", str(root), "remote", "add", "origin",
                    "https://github.com/denzumaru9/dw.git"], check=True)
    subprocess.run(["git", "-C", str(root), "add", "."], check=True)
    subprocess.run(["git", "-C", str(root), "commit", "-qm", "baseline"], check=True)
    return root / "dw_engine" / "conversation.py"


class SelfDevelopmentExecutionTests(unittest.TestCase):
    def test_allowlisted_patch_runs_only_in_verified_detached_worktree(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            source_root = base / "dw"
            source = make_dw_repo(source_root)
            context = verify_owner_invocation(source_root, explicit_flag=True)
            worktree = base / "worktree"
            subprocess.run(["git", "-C", str(source_root), "worktree", "add",
                            "--detach", str(worktree), context["base_commit"]], check=True)
            try:
                target = worktree / "dw_engine" / "conversation.py"
                old = target.read_text(encoding="utf-8")
                task = Task(id="selfdev", title="Change conversation value",
                            allowed_paths=("dw_engine/conversation.py",), risk="normal")
                item = FilePatch("dw_engine/conversation.py", sha256_text(old), "VALUE = 2\n")
                env = {
                    "DW_SELF_DEVELOPMENT_MODE": "true",
                    "DW_SELF_DEVELOPMENT_CONTEXT": json.dumps(context, sort_keys=True, separators=(",", ":")),
                }
                with patch.dict(os.environ, env):
                    changed = execute_task_patches(worktree, task, [item],
                                                   self_development_context=context)
                self.assertEqual(changed, ["dw_engine/conversation.py"])
                self.assertEqual(target.read_text(encoding="utf-8"), "VALUE = 2\n")
                self.assertEqual(source.read_text(encoding="utf-8"), "VALUE = 1\n")
            finally:
                subprocess.run(["git", "-C", str(source_root), "worktree", "remove",
                                "--force", str(worktree)], check=True)


    def test_source_checkout_cannot_be_used_as_generation_worktree(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "dw"
            make_dw_repo(root)
            context = verify_owner_invocation(root, explicit_flag=True)
            with self.assertRaisesRegex(PermissionError, "separate disposable worktree"):
                verify_worktree_context(root, context)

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
            base = Path(temp)
            source_root = base / "dw"
            make_dw_repo(source_root)
            context = verify_owner_invocation(source_root, explicit_flag=True)
            worktree = base / "worktree"
            subprocess.run(["git", "-C", str(source_root), "worktree", "add",
                            "--detach", str(worktree), context["base_commit"]], check=True)
            try:
                target = worktree / "dw_engine" / "conversation.py"
                old = target.read_text(encoding="utf-8")
                task = Task(id="selfdev", title="Change conversation value",
                            allowed_paths=("dw_engine/conversation.py",), risk="normal")
                item = FilePatch("dw_engine/conversation.py", sha256_text(old), "VALUE = 2\n")
                with patch.dict(os.environ, {}, clear=True):
                    with self.assertRaisesRegex(ExecutionDenied, "trusted runner marker"):
                        execute_task_patches(worktree, task, [item], self_development_context=context)
            finally:
                subprocess.run(["git", "-C", str(source_root), "worktree", "remove",
                                "--force", str(worktree)], check=True)

    def test_protected_path_is_denied_even_with_context(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            source_root = base / "dw"
            make_dw_repo(source_root)
            context = verify_owner_invocation(source_root, explicit_flag=True)
            worktree = base / "worktree"
            subprocess.run(["git", "-C", str(source_root), "worktree", "add",
                            "--detach", str(worktree), context["base_commit"]], check=True)
            try:
                target = worktree / "dw_engine" / "identity.py"
                old = target.read_text(encoding="utf-8")
                task = Task(id="selfdev", title="Change identity",
                            allowed_paths=("dw_engine/identity.py",), risk="normal")
                item = FilePatch("dw_engine/identity.py", sha256_text(old), "IDENTITY = False\n")
                env = {
                    "DW_SELF_DEVELOPMENT_MODE": "true",
                    "DW_SELF_DEVELOPMENT_CONTEXT": json.dumps(context, sort_keys=True, separators=(",", ":")),
                }
                with patch.dict(os.environ, env):
                    with self.assertRaises(ExecutionDenied):
                        execute_task_patches(worktree, task, [item],
                                              self_development_context=context)
            finally:
                subprocess.run(["git", "-C", str(source_root), "worktree", "remove",
                                "--force", str(worktree)], check=True)


if __name__ == "__main__":
    unittest.main()
