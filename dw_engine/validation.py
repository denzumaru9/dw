"""Argv-only validation runner; no shell interpolation."""
from __future__ import annotations

import hashlib
import json
import subprocess
import time
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from .paths import UnsafePath, confined_path
@dataclass(frozen=True)
class ValidationCommand:
    name:str; argv:tuple[str,...]; cwd:str="."; timeout_seconds:int=300
class ValidationError(ValueError): pass
def run_validation(root: Path, commands: list[ValidationCommand] | tuple[ValidationCommand, ...],
                   *, max_commands: int = 20, env: Mapping[str, str] | None = None) -> dict:
    """Run bounded argv-only checks and return reproducible, size-bounded evidence."""
    if isinstance(max_commands, bool) or not isinstance(max_commands, int) or not 1 <= max_commands <= 100:
        raise ValidationError("max_commands must be an integer in 1..100.")
    if not isinstance(commands, (list, tuple)) or not commands or len(commands) > max_commands:
        raise ValidationError("Validation command count outside bounds.")
    if env is not None and (not isinstance(env, Mapping) or not all(isinstance(k, str) and isinstance(v, str) for k, v in env.items())):
        raise ValidationError("Validation environment must map string keys to string values.")
    try:
        root = Path(root).resolve(strict=True)
    except (OSError, TypeError, ValueError) as exc:
        raise ValidationError("Validation root must be an existing directory.") from exc
    if not root.is_dir():
        raise ValidationError("Validation root must be an existing directory.")

    results = []
    for item in commands:
        if not isinstance(item, ValidationCommand):
            raise ValidationError("Each check must be a ValidationCommand.")
        if not isinstance(item.name, str) or not item.name.strip() or len(item.name) > 120:
            raise ValidationError("Each check requires a bounded non-empty name.")
        if (not isinstance(item.argv, tuple) or not item.argv
                or not all(isinstance(value, str) and value and chr(0) not in value
                           for value in item.argv)):
            raise ValidationError("Each check requires a tuple of non-empty argv strings.")
        if not isinstance(item.cwd, str) or not item.cwd:
            raise ValidationError("Validation cwd must be a non-empty relative path.")
        if (isinstance(item.timeout_seconds, bool) or not isinstance(item.timeout_seconds, int)
                or not 1 <= item.timeout_seconds <= 1800):
            raise ValidationError("Timeout must be an integer in 1..1800 seconds.")
        try:
            cwd = root if item.cwd == "." else confined_path(root, item.cwd)
        except UnsafePath as exc:
            raise ValidationError(str(exc)) from exc
        if not cwd.is_dir():
            raise ValidationError("Validation cwd must be a directory.")

        command_digest = hashlib.sha256(json.dumps(
            {"argv": list(item.argv), "cwd": item.cwd, "timeout_seconds": item.timeout_seconds},
            ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        ).encode("utf-8")).hexdigest()
        started = time.monotonic()
        try:
            run = subprocess.run(
                list(item.argv), cwd=cwd, capture_output=True, text=True, env=env,
                timeout=item.timeout_seconds, check=False, shell=False,
            )
            stdout = run.stdout or ""
            stderr = run.stderr or ""
            results.append({
                "name": item.name,
                "passed": run.returncode == 0,
                "returncode": run.returncode,
                "stdout": stdout[-12000:],
                "stderr": stderr[-12000:],
                "stdout_truncated": len(stdout) > 12000,
                "stderr_truncated": len(stderr) > 12000,
                "timed_out": False,
                "duration_ms": max(0, int((time.monotonic() - started) * 1000)),
                "command_sha256": command_digest,
            })
        except subprocess.TimeoutExpired:
            results.append({
                "name": item.name, "passed": False, "returncode": None,
                "stdout": "", "stderr": "Validation timed out.",
                "stdout_truncated": False, "stderr_truncated": False,
                "timed_out": True,
                "duration_ms": max(0, int((time.monotonic() - started) * 1000)),
                "command_sha256": command_digest,
            })
        except OSError as exc:
            results.append({
                "name": item.name, "passed": False, "returncode": None,
                "stdout": "", "stderr": str(exc),
                "stdout_truncated": False, "stderr_truncated": False,
                "timed_out": False,
                "duration_ms": max(0, int((time.monotonic() - started) * 1000)),
                "command_sha256": command_digest,
            })
    passed = sum(1 for item in results if item["passed"])
    return {
        "schema": 2,
        "passed": passed == len(results),
        "total": len(results),
        "passed_count": passed,
        "failed_count": len(results) - passed,
        "checks": results,
    }
