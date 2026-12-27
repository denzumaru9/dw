"""Local-only security and readiness diagnostics; never probes remote services."""
from __future__ import annotations

from pathlib import Path


def _private_path(path: Path) -> str:
    path = Path(path)
    if path.is_symlink():
        return "failed_symlink"
    if not path.exists():
        return "not_created"
    try:
        mode = path.stat().st_mode
    except OSError as exc:
        return f"failed_{type(exc).__name__}"
    return "pass" if mode & 0o077 == 0 else "failed_permissions"


def build_local_health_report(repository: Path, memory, *, inference_status: dict,
                              state_paths: tuple[Path, ...] = (),
                              capability_health: tuple[dict, ...] = ()) -> dict:
    """Report local evidence only; configured inference is not a process-health probe."""
    checks = {}
    repo = Path(repository)
    try:
        if repo.is_symlink():
            raise OSError("repository symlink")
        resolved = repo.resolve(strict=True)
        if not resolved.is_dir():
            raise OSError("repository is not a directory")
        checks["repository_boundary"] = "pass"
    except Exception as exc:
        checks["repository_boundary"] = f"failed_{type(exc).__name__}"

    try:
        checks["journal_integrity"] = {"status": "pass", "events_verified": memory.verify()}
    except Exception as exc:
        checks["journal_integrity"] = {"status": f"failed_{type(exc).__name__}"}

    state_dir = Path(memory.path).parent
    checks["state_directory_permissions"] = _private_path(state_dir)
    checks["state_files_permissions"] = {
        Path(path).name: _private_path(Path(path)) for path in state_paths
    }

    configured = inference_status.get("configured") is True
    checks["local_inference_configuration"] = "configured" if configured else "not_configured"
    checks["local_inference_process_health"] = "not_probed"
    checks["external_fallback"] = "disabled" if inference_status.get("external_fallback") is False else "unknown"
    checks["endpoint_disclosure"] = "disabled" if inference_status.get("endpoint_disclosed") is False else "unknown"

    capability_rows = tuple(
        item for item in capability_health if isinstance(item, dict)
    )
    fully_bound = sum(
        1 for item in capability_rows
        if item.get("available") is True and item.get("healthy") is True
    )
    unavailable = sum(1 for item in capability_rows if item.get("available") is not True)
    unbound_operations = sum(
        len(item.get("unbound_operations", ()))
        for item in capability_rows
        if isinstance(item.get("unbound_operations", ()), (list, tuple))
    )
    checks["brain_capability_bindings"] = {
        "status": (
            "unknown" if not capability_rows
            else "pass" if fully_bound == len(capability_rows)
            else "partial"
        ),
        "registered": len(capability_rows),
        "fully_bound": fully_bound,
        "unavailable": unavailable,
        "unbound_operations": unbound_operations,
    }
    checks["media_processing"] = {
        "supported": ["text/plain", "text/markdown"],
        "unavailable": ["application/pdf", "image/*", "audio/*", "video/*"],
    }
    failed = False
    for key, value in checks.items():
        if isinstance(value, str) and value.startswith("failed_"):
            failed = True
            break
        if isinstance(value, dict):
            if str(value.get("status", "")).startswith("failed_"):
                failed = True
                break
            if key == "state_files_permissions" and any(
                isinstance(item, str) and item.startswith("failed_") for item in value.values()
            ):
                failed = True
                break
    if failed:
        overall = "degraded"
    elif not configured:
        overall = "not_ready"
    else:
        overall = "not_verified"
    return {
        "overall_status": overall,
        "scope": "local_only_no_network_or_cloudflare_observability",
        "checks": checks,
        "limitations": [
            "Local inference process health has not been probed.",
            "Android end-to-end acceptance has not been performed.",
            "Remote Worker, D1, Durable Object, and hosted runner health are not inferred.",
            "This report does not authorize deployment, production writes, or paid resources.",
        ],
    }
