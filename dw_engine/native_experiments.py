"""Reproducible, sandbox-backed debugging experiments with durable evidence."""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Sequence

from .native_sandbox import SandboxLimits, run_isolated_python


_SHA = re.compile(r"[0-9a-f]{40}\Z")


@dataclass(frozen=True)
class ExperimentRecord:
    experiment_id: str
    task_id: str
    source_commit_sha: str
    command_sha256: str
    executable: str
    argument_count: int
    status: str
    exit_code: int | None
    timed_out: bool
    started_at: float
    duration_seconds: float
    stdout_sha256: str
    stderr_sha256: str
    stdout_bytes: int
    stderr_bytes: int
    backend: str
    limits: dict

    def to_dict(self) -> dict:
        return asdict(self)


def run_debug_experiment(
    task_id: str,
    source_commit_sha: str,
    command: Sequence[str],
    workspace: Path,
    evidence_directory: Path,
    *,
    limits: SandboxLimits | None = None,
) -> dict:
    """Execute one bounded experiment and persist hashes plus complete bounded logs.

    The function never applies a patch or changes the source snapshot. Each run
    receives a unique evidence file; existing evidence is never overwritten.
    """
    if not isinstance(task_id, str) or not task_id.strip() or len(task_id) > 120:
        raise ValueError("task_id must contain 1..120 characters")
    if not isinstance(source_commit_sha, str) or not _SHA.fullmatch(source_commit_sha):
        raise ValueError("a full lowercase source commit SHA is required")
    if not isinstance(command, (list, tuple)) or not command:
        raise ValueError("an explicit command argument list is required")
    run_id = str(uuid.uuid4())
    started_at = time.time()
    result = run_isolated_python(command, workspace, limits=limits)
    stdout_bytes = result.stdout.encode("utf-8")
    stderr_bytes = result.stderr.encode("utf-8")
    record = ExperimentRecord(
        run_id, task_id, source_commit_sha,
        hashlib.sha256(json.dumps(list(command), separators=(",", ":"), ensure_ascii=True).encode("utf-8")).hexdigest(),
        Path(command[0]).name, len(command), result.status,
        result.exit_code, result.timed_out, started_at, result.duration_seconds,
        hashlib.sha256(stdout_bytes).hexdigest(),
        hashlib.sha256(stderr_bytes).hexdigest(),
        len(stdout_bytes), len(stderr_bytes), result.backend, result.limits,
    )
    directory = Path(evidence_directory)
    if directory.is_symlink():
        raise ValueError("evidence directory cannot be a symlink")
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(directory, 0o700)
    target = directory / f"{run_id}.json"
    payload = {
        "schema": "dw-debug-experiment-v1",
        "record": record.to_dict(),
        "stdout": result.stdout,
        "stderr": result.stderr,
        "evidence_trust": "local_sandbox_observation_not_external_attestation",
        "patch_applied": False,
    }
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False, indent=2).encode("utf-8")
    descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
    except Exception:
        try:
            target.unlink()
        except OSError:
            pass
        raise
    return {"record": record.to_dict(), "evidence_path": str(target), "evidence_sha256": hashlib.sha256(encoded).hexdigest()}
