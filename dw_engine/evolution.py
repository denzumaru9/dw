"""Append-only release evidence ledger and fail-closed phase scorecard readiness."""
from __future__ import annotations

import hashlib
import re
import time
import uuid


PHASES = tuple(range(10))
PHASE_WEIGHTS = {0: 10, 1: 15, 2: 10, 3: 12, 4: 10, 5: 10, 6: 8, 7: 10, 8: 10, 9: 5}
_SHA40 = re.compile(r"^[0-9a-f]{40}$")
_SHA64 = re.compile(r"^[0-9a-f]{64}$")
_REF = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/#-]{0,127}$")


class EvolutionEvidenceError(ValueError):
    pass


def _ref(value: str | None, label: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not _REF.fullmatch(value):
        raise EvolutionEvidenceError(f"{label} must be a bounded non-secret evidence reference.")
    return value


def record_phase_evidence(
    memory,
    *,
    phase: int,
    commit_sha: str,
    artifact_sha256: str,
    before_sha256: str,
    after_sha256: str,
    validation_run_id: str | None,
    validation_passed: bool | None,
    independent_review_ref: str | None,
    risk_review_ref: str | None,
    cost_review_ref: str | None,
    owner_approval_ref: str | None,
) -> str:
    """Append metadata/digests only; artifact bodies and raw approval refs are never stored."""
    if isinstance(phase, bool) or not isinstance(phase, int) or phase not in PHASES:
        raise EvolutionEvidenceError("Phase must be an integer from 0 through 9.")
    if not isinstance(commit_sha, str) or not _SHA40.fullmatch(commit_sha):
        raise EvolutionEvidenceError("A full 40-character commit SHA is required.")
    for value, label in (
        (artifact_sha256, "artifact_sha256"),
        (before_sha256, "before_sha256"),
        (after_sha256, "after_sha256"),
    ):
        if not isinstance(value, str) or not _SHA64.fullmatch(value):
            raise EvolutionEvidenceError(f"{label} must be a full SHA-256 digest.")
    if validation_passed is not None and not isinstance(validation_passed, bool):
        raise EvolutionEvidenceError("validation_passed must be boolean or null.")
    validation_run_id = _ref(validation_run_id, "validation_run_id")
    independent_review_ref = _ref(independent_review_ref, "independent_review_ref")
    risk_review_ref = _ref(risk_review_ref, "risk_review_ref")
    cost_review_ref = _ref(cost_review_ref, "cost_review_ref")
    owner_approval_ref = _ref(owner_approval_ref, "owner_approval_ref")
    if validation_passed is True and not validation_run_id:
        raise EvolutionEvidenceError("A passing validation requires a run reference.")
    try:
        memory.verify()
    except Exception as exc:
        raise EvolutionEvidenceError("Cannot append release evidence to a journal that fails integrity verification.") from exc
    evidence_id = str(uuid.uuid4())
    approval_hash = hashlib.sha256(owner_approval_ref.encode()).hexdigest() if owner_approval_ref else None
    memory.append("release_phase_evidence", {
        "evidence_id": evidence_id,
        "phase": phase,
        "commit_sha": commit_sha,
        "artifact_sha256": artifact_sha256,
        "before_sha256": before_sha256,
        "after_sha256": after_sha256,
        "validation_run_id": validation_run_id,
        "validation_passed": validation_passed,
        "independent_review_ref": independent_review_ref,
        "risk_review_ref": risk_review_ref,
        "cost_review_ref": cost_review_ref,
        "owner_approval_ref_sha256": approval_hash,
        "recorded_at": time.time(),
    })
    return evidence_id


def evaluate_release_gate(memory, *, expected_commit_sha: str) -> dict:
    """Check evidence completeness only; never execute tests or award a capability score."""
    if not isinstance(expected_commit_sha, str) or not _SHA40.fullmatch(expected_commit_sha):
        raise EvolutionEvidenceError("A full expected commit SHA is required.")
    try:
        verified_events = memory.verify()
    except Exception as exc:
        return {
            "commit_sha": expected_commit_sha,
            "status": "journal_integrity_failed",
            "journal_integrity": f"failed_{type(exc).__name__}",
            "phases": {},
            "missing_phases": list(PHASES),
            "score": None,
            "score_status": "not_evaluated",
            "limitations": ["Evidence journal integrity failed; no release readiness or score may be inferred."],
        }
    latest: dict[int, dict] = {}
    cursor = 0
    while True:
        page = memory.events_page(after_seq=cursor, limit=1000)
        if not page:
            break
        cursor = page[-1]["seq"]
        for event in page:
            if event.get("kind") != "release_phase_evidence":
                continue
            payload = event.get("payload", {})
            if payload.get("commit_sha") == expected_commit_sha and payload.get("phase") in PHASES:
                latest[payload["phase"]] = payload
        if len(page) < 1000:
            break

    phase_results = {}
    missing = []
    for phase in PHASES:
        evidence = latest.get(phase)
        gaps = []
        if evidence is None:
            gaps.append("phase_evidence_missing")
        else:
            if evidence.get("validation_passed") is not True or not evidence.get("validation_run_id"):
                gaps.append("validation_not_passed")
            for field in ("independent_review_ref", "risk_review_ref", "cost_review_ref",
                          "owner_approval_ref_sha256", "artifact_sha256", "before_sha256", "after_sha256"):
                if not evidence.get(field):
                    gaps.append(field + "_missing")
        phase_results[str(phase)] = {"status": "complete" if not gaps else "incomplete", "gaps": gaps}
        if gaps:
            missing.append(phase)

    ready = not missing
    return {
        "commit_sha": expected_commit_sha,
        "status": "evidence_complete_awaiting_owner_final_validation" if ready else "not_ready",
        "journal_integrity": "pass",
        "journal_events_verified": verified_events,
        "phases": phase_results,
        "missing_phases": missing,
        "score": None,
        "score_status": "not_evaluated",
        "score_weights": {str(k): v for k, v in PHASE_WEIGHTS.items()},
        "hard_gates": {
            "worker_self_modification": "prohibited",
            "paid_infrastructure": "prohibited",
            "external_inference_fallback": "disabled",
            "merge_authorization": "explicit_owner_command_per_pr",
            "deployment_authorization": "separate_explicit_owner_approval",
            "encep_resource_isolation": "required",
        },
        "limitations": [
            "This checks reference completeness, not the truth or independence of referenced evidence.",
            "Tests, builds, CI, benchmarks, and device acceptance are never started by this evaluator.",
            "Capability scoring requires the owner-authorized final validation campaign after implementation is complete.",
        ],
    }
