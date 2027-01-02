"""Durable, privacy-aware project checkpoints and context recovery.

This module stores explicit project state; it never guesses missing facts or
executes recovery actions. Callers must supply freshly observed repository and
roadmap state when checking a checkpoint for drift.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import tempfile
from typing import Any, Mapping


DEFAULT_CHECKPOINT_PATH = ".dw/context/checkpoint.json"
SCHEMA_VERSION = 1
_REQUIRED_SECTIONS = (
    "project",
    "goal",
    "roadmap",
    "implementation",
    "integration",
    "git",
    "validation",
    "decisions",
    "permissions",
    "next_tasks",
    "unknowns",
)
_SENSITIVE_KEY_PARTS = (
    "secret", "token", "password", "api_key", "credential",
    "private_key", "access_key",
)


class CheckpointError(ValueError):
    """Raised when a checkpoint is unsafe, incomplete, or malformed."""


@dataclass(frozen=True)
class RecoveryReport:
    """Checkpoint plus discrepancies against freshly observed live state."""

    checkpoint: dict[str, Any]
    mismatches: tuple[str, ...]

    @property
    def safe_to_resume(self) -> bool:
        return not self.mismatches


def _validate_json_value(value: Any, path: str = "checkpoint") -> None:
    if value is None or isinstance(value, (str, int, float, bool)):
        return
    if isinstance(value, list):
        for index, item in enumerate(value):
            _validate_json_value(item, f"{path}[{index}]")
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise CheckpointError(f"{path}: object keys must be strings.")
            normalized = key.lower().replace("-", "_")
            if any(part in normalized for part in _SENSITIVE_KEY_PARTS):
                raise CheckpointError(
                    f"{path}.{key}: sensitive credential-like fields are forbidden."
                )
            _validate_json_value(item, f"{path}.{key}")
        return
    raise CheckpointError(f"{path}: value is not JSON serializable.")


def validate_checkpoint(checkpoint: Mapping[str, Any]) -> dict[str, Any]:
    """Validate required sections and return a detached JSON-safe dictionary."""
    if not isinstance(checkpoint, Mapping):
        raise CheckpointError("Checkpoint must be a mapping.")
    missing = [name for name in _REQUIRED_SECTIONS if name not in checkpoint]
    if missing:
        raise CheckpointError("Missing checkpoint sections: " + ", ".join(missing))
    candidate = dict(checkpoint)
    _validate_json_value(candidate)
    try:
        # Round-trip also rejects non-finite floats and non-standard JSON values.
        normalized = json.loads(json.dumps(candidate, ensure_ascii=False, allow_nan=False))
    except (TypeError, ValueError) as exc:
        raise CheckpointError(f"Checkpoint is not valid JSON: {exc}") from exc
    return normalized


def _target_path(workspace_root: Path, relative_path: str, *, create_parent: bool) -> Path:
    root = Path(workspace_root).resolve(strict=True)
    if not isinstance(relative_path, str) or not relative_path or "\\" in relative_path:
        raise CheckpointError("Checkpoint path must be a POSIX relative path.")
    relative = PurePosixPath(relative_path)
    if relative.is_absolute() or any(part in {"", ".", ".."} for part in relative.parts):
        raise CheckpointError("Checkpoint path traversal is forbidden.")

    current = root
    for part in relative.parts[:-1]:
        current = current / part
        if current.is_symlink():
            raise CheckpointError("Symlink in checkpoint directory path is forbidden.")
        if not current.exists():
            if not create_parent:
                return current / relative.parts[-1]
            current.mkdir(mode=0o700)
        if not current.is_dir():
            raise CheckpointError("Checkpoint parent path is not a directory.")
        if current.stat().st_mode & 0o077:
            raise CheckpointError("Checkpoint directories must be private (0700 or stricter).")

    target = current / relative.parts[-1]
    if target.is_symlink():
        raise CheckpointError("Checkpoint symlink is forbidden.")
    if target.exists() and not target.is_file():
        raise CheckpointError("Checkpoint target must be a regular file.")
    return target


def save_checkpoint(
    workspace_root: Path,
    checkpoint: Mapping[str, Any],
    *,
    relative_path: str = DEFAULT_CHECKPOINT_PATH,
) -> dict[str, Any]:
    """Atomically persist a validated checkpoint with owner-only permissions."""
    normalized = validate_checkpoint(checkpoint)
    payload = {
        "schema_version": SCHEMA_VERSION,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "state": normalized,
    }
    root = Path(workspace_root)
    target = _target_path(root, relative_path, create_parent=True)
    if target.exists():
        previous = target.read_bytes()
        digest = hashlib.sha256(previous).hexdigest()[:20]
        archive_relative = (PurePosixPath(relative_path).parent / "archive" / f"checkpoint-{digest}.json").as_posix()
        archive_target = _target_path(root, archive_relative, create_parent=True)
        if archive_target.exists():
            if archive_target.read_bytes() != previous:
                raise CheckpointError("Checkpoint archive digest collision.")
        else:
            archive_fd = os.open(
                archive_target,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
                0o600,
            )
            with os.fdopen(archive_fd, "wb") as archive_stream:
                archive_stream.write(previous)
                archive_stream.flush()
                os.fsync(archive_stream.fileno())
    encoded = (json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    fd, temporary_name = tempfile.mkstemp(prefix=".checkpoint-", suffix=".tmp", dir=target.parent)
    temporary = Path(temporary_name)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
        try:
            directory_fd = os.open(target.parent, os.O_RDONLY)
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
        except OSError:
            # Directory fsync is not supported on every filesystem.
            pass
    except Exception:
        try:
            os.close(fd)
        except OSError:
            pass
        temporary.unlink(missing_ok=True)
        raise
    return payload


def load_checkpoint(
    workspace_root: Path,
    *,
    relative_path: str = DEFAULT_CHECKPOINT_PATH,
) -> dict[str, Any]:
    """Load and validate a checkpoint; missing files raise FileNotFoundError."""
    target = _target_path(Path(workspace_root), relative_path, create_parent=False)
    with target.open("r", encoding="utf-8") as stream:
        payload = json.load(stream)
    if not isinstance(payload, dict) or payload.get("schema_version") != SCHEMA_VERSION:
        raise CheckpointError("Unsupported or malformed checkpoint envelope.")
    if not isinstance(payload.get("updated_at"), str) or not isinstance(payload.get("state"), dict):
        raise CheckpointError("Malformed checkpoint envelope.")
    payload["state"] = validate_checkpoint(payload["state"])
    return payload


def recover_checkpoint(
    workspace_root: Path,
    *,
    current_git_commit: str | None,
    current_active_phase: int | None,
    current_git_branch: str | None = None,
    current_working_tree_clean: bool | None = None,
    relative_path: str = DEFAULT_CHECKPOINT_PATH,
) -> RecoveryReport:
    """Compare saved state to observed live state; never silently resume on drift."""
    payload = load_checkpoint(workspace_root, relative_path=relative_path)
    state = payload["state"]
    mismatches: list[str] = []
    saved_git = state.get("git", {}) if isinstance(state.get("git"), dict) else {}
    saved_roadmap = state.get("roadmap", {}) if isinstance(state.get("roadmap"), dict) else {}
    saved_commit = saved_git.get("commit")
    saved_branch = saved_git.get("branch")
    saved_clean = saved_git.get("working_tree_clean")
    saved_phase = saved_roadmap.get("active_phase")

    if saved_commit and current_git_commit and saved_commit != current_git_commit:
        mismatches.append("git.commit differs from the current repository commit.")
    if saved_branch and current_git_branch and saved_branch != current_git_branch:
        mismatches.append("git.branch differs from the current repository branch.")
    if isinstance(saved_clean, bool) and isinstance(current_working_tree_clean, bool) and saved_clean != current_working_tree_clean:
        mismatches.append("git.working_tree_clean differs from the current repository state.")
    if saved_phase is not None and current_active_phase is not None and saved_phase != current_active_phase:
        mismatches.append("roadmap.active_phase differs from the current roadmap state.")
    return RecoveryReport(checkpoint=state, mismatches=tuple(mismatches))
