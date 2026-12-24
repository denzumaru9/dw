"""Narrow owner-invoked policy for DW's controlled self-development experiment.

This module validates scope only. It grants no access to secrets, CI,
deployment, authentication, production services, or repository administration.
"""
from __future__ import annotations

import subprocess
from pathlib import Path, PurePosixPath

EXPECTED_REPOSITORY = "denzumaru9/dw"
EXPECTED_BRANCH = "feat/controlled-self-development-mode-ci"
_BLOCKED_FILES = frozenset({
    "dw_engine/identity.py", "dw_engine/execution.py", "dw_engine/patches.py",
    "dw_engine/paths.py", "dw_engine/contracts.py", "dw_engine/autonomy.py",
    "dw_engine/quality.py", "dw_engine/validation.py", "dw_engine/review.py",
    "dw_engine/runtime.py", "dw_engine/pipeline.py", "dw_engine/workflow.py",
    "dw_engine/runner.py", "dw_engine/terminal_runner.py",
    "dw_engine/brain/governance.py", "dw_engine/brain/controller.py",
    "dw_engine/brain/contracts.py", "gemini_runner.py", "llm_provider.py",
    "docs/SECURITY_MODEL.md", "docs/SECURITY_BASELINE.md",
    "docs/DW_PERMISSION_MATRIX.md", "docs/PROJECT_RULES.md", "docs/DW_IDENTITY.md",
    "pyproject.toml", "requirements.txt", "requirements-dev.txt", "uv.lock",
    "poetry.lock", "pnpm-lock.yaml", "package-lock.json", "yarn.lock",
})
_BLOCKED_PARTS = frozenset({
    ".github", ".git", ".dw", "android", "services", "infra", "deploy",
    "deployment", "auth", "authentication", "authorization", "security",
    "secrets", "secret", "credentials", "identity", "governance", "policy",
    "permissions", "access_control", "crypto", "cryptography",
})
_ALLOWED_ENGINE_FILES = frozenset({
    "dw_engine/clarification.py", "dw_engine/conversation.py",
    "dw_engine/evolution.py", "dw_engine/knowledge.py",
    "dw_engine/reasoning.py", "dw_engine/search.py",
})


def _git(root: Path, *args: str) -> str:
    result = subprocess.run(["git", *args], cwd=root, capture_output=True,
                            text=True, check=True, timeout=15)
    return result.stdout.strip()


def verify_owner_invocation(repository: Path, *, explicit_flag: bool) -> dict:
    """Require explicit CLI opt-in, canonical origin, dedicated branch and clean source."""
    root = Path(repository).resolve(strict=True)
    if explicit_flag is not True:
        raise PermissionError("Controlled self-development requires --self-development.")
    remote = _git(root, "config", "--get", "remote.origin.url")
    normalized = remote.removesuffix(".git").rstrip("/")
    if normalized not in {
        f"https://github.com/{EXPECTED_REPOSITORY}",
        f"git@github.com:{EXPECTED_REPOSITORY}",
        f"ssh://git@github.com/{EXPECTED_REPOSITORY}",
    }:
        raise PermissionError("Self-development is restricted to the canonical DW repository.")
    branch = _git(root, "branch", "--show-current")
    if branch != EXPECTED_BRANCH:
        raise PermissionError(f"Self-development must run from {EXPECTED_BRANCH}; current branch is {branch or 'detached'}.")
    if _git(root, "status", "--porcelain", "--untracked-files=all"):
        raise PermissionError("Source checkout must be clean before creating an isolated worktree.")
    return {"repository": EXPECTED_REPOSITORY, "branch": branch,
            "base_commit": _git(root, "rev-parse", "HEAD"), "owner_flag": True,
            "source_root": str(root)}


def verify_worktree_context(worktree: Path, context: dict) -> None:
    """Bind the internal generation context to a detached worktree of the clean owner checkout."""
    root = Path(worktree).resolve(strict=True)
    if not isinstance(context, dict) or context.get("owner_flag") is not True:
        raise PermissionError("Missing owner-authorized self-development context.")
    if context.get("repository") != EXPECTED_REPOSITORY or context.get("branch") != EXPECTED_BRANCH:
        raise PermissionError("Self-development context is not bound to the canonical repository and dedicated branch.")
    source = Path(str(context.get("source_root", ""))).resolve(strict=True)
    if source == root:
        raise PermissionError("Self-development generation must use a separate disposable worktree, not the source checkout.")
    source_remote = _git(source, "config", "--get", "remote.origin.url").removesuffix(".git").rstrip("/")
    if source_remote not in {
        f"https://github.com/{EXPECTED_REPOSITORY}",
        f"git@github.com:{EXPECTED_REPOSITORY}",
        f"ssh://git@github.com/{EXPECTED_REPOSITORY}",
    }:
        raise PermissionError("Owner source checkout is not the canonical DW repository.")
    if _git(source, "branch", "--show-current") != EXPECTED_BRANCH:
        raise PermissionError("Owner source checkout is no longer on the authorized branch.")
    if _git(source, "rev-parse", "HEAD") != context.get("base_commit"):
        raise PermissionError("Owner source checkout HEAD changed after authorization.")
    if _git(source, "status", "--porcelain", "--untracked-files=all"):
        raise PermissionError("Owner source checkout became dirty after authorization.")
    if _git(root, "rev-parse", "--show-toplevel") != str(root):
        raise PermissionError("Self-development target is not a Git worktree root.")
    if _git(root, "rev-parse", "HEAD") != context.get("base_commit"):
        raise PermissionError("Disposable worktree does not match the authorized base commit.")
    if _git(root, "branch", "--show-current"):
        raise PermissionError("Self-development worktree must be detached from all branches.")
    if _git(root, "status", "--porcelain", "--untracked-files=all"):
        raise PermissionError("Disposable worktree must be clean before generation.")
    source_common = Path(_git(source, "rev-parse", "--git-common-dir"))
    worktree_common = Path(_git(root, "rev-parse", "--git-common-dir"))
    if not source_common.is_absolute():
        source_common = (source / source_common).resolve()
    if not worktree_common.is_absolute():
        worktree_common = (root / worktree_common).resolve()
    if source_common.resolve() != worktree_common.resolve():
        raise PermissionError("Disposable worktree is not linked to the authorized source repository.")


def authorize_changed_paths(paths: list[str]) -> tuple[bool, str]:
    """Fail closed unless every generated path is inside the experiment allowlist."""
    if not paths:
        return False, "No changed paths were supplied."
    for raw in paths:
        candidate = PurePosixPath(raw)
        if candidate.is_absolute() or not candidate.parts or ".." in candidate.parts:
            return False, f"Unsafe path rejected: {raw}"
        parts = {part.lower().replace("-", "_") for part in candidate.parts}
        if parts & _BLOCKED_PARTS or raw in _BLOCKED_FILES:
            return False, f"Protected path rejected: {raw}"
        if candidate.parts[0] == "docs" and any(
            term in candidate.name.lower()
            for term in ("security", "identity", "permission", "governance", "policy", "auth", "credential", "secret")
        ):
            return False, f"Protected policy documentation path rejected: {raw}"
        if candidate.parts[0] in {"docs", "tests"}:
            continue
        if raw in _ALLOWED_ENGINE_FILES:
            continue
        return False, f"Path is outside the controlled self-development allowlist: {raw}"
    return True, "All changed paths are within the controlled allowlist."
