"""Fail-closed sandbox for generated Python and test code.

Prefer bubblewrap user namespaces. On hosts that prohibit namespace creation,
use a pre-pulled, hardened Docker container. Never fall back to host execution.
"""
from __future__ import annotations

import os
try:
    import resource
except ImportError:  # pragma: no cover
    resource = None
import shutil
import subprocess
import tempfile
import time
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Sequence


DOCKER_SANDBOX_IMAGE = "python:3.12.16-slim"
_NAMESPACE_DENIALS = (
    "Creating new namespace failed: Resource temporarily unavailable",
    "Creating new namespace failed: Operation not permitted",
)


class SandboxError(RuntimeError):
    """The requested isolated execution could not be safely started."""


class SandboxUnavailable(SandboxError):
    """No supported isolation backend is available."""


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


def _execute(args: list[str], limits: SandboxLimits, *, env: dict[str, str], backend: str,
             apply_host_limits: bool, timeout_cleanup=None) -> SandboxResult:
    started = time.monotonic()
    timed_out = False
    with tempfile.TemporaryFile() as stdout_file, tempfile.TemporaryFile() as stderr_file:
        try:
            kwargs = {}
            if apply_host_limits:
                kwargs["preexec_fn"] = lambda: _limit_process(limits)
            completed = subprocess.run(
                args, stdin=subprocess.DEVNULL, stdout=stdout_file, stderr=stderr_file,
                env=env, timeout=limits.timeout_seconds, check=False,
                close_fds=True, start_new_session=True, **kwargs,
            )
            exit_code = completed.returncode
        except subprocess.TimeoutExpired:
            timed_out = True
            exit_code = None
            if timeout_cleanup is not None:
                timeout_cleanup()
        except OSError as exc:
            raise SandboxUnavailable(f"{backend} could not start: {type(exc).__name__}") from exc
        duration = time.monotonic() - started
        stdout = _decode_output(stdout_file, limits.output_bytes)
        stderr = _decode_output(stderr_file, limits.output_bytes)
    status = "timed_out" if timed_out else ("passed" if exit_code == 0 else "failed")
    return SandboxResult(status, exit_code, timed_out, stdout, stderr, round(duration, 6),
                         backend, asdict(limits))


def _docker_args(docker: str, root: Path, command: Sequence[str], limits: SandboxLimits,
                 container_name: str) -> list[str]:
    # The image is pulled by CI before tests; --pull=never prevents implicit
    # network access by the Docker client during a benchmark invocation.
    return [
        docker, "run", "--rm", "--pull=never", "--name", container_name,
        "--network=none", "--read-only",
        "--cap-drop=ALL", "--security-opt=no-new-privileges:true",
        "--security-opt=seccomp=default",
        "--pids-limit", str(limits.process_count),
        "--memory", str(limits.memory_bytes),
        "--memory-swap", str(limits.memory_bytes),
        "--cpus=1",
        "--user=65534:65534",
        "--ipc=private",
        "--hostname=dw-sandbox",
        "--ulimit", f"cpu={limits.timeout_seconds}:{limits.timeout_seconds + 1}",
        "--ulimit", f"fsize={limits.file_bytes}:{limits.file_bytes}",
        "--ulimit", "nofile=64:64",
        "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=16777216",
        "--mount", f"type=bind,src={root},dst=/workspace,readonly",
        "--workdir", "/workspace",
        "--env", "PATH=/usr/local/bin:/usr/bin:/bin",
        "--env", "HOME=/nonexistent",
        "--env", "LANG=C.UTF-8",
        "--env", "LC_ALL=C.UTF-8",
        "--env", "PYTHONNOUSERSITE=1",
        "--env", "PYTHONDONTWRITEBYTECODE=1",
        "--entrypoint", "/usr/local/bin/python3",
        DOCKER_SANDBOX_IMAGE,
        *command[1:],
    ]


def run_isolated_python(
    command: Sequence[str],
    workspace: Path,
    *,
    limits: SandboxLimits | None = None,
) -> SandboxResult:
    """Run Python under bubblewrap or hardened Docker; never execute on host."""
    limits = limits or SandboxLimits()
    limits.validate()
    if os.name != "posix" or resource is None:
        raise SandboxUnavailable("Sandbox requires a POSIX host with resource limits.")
    if not isinstance(command, (list, tuple)) or not command or len(command) > 64:
        raise ValueError("command must be a non-empty argument sequence")
    if any(not isinstance(part, str) or not part or "\x00" in part or len(part) > 4096 for part in command):
        raise ValueError("command arguments must be non-empty bounded strings")
    if Path(command[0]).name.lower() not in {"python", "python3"}:
        raise SandboxError("Only Python interpreter commands are permitted.")
    executable = shutil.which(command[0])
    if not executable:
        raise SandboxUnavailable("Python interpreter is not installed.")

    root = Path(workspace)
    if root.is_symlink() or not root.is_dir():
        raise SandboxError("workspace must be an existing non-symlink directory")
    root = root.resolve(strict=True)
    if root == Path("/") or root == Path.home():
        raise SandboxError("workspace cannot be a system or home directory")

    env = {
        "PATH": "/usr/local/bin:/usr/bin:/bin",
        "HOME": "/nonexistent",
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "PYTHONNOUSERSITE": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
    }

    bwrap = shutil.which("bwrap")
    if bwrap:
        resolved_executable = Path(executable).resolve()
        allowed_roots = (Path("/usr"), Path("/bin"))
        if not any(resolved_executable.is_relative_to(item) for item in allowed_roots):
            candidates = ("/usr/bin/python3", "/usr/bin/python")
            fallback = next((p for p in candidates if Path(p).is_file() and os.access(p, os.X_OK)), None)
            if fallback is None:
                resolved_executable = None
            else:
                resolved_executable = Path(fallback).resolve()
        if resolved_executable is not None:
            args = [
                bwrap, "--die-with-parent", "--new-session",
                "--unshare-user", "--unshare-pid", "--unshare-net",
                "--unshare-ipc", "--unshare-uts", "--cap-drop", "ALL",
                "--ro-bind", "/usr", "/usr",
            ]
            for system_path in ("/bin", "/lib", "/lib64"):
                mount_path = Path(system_path)
                if mount_path.exists():
                    args.extend(["--ro-bind", str(mount_path.resolve(strict=True)), system_path])
            args.extend([
                "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
                "--tmpfs", "/home", "--dir", "/workspace", "--bind", str(root), "/workspace",
                "--chdir", "/workspace", "--", str(resolved_executable), *command[1:],
            ])
            result = _execute(
                args, limits, env=env,
                backend="bubblewrap_user_pid_mount_ipc_uts_network_namespaces",
                apply_host_limits=True,
            )
            if not any(marker in result.stderr for marker in _NAMESPACE_DENIALS):
                return result

    docker = shutil.which("docker")
    if not docker:
        raise SandboxUnavailable(
            "bubblewrap namespaces are unavailable and no Docker isolation runtime is available."
        )
    container_name = "dw-sandbox-" + uuid.uuid4().hex
    def cleanup_timed_out_container():
        for action in ("kill", "rm"):
            try:
                subprocess.run(
                    [docker, action, "-f", container_name] if action == "rm"
                    else [docker, action, container_name],
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL, env=env, timeout=5,
                    check=False, close_fds=True,
                )
            except (OSError, subprocess.TimeoutExpired):
                pass

    docker_result = _execute(
        _docker_args(docker, root, command, limits, container_name), limits, env=env,
        backend="docker_seccomp_network_none_readonly_nonroot",
        apply_host_limits=False, timeout_cleanup=cleanup_timed_out_container,
    )
    if docker_result.exit_code == 125:
        raise SandboxUnavailable("Docker sandbox could not start; verify daemon and preloaded image.")
    return docker_result
