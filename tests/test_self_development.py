from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

import unittest

from dw_engine.self_development import (
    EXPECTED_BRANCH,
    authorize_changed_paths,
    verify_owner_invocation,
)


def _git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, check=True,
                          capture_output=True, text=True).stdout.strip()


def _repo(tmp_path: Path) -> Path:
    root = tmp_path / "dw"
    root.mkdir()
    _git_init = subprocess.run(["git", "init", "-b", EXPECTED_BRANCH], cwd=root,
                               check=True, capture_output=True, text=True)
    _git(root, "config", "user.email", "test@example.invalid")
    _git(root, "config", "user.name", "DW tests")
    _git(root, "remote", "add", "origin", "https://github.com/denzumaru9/dw.git")
    (root / "README.md").write_text("test\n", encoding="utf-8")
    _git(root, "add", "README.md")
    _git(root, "commit", "-m", "initial")
    return root


class SelfDevelopmentPolicyTests(unittest.TestCase):
    def test_requires_explicit_owner_flag(self):
        with tempfile.TemporaryDirectory() as temp:
            root = _repo(Path(temp))
            with self.assertRaisesRegex(PermissionError, "--self-development"):
                verify_owner_invocation(root, explicit_flag=False)

    def test_requires_canonical_repo_branch_and_clean_tree(self):
        with tempfile.TemporaryDirectory() as temp:
            root = _repo(Path(temp))
            context = verify_owner_invocation(root, explicit_flag=True)
            self.assertEqual(context["repository"], "denzumaru9/dw")
            self.assertEqual(context["branch"], EXPECTED_BRANCH)
            (root / "dirty.txt").write_text("dirty", encoding="utf-8")
            with self.assertRaisesRegex(PermissionError, "clean"):
                verify_owner_invocation(root, explicit_flag=True)

    def test_allows_narrow_paths(self):
        for path in ("docs/SELF_DEVELOPMENT.md", "tests/test_self_development.py", "dw_engine/conversation.py"):
            with self.subTest(path=path):
                self.assertTrue(authorize_changed_paths([path])[0])

    def test_blocks_protected_or_unlisted_paths(self):
        blocked = (
            ".github/workflows/ci.yml", "dw_engine/brain/governance.py",
            "dw_engine/execution.py", "dw_engine/identity.py",
            "android/app/build.gradle.kts", "services/api/app.py", ".env",
            "pyproject.toml", "../outside.py", "/tmp/outside.py",
            "dw_engine/new_module.py", "docs/SECURITY_MODEL.md", "docs/DW_IDENTITY.md", "docs/security.md",
        )
        for path in blocked:
            with self.subTest(path=path):
                allowed, reason = authorize_changed_paths([path])
                self.assertFalse(allowed)
                self.assertTrue(reason)


if __name__ == "__main__":
    unittest.main()
