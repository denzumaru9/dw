"""Fail-closed Linux sandbox for executing generated Python and test code.

Requires bubblewrap with unprivileged user namespaces. No fallback to plain
subprocess execution is permitted. The sandbox exposes only system runtime
files read-only and the caller-provided workspace read-write; it has no
network, host home, credentials, or inherited environment.
"""
from __future__ import annotations

import os
try:
    import resource
except ImportError:  # pragma: no cover - unsupported non-POSIX host
    resource = None
import shutil
import subprocess
import tempfile
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Sequence


class SandboxError(RuntimeError):
    """The requested isolated execution could not be safely started."""


class SandboxUnavailable(SandboxError):
    """The required OS isolation backend is unavailable."""


@dataclass(frozen=True)
class SandboxLimits:
    timeout_seconds: int = 20
    memory_bytes: int = 512 * 1024 * 1024
    output_bytes: int = 1_000_000
    file_bytes: int = 8_000_000
    process_count: int = 16

    def validate(self) -> None:
        bounds = {
            "timeout_seconds": (1, 120),
            "memory_bytes": (64 * 1024 * 1024, 2 * 1024 * 1024 * 1024),
            "output_bytes": (1024, 4_000_000),
            "file_bytes": (1024, 32_000_000),
            "process_count": (1, 64),
        }
        for name, (low, high) in bounds.items():
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
                raise ValueError(f"{name} must be between {low} and {high}")


@dataclass(frozen=True)
class SandboxResult:
    status: str
    exit_code: int | None
    timed_out: bool
    stdout: str
    stderr: str
    duration_seconds: float
    backend: str
    limits: dict

    def to_dict(self) -> dict:
        return asdict(self)


def _limit_process(limits: SandboxLimits) -> None:
    resource.setrlimit(resource.RLIMIT_CPU, (limits.timeout_seconds, limits.timeout_seconds + 1))
    resource.setrlimit(resource.RLIMIT_AS, (limits.memory_bytes, limits.memory_bytes))
    resource.setrlimit(resource.RLIMIT_FSIZE, (limits.file_bytes, limits.file_bytes))
    resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    if hasattr(resource, "RLIMIT_NPROC"):
        resource.setrlimit(resource.RLIMIT_NPROC, (limits.process_count, limits.process_count))


def _decode_output(stream, maximum: int) -> str:
    stream.seek(0)
    data = stream.read(maximum + 1)
    if len(data) > maximum:
        data = data[:maximum] + b"\n[output truncated]"
    return data.decode("utf-8", errors="replace")


def run_isolated_python(
    command: Sequence[str],
    workspace: Path,
    *,
    limits: SandboxLimits | None = None,
) -> SandboxResult:
    """Run a Python command inside bubblewrap; refuse unsafe or missing isolation.

    The command must start with a Python interpreter and is always executed
    without a shell. The caller must place all required inputs in workspace.
    """
    limits = limits or SandboxLimits()
    limits.validate()
    if os.name != "posix" or resource is None:
        raise SandboxUnavailable("This sandbox backend requires a POSIX host with resource limits.")
    if not isinstance(command, (list, tuple)) or not command or len(command) > 64:
        raise ValueError("command must be a non-empty argument sequence")
    if any(not isinstance(part, str) or not part or "\x00" in part or len(part) > 4096 for part in command):
        raise ValueError("command arguments must be non-empty bounded strings")
    executable_name = Path(command[0]).name.lower()
    if executable_name not in {"python", "python3"}:
        raise SandboxError("Only Python interpreter commands are permitted by this runner.")
    executable = shutil.which(command[0])
    if not executable:
        raise SandboxUnavailable("Python interpreter is not installed.")
    resolved_executable = Path(executable).resolve()
    allowed_roots = (Path("/usr"), Path("/bin"))
    if not any(resolved_executable.is_relative_to(root) for root in allowed_roots):
        # CI setup-python and some virtual environments prepend /opt or project
        # paths. Prefer a system interpreter rather than exposing that tree.
        system_candidates = ("/usr/bin/python3", "/usr/bin/python")
        fallback = next((
            candidate for candidate in system_candidates
            if Path(candidate).is_file() and os.access(candidate, os.X_OK)
        ), None)
        if fallback is None:
            raise SandboxError("Python interpreter must reside under /usr or /bin.")
        resolved_executable = Path(fallback).resolve()
        if not any(resolved_executable.is_relative_to(root) for root in allowed_roots):
            raise SandboxError("System Python interpreter is outside the sandbox runtime roots.")
    bwrap = shutil.which("bwrap")
    if not bwrap:
        raise SandboxUnavailable("bubblewrap is unavailable; plain execution fallback is prohibited.")

    root = Path(workspace)
    if root.is_symlink() or not root.is_dir():
        raise SandboxError("workspace must be an existing non-symlink directory")
    root = root.resolve(strict=True)
    if root == Path("/") or root == Path.home():
        raise SandboxError("workspace cannot be a system or home directory")

    args = [
        bwrap,
        "--die-with-parent",
        "--new-session",
        # Keep the isolation boundaries required for untrusted code, while
        # avoiding the optional cgroup namespace. Resource limits are enforced
        # with RLIMIT below; no cgroup filesystem is exposed in the sandbox.
        "--unshare-user",
        "--unshare-pid",
        "--unshare-net",
        "--unshare-ipc",
        "--unshare-uts",
        "--cap-drop", "ALL",
        "--ro-bind", "/usr", "/usr",
    ]
    for system_path in ("/bin", "/lib", "/lib64"):
        mount_path = Path(system_path)
        if mount_path.exists():
            # Resolve host symlinks but recreate their mount points in the
            # sandbox; ELF interpreters commonly load through /lib or /lib64.
            source_path = mount_path.resolve(strict=True)
            args.extend(["--ro-bind", str(source_path), system_path])
    args.extend([
        "--proc", "/proc",
        "--dev", "/dev",
        "--tmpfs", "/tmp",
        "--tmpfs", "/home",
        "--dir", "/workspace",
        "--bind", str(root), "/workspace",
        "--chdir", "/workspace",
        "--",
        str(resolved_executable),
        *command[1:],
    ])
    env = {
        "PATH": "/usr/local/bin:/usr/bin:/bin",
        "HOME": "/nonexistent",
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "PYTHONNOUSERSITE": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    started = time.monotonic()
    timed_out = False
    with tempfile.TemporaryFile() as stdout_file, tempfile.TemporaryFile() as stderr_file:
        try:
            completed = subprocess.run(
                args,
                stdin=subprocess.DEVNULL,
                stdout=stdout_file,
                stderr=stderr_file,
                env=env,
                timeout=limits.timeout_seconds,
                check=False,
                close_fds=True,
                start_new_session=True,
                preexec_fn=lambda: _limit_process(limits),
            )
            exit_code = completed.returncode
        except subprocess.TimeoutExpired:
            timed_out = True
            exit_code = None
        except OSError as exc:
            raise SandboxError(f"isolated process could not start: {type(exc).__name__}") from exc
        duration = time.monotonic() - started
        stdout = _decode_output(stdout_file, limits.output_bytes)
        stderr = _decode_output(stderr_file, limits.output_bytes)
    status = "timed_out" if timed_out else ("passed" if exit_code == 0 else "failed")
    return SandboxResult(
        status, exit_code, timed_out, stdout, stderr, round(duration, 6),
        "bubblewrap_user_pid_mount_ipc_uts_network_namespaces",
        asdict(limits),
    )
