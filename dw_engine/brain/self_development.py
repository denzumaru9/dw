"""Read-only eligibility assessment for owner-granted DW self-development."""
from __future__ import annotations

import json
import re
from pathlib import Path

from ..execution import is_dw_repository, dw_self_modification_paths

_TASK_ID = re.compile(r"\[DW_TASK_ID=phase-(\d{2})-task-\d{2}\]")
_PHASE = re.compile(r"\[ROADMAP_PHASE=(\d+)\]")
_FORBIDDEN = re.compile(
    r"\b(android|apk|emulator|credential|credentials|secret|secrets|"
    r"authentication|authorization|security|privilege|ci privilege|"
    r"deployment|production|destructive|paid infrastructure|paid service)\b",
    re.IGNORECASE,
)
_PROTECTED_STATE = frozenset({"roadmap_execution.json", "roadmap_evidence.json"})


def assess_self_development_request(repository: Path, task: str, *, validation_evidence=None) -> dict:
    """Assess eligibility without executing code or mutating repository/roadmap state."""
    root = Path(repository).resolve(strict=True)
    if not is_dw_repository(root):
        return {"status": "blocked", "eligible": False, "reason": "Runtime is not attached to the canonical DW checkout.",
                "repository_detected": False, "phase": None, "task_id": None, "allowed_paths": [],
                "execution_started": False, "roadmap_state_mutated": False}
    if not isinstance(task, str) or not task.strip() or len(task) > 4000:
        return {"status": "blocked", "eligible": False, "reason": "A bounded, non-empty roadmap task is required.",
                "repository_detected": True, "phase": None, "task_id": None, "allowed_paths": [],
                "execution_started": False, "roadmap_state_mutated": False}
    task_id_match = _TASK_ID.search(task)
    phase_match = _PHASE.search(task)
    if not task_id_match or not phase_match or int(task_id_match.group(1)) != int(phase_match.group(1)):
        return {"status": "blocked", "eligible": False, "reason": "Task ID and roadmap phase markers are missing or inconsistent.",
                "repository_detected": True, "phase": None, "task_id": None, "allowed_paths": [],
                "execution_started": False, "roadmap_state_mutated": False}
    if _FORBIDDEN.search(task):
        return {"status": "blocked", "eligible": False, "reason": "Task touches a protected or separately authorized scope.",
                "repository_detected": True, "phase": int(phase_match.group(1)),
                "task_id": task_id_match.group(0)[1:-1], "allowed_paths": [],
                "execution_started": False, "roadmap_state_mutated": False}
    try:
        state = json.loads((root / "roadmap_execution.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {}
    authorization = state.get("authorization", {}) if isinstance(state, dict) else {}
    queue = state.get("implementation_queue", []) if isinstance(state, dict) else []
    authorized = state.get("authorized_phases", []) if isinstance(state, dict) else []
    phase = int(phase_match.group(1))
    valid_lists = (
        isinstance(queue, list) and all(isinstance(x, int) and not isinstance(x, bool) for x in queue)
        and queue == sorted(set(queue))
        and isinstance(authorized, list) and all(isinstance(x, int) and not isinstance(x, bool) for x in authorized)
    )
    grant = (isinstance(authorization, dict) and authorization.get("granted") is True
             and state.get("dispatch_mode") == "implementation_queue" and valid_lists
             and phase in queue and phase in authorized and 1 <= phase <= 9)
    phase_rows = state.get("phase_status", []) if isinstance(state, dict) else []
    phase_name = next((str(item.get("name", "")) for item in phase_rows
                       if isinstance(item, dict) and item.get("phase") == phase), "")
    android_phase = bool(re.search(r"android|\\bapk\\b", phase_name, re.IGNORECASE))
    paths = sorted(dw_self_modification_paths())
    eligible = bool(grant and paths and not android_phase)
    evidence = []
    if isinstance(validation_evidence, dict):
        checks = validation_evidence.get("checks", [])
        if isinstance(checks, list):
            evidence = [{"name": str(item.get("name", ""))[:100], "passed": bool(item.get("passed"))}
                        for item in checks[:50] if isinstance(item, dict)]
    return {
        "status": "eligible" if eligible else "blocked",
        "eligible": eligible,
        "reason": "Owner roadmap grant and explicit path allowlist verified." if eligible
                  else ("Android roadmap phase is separately gated." if android_phase
                        else "Owner roadmap grant, phase authorization, or explicit path allowlist is missing."),
        "repository_detected": True,
        "owner_roadmap_grant": bool(authorization.get("granted") is True) if isinstance(authorization, dict) else False,
        "phase": phase,
        "task_id": task_id_match.group(0)[1:-1],
        "allowed_paths": paths if eligible else [],
        "validation_evidence": evidence,
        "validation_evidence_verified": False,
        "execution_started": False,
        "roadmap_state_mutated": False,
        "protected_roadmap_files": sorted(_PROTECTED_STATE),
    }
