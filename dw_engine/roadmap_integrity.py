"""Read-only consistency checks for the canonical Phase 0–9 roadmap state."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

_REQUIRED_PHASES = tuple(range(10))
_PHASE_HEADING = re.compile(r"^FASE\s+(\d+)\s+[—–-]\s+.+$", re.MULTILINE)
_STATUS_LINE = re.compile(r"^\s*Status:\s*([A-Z_]+)\s*$", re.MULTILINE)
_IMPLEMENTED = "IMPLEMENTATION_COMPLETE_ACCEPTANCE_PENDING"


def _ordered_int_set(value: Any, name: str, issues: list[str]) -> set[int]:
    if not isinstance(value, list):
        issues.append(f"{name} must be a list.")
        return set()
    parsed: list[int] = []
    for item in value:
        if isinstance(item, bool) or not isinstance(item, int):
            issues.append(f"{name} contains a non-integer phase.")
            continue
        parsed.append(item)
    if len(parsed) != len(set(parsed)):
        issues.append(f"{name} contains duplicate phases.")
    if parsed != sorted(parsed):
        issues.append(f"{name} must be sorted in ascending order.")
    return set(parsed)


def _roadmap_statuses(roadmap_text: str, issues: list[str]) -> dict[int, str]:
    matches = list(_PHASE_HEADING.finditer(roadmap_text))
    found: dict[int, str] = {}
    for index, match in enumerate(matches):
        phase = int(match.group(1))
        if phase not in _REQUIRED_PHASES:
            continue
        if phase in found:
            issues.append(f"ROADMAP.txt contains duplicate Phase {phase} headings.")
            continue
        end = matches[index + 1].start() if index + 1 < len(matches) else len(roadmap_text)
        section = roadmap_text[match.end():end]
        statuses = _STATUS_LINE.findall(section)
        if len(statuses) != 1:
            issues.append(
                f"Phase {phase} must contain exactly one explicit Status line in ROADMAP.txt."
            )
            continue
        found[phase] = statuses[0]
    for phase in _REQUIRED_PHASES:
        if phase not in found:
            issues.append(f"ROADMAP.txt is missing the official Phase {phase} status.")
    return found


def audit_roadmap_integrity(
    roadmap_text: str,
    execution: dict[str, Any],
    evidence: dict[str, Any],
) -> dict[str, Any]:
    """Compare roadmap prose, execution metadata, and Owner acceptance evidence."""
    issues: list[str] = []
    roadmap_status = _roadmap_statuses(roadmap_text, issues)

    execution_status: dict[int, str] = {}
    entries = execution.get("phase_status")
    if not isinstance(entries, list):
        issues.append("roadmap_execution.json phase_status must be a list.")
        entries = []
    for entry in entries:
        if not isinstance(entry, dict):
            issues.append("roadmap_execution.json contains an invalid phase_status entry.")
            continue
        phase = entry.get("phase")
        status = entry.get("status")
        if isinstance(phase, bool) or not isinstance(phase, int):
            issues.append("roadmap_execution.json contains a non-integer phase identifier.")
            continue
        if phase not in _REQUIRED_PHASES:
            continue
        if phase in execution_status:
            issues.append(f"roadmap_execution.json contains duplicate Phase {phase} status.")
            continue
        if not isinstance(status, str) or not status:
            issues.append(f"Phase {phase} has an invalid execution status.")
            continue
        execution_status[phase] = status

    for phase in _REQUIRED_PHASES:
        if phase not in execution_status:
            issues.append(f"roadmap_execution.json is missing Phase {phase} status.")
        elif phase in roadmap_status and roadmap_status[phase] != execution_status[phase]:
            issues.append(
                f"Phase {phase} ROADMAP status {roadmap_status[phase]} "
                f"does not match execution status {execution_status[phase]}."
            )

    accepted = _ordered_int_set(execution.get("accepted_phases"), "accepted_phases", issues)
    authorized = _ordered_int_set(execution.get("authorized_phases"), "authorized_phases", issues)
    queue = _ordered_int_set(execution.get("implementation_queue"), "implementation_queue", issues)
    implemented = _ordered_int_set(
        execution.get("implementation_completed_phases"),
        "implementation_completed_phases",
        issues,
    )

    records = evidence.get("phase_acceptance")
    if not isinstance(records, list):
        issues.append("roadmap_evidence.json phase_acceptance must be a list.")
        records = []
    accepted_evidence: set[int] = set()
    record_by_phase: dict[int, dict[str, Any]] = {}
    for record in records:
        if not isinstance(record, dict):
            issues.append("roadmap_evidence.json contains an invalid acceptance record.")
            continue
        phase = record.get("phase")
        if isinstance(phase, bool) or not isinstance(phase, int):
            issues.append("roadmap_evidence.json contains a non-integer acceptance phase.")
            continue
        if phase in record_by_phase:
            issues.append(f"roadmap_evidence.json contains duplicate Phase {phase} acceptance.")
            continue
        record_by_phase[phase] = record
        if record.get("status") == "ACCEPTED":
            accepted_evidence.add(phase)

    if accepted != accepted_evidence:
        issues.append(
            "accepted_phases does not match the ACCEPTED records in roadmap_evidence.json."
        )
    if 0 not in accepted:
        issues.append("Phase 0 must remain Owner-accepted as the completed foundation.")

    for phase in accepted:
        if execution_status.get(phase) != "COMPLETE":
            issues.append(f"Accepted Phase {phase} must have COMPLETE execution status.")
        record = record_by_phase.get(phase, {})
        for field in ("evidence_id", "accepted_date", "acceptance_basis"):
            if not str(record.get(field, "")).strip():
                issues.append(f"Accepted Phase {phase} is missing {field}.")
        if phase == 0:
            checklist = record.get("manual_checklist", {})
            if not isinstance(checklist, dict) or (
                checklist.get("total") != 19
                or checklist.get("passed") != 19
                or checklist.get("failed") != 0
                or checklist.get("not_run") != 0
            ):
                issues.append("Phase 0 acceptance must retain the confirmed 19/19 manual checklist.")

    expected_implemented = {
        phase for phase in range(1, 10)
        if execution_status.get(phase) == _IMPLEMENTED
    }
    if implemented != expected_implemented:
        issues.append(
            "implementation_completed_phases does not match phases marked "
            "IMPLEMENTATION_COMPLETE_ACCEPTANCE_PENDING."
        )

    active_phase = execution.get("active_phase")
    if isinstance(active_phase, bool) or not isinstance(active_phase, int):
        issues.append("active_phase must be an integer.")
    else:
        if active_phase not in queue:
            issues.append("active_phase must be in implementation_queue.")
        if active_phase not in authorized:
            issues.append("active_phase must be Owner-authorized.")
        if execution_status.get(active_phase) != "IN_PROGRESS":
            issues.append("active_phase must have IN_PROGRESS status.")

    if not queue.issubset(authorized):
        issues.append("implementation_queue contains a phase outside authorized_phases.")
    if execution.get("roadmap_status") != "active":
        issues.append("roadmap_execution.json roadmap_status must remain active.")
    if evidence.get("roadmap_status") != "active":
        issues.append("roadmap_evidence.json roadmap_status must remain active.")
    authorization = execution.get("authorization")
    if not isinstance(authorization, dict) or authorization.get("granted") is not True:
        issues.append("The current roadmap implementation authorization must remain explicit.")

    return {
        "ok": not issues,
        "issues": issues,
        "roadmap_status": {str(k): v for k, v in sorted(roadmap_status.items())},
        "execution_status": {str(k): v for k, v in sorted(execution_status.items())},
        "accepted_phases": sorted(accepted),
        "implementation_completed_phases": sorted(implemented),
        "active_phase": active_phase,
    }


def validate_roadmap_files(root: Path | str) -> dict[str, Any]:
    root = Path(root)
    try:
        roadmap_text = (root / "ROADMAP.txt").read_text(encoding="utf-8")
        execution = json.loads((root / "roadmap_execution.json").read_text(encoding="utf-8"))
        evidence = json.loads((root / "roadmap_evidence.json").read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return {"ok": False, "issues": [f"Unable to read canonical roadmap files: {type(exc).__name__}"]}
    if not isinstance(execution, dict) or not isinstance(evidence, dict):
        return {"ok": False, "issues": ["Roadmap JSON roots must be objects."]}
    return audit_roadmap_integrity(roadmap_text, execution, evidence)
