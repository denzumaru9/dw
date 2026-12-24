from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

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


def test_self_development_requires_explicit_owner_flag(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    with pytest.raises(PermissionError, match="--self-development"):
        verify_owner_invocation(root, explicit_flag=False)


def test_self_development_requires_canonical_repo_branch_and_clean_tree(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    context = verify_owner_invocation(root, explicit_flag=True)
    assert context["repository"] == "denzumaru9/dw"
    assert context["branch"] == EXPECTED_BRANCH
    (root / "dirty.txt").write_text("dirty", encoding="utf-8")
    with pytest.raises(PermissionError, match="clean"):
        verify_owner_invocation(root, explicit_flag=True)


@pytest.mark.parametrize("path", [
    "docs/SELF_DEVELOPMENT.md",
    "tests/test_self_development.py",
    "dw_engine/conversation.py",
])
def test_self_development_allows_narrow_paths(path: str) -> None:
    assert authorize_changed_paths([path])[0] is True


@pytest.mark.parametrize("path", [
    ".github/workflows/ci.yml",
    "dw_engine/brain/governance.py",
    "dw_engine/execution.py",
    "dw_engine/identity.py",
    "android/app/build.gradle.kts",
    "services/api/app.py",
    ".env",
    "pyproject.toml",
    "../outside.py",
    "/tmp/outside.py",
    "dw_engine/new_module.py",
])
def test_self_development_blocks_protected_or_unlisted_paths(path: str) -> None:
    allowed, reason = authorize_changed_paths([path])
    assert allowed is False
    assert reason
