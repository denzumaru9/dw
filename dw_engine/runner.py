"""Isolated local runner for DW's owner-authorized self-development experiment."""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import uuid
from pathlib import Path
from urllib.parse import urlparse


def _git(root: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True,
                          timeout=60, check=check)


def state_directory(repository: Path) -> Path:
    """Return a stable, private state directory keyed to the repository identity."""
    root = Path(repository).resolve(strict=True)
    remote = _git(root, "config", "--get", "remote.origin.url", check=False).stdout.strip()
    identity = remote or str(root)
    digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:16]
    repo_name = remote.rstrip("/").rsplit("/", 1)[-1].removesuffix(".git") if remote else root.name
    slug = re.sub(r"[^a-zA-Z0-9._-]+", "-", repo_name)[:40] or "target"
    base = Path.home() / ".dw" / "targets" / f"{slug}-{digest}"
    base.mkdir(parents=True, exist_ok=True, mode=0o700)
    if base.is_symlink():
        raise RuntimeError("DW state directory cannot be a symbolic link.")
    os.chmod(base, 0o700)
    resolved = base.resolve(strict=True)
    if root == resolved or root in resolved.parents:
        raise RuntimeError("DW state directory must be outside the target checkout.")
    return resolved


def resolve_memory_path(repository: Path, memory_path: Path | None = None) -> Path:
    root = Path(repository).resolve(strict=True)
    state = state_directory(root)
    candidate = Path(memory_path).expanduser() if memory_path is not None else Path("memory.sqlite3")
    if not candidate.is_absolute():
        candidate = state / candidate
    if candidate.exists() and candidate.is_symlink():
        raise RuntimeError("DW memory database cannot be a symbolic link.")
    resolved = candidate.resolve()
    if root == resolved or root in resolved.parents:
        raise RuntimeError("DW memory must be stored outside the target checkout.")
    resolved.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if memory_path is None or not Path(memory_path).expanduser().is_absolute():
        os.chmod(resolved.parent, 0o700)
    return resolved


def run_external(repository: Path, task: str, memory_path: Path | None = None) -> dict:
    """Generate and review in a disposable worktree; return a patch artifact, never apply it."""
    from .execution import is_dw_repository, is_repository_root
    from .memory import EngineeringMemory
    from .workflow import generate

    root = Path(repository).resolve(strict=True)
    if not is_repository_root(root):
        raise RuntimeError("External target must be the root of an existing Git repository.")
    if is_dw_repository(root):
        raise RuntimeError("DW self-modification is disabled in external-target mode; use the separate controlled owner-authorized self-development flow.")
    if not isinstance(task, str) or not task.strip() or len(task) > 4000:
        raise ValueError("Task must contain 1–4000 characters.")
    status = _git(root, "status", "--porcelain", "--untracked-files=all").stdout
    if status.strip():
        raise RuntimeError("External target must have a clean working tree; commit or stash existing changes first.")

    state = state_directory(root)
    memory = resolve_memory_path(root, memory_path)
    journal = EngineeringMemory(memory)
    run_id = uuid.uuid4().hex
    worktrees = state / "worktrees"
    worktrees.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(worktrees, 0o700)
    worktree = worktrees / run_id
    artifacts = state / "artifacts"
    artifacts.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(artifacts, 0o700)
    patch_path = artifacts / f"{run_id}.patch"
    report_path = artifacts / f"{run_id}.json"

    head = _git(root, "rev-parse", "HEAD").stdout.strip()
    journal.append("external_run_started", {
        "run_id": run_id, "target_identity_sha256": hashlib.sha256(
            (_git(root, "config", "--get", "remote.origin.url", check=False).stdout.strip() or str(root)).encode()
        ).hexdigest(), "base_commit": head, "task": task[:1000],
    })
    added = False
    failure = None
    try:
        _git(root, "worktree", "add", "--detach", str(worktree), head)
        added = True
        result = generate(worktree, memory, task=task, run_id=run_id)
        diff = subprocess.run(["git", "diff", "--binary", "HEAD", "--"], cwd=worktree,
                              capture_output=True, check=True, timeout=60).stdout
        if not diff:
            raise RuntimeError("Accepted generation produced no exportable patch.")
        fd = os.open(patch_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(diff)
            stream.flush()
            os.fsync(stream.fileno())
        payload = {
            "schema": 1, "run_id": run_id, "status": "reviewed_patch_ready",
            "target": root.name, "base_commit": head, "diff_sha256": result["diff_sha256"],
            "changed_paths": result["changed_paths"], "reviewed_paths": result["reviewed_paths"],
            "patch_file": str(patch_path), "applied": False, "committed": False, "pushed": False,
        }
        journal.append("external_run_reviewed", {
            "run_id": run_id, "base_commit": head, "diff_sha256": result["diff_sha256"],
            "changed_paths": result["changed_paths"], "reviewed_paths": result["reviewed_paths"],
        })
    except Exception as exc:
        failure = f"{type(exc).__name__}: {str(exc)[:1200]}"
        payload = {"schema": 1, "run_id": run_id, "status": "blocked",
                   "target": root.name, "base_commit": head, "error": failure,
                   "applied": False, "committed": False, "pushed": False}
        journal.append("external_run_blocked", {"run_id": run_id, "base_commit": head, "error": failure})
    finally:
        if added:
            _git(root, "worktree", "remove", "--force", str(worktree), check=False)
            _git(root, "worktree", "prune", check=False)

    fd = os.open(report_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        json.dump(payload, stream, indent=2, ensure_ascii=False)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    journal.verify()
    if failure:
        raise RuntimeError(f"External runner blocked: {failure}. Run report: {report_path}")
    return {**payload, "report_file": str(report_path), "memory_file": str(memory)}


def run_self_development(repository: Path, task: str, memory_path: Path | None = None) -> dict:
    """Run only on explicit owner invocation, in a detached disposable worktree, exporting a patch."""
    from .execution import is_dw_repository, is_repository_root
    from .memory import EngineeringMemory
    from .self_development import verify_owner_invocation
    from .workflow import generate

    root = Path(repository).resolve(strict=True)
    if not is_repository_root(root) or not is_dw_repository(root):
        raise RuntimeError("Self-development requires the root of the canonical DW Git repository.")
    owner_context = verify_owner_invocation(root, explicit_flag=True)
    if not isinstance(task, str) or not task.strip() or len(task) > 4000:
        raise ValueError("Task must contain 1–4000 characters.")
    if os.getenv("DW_EXTERNAL_AI_ENABLED", "false").strip().lower() not in {"0", "false", "no", "off"}:
        raise RuntimeError("Self-development requires DW_EXTERNAL_AI_ENABLED=false.")
    if os.getenv("DW_CODING_PROVIDER", "local").strip().lower() != "local":
        raise RuntimeError("Self-development only permits the explicitly local coding provider.")
    endpoint = os.getenv("DW_LOCAL_MODEL_URL", "").strip()
    parsed = urlparse(endpoint)
    if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost", "::1"} or parsed.port is None or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise RuntimeError("Self-development requires a loopback-only DW_LOCAL_MODEL_URL.")
    if not parsed.path.endswith("/chat/completions"):
        raise RuntimeError("Self-development requires a local chat-completions endpoint.")

    state = state_directory(root)
    memory = resolve_memory_path(root, memory_path)
    journal = EngineeringMemory(memory)
    run_id = uuid.uuid4().hex
    worktrees = state / "self-development-worktrees"
    worktrees.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(worktrees, 0o700)
    worktree = worktrees / run_id
    artifacts = state / "self-development-artifacts"
    artifacts.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(artifacts, 0o700)
    patch_path = artifacts / f"{run_id}.patch"
    report_path = artifacts / f"{run_id}.json"
    head = owner_context["base_commit"]
    journal.append("self_development_started", {
        "run_id": run_id, "base_commit": head, "branch": owner_context["branch"],
        "task_sha256": hashlib.sha256(task.encode("utf-8")).hexdigest(),
        "owner_flag": True, "isolated_worktree": True,
    })
    added = False
    failure = None
    payload = {}
    try:
        _git(root, "worktree", "add", "--detach", str(worktree), head)
        added = True
        result = generate(worktree, memory, task=task, run_id=run_id,
                          self_development_context=owner_context)
        diff = subprocess.run(["git", "diff", "--binary", "HEAD", "--"], cwd=worktree,
                              capture_output=True, check=True, timeout=60).stdout
        if not diff:
            raise RuntimeError("Validated self-development produced no exportable diff.")
        fd = os.open(patch_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(diff)
            stream.flush()
            os.fsync(stream.fileno())
        payload = {
            "schema": 1, "run_id": run_id, "status": "validated_patch_ready",
            "repository": owner_context["repository"], "branch": owner_context["branch"],
            "base_commit": head, "diff_sha256": result["diff_sha256"],
            "changed_paths": result["changed_paths"], "validation": result["validation"],
            "quality": result["quality"], "patch_file": str(patch_path),
            "applied": False, "committed": False, "pushed": False,
            "merged": False, "deployed": False,
        }
        journal.append("self_development_validated", {
            "run_id": run_id, "base_commit": head, "diff_sha256": result["diff_sha256"],
            "changed_paths": result["changed_paths"], "patch_file": str(patch_path),
        })
    except Exception as exc:
        failure = f"{type(exc).__name__}: {str(exc)[:1200]}"
        payload = {"schema": 1, "run_id": run_id, "status": "blocked",
                   "base_commit": head, "error": failure, "applied": False,
                   "committed": False, "pushed": False, "merged": False, "deployed": False}
        journal.append("self_development_blocked", {"run_id": run_id, "base_commit": head, "error": failure})
    finally:
        if added:
            _git(root, "worktree", "remove", "--force", str(worktree), check=False)
            _git(root, "worktree", "prune", check=False)

    fd = os.open(report_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        json.dump(payload, stream, indent=2, ensure_ascii=False)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    journal.verify()
    if failure:
        raise RuntimeError(f"Self-development blocked: {failure}. Run report: {report_path}")
    return {**payload, "report_file": str(report_path), "memory_file": str(memory)}
