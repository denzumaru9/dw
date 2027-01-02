"""Acceptance rules for live DW self-coding artifacts.

A successful model response is not a successful implementation unless the
result includes a changed DW runtime source file, a changed Phase 7 integration
test, and commit-bound evidence that validates both paths.
"""
from __future__ import annotations

from pathlib import PurePosixPath
from typing import Any, Iterable, Mapping


PHASE7_INTEGRATION_TEST_PATHS = frozenset({
    "tests/test_runtime_graph_integration.py",
    "tests/test_unified_brain.py",
    "tests/test_cross_language_runtime_callers.py",
    "tests/test_terminal_runner_roundtrip.py",
})


def _safe_relative_path(value: Any) -> str | None:
    if not isinstance(value, str) or not value:
        return None
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or path.as_posix() != value:
        return None
    return value


def evaluate_self_coding_acceptance(
    *,
    result: Mapping[str, Any] | None,
    changed_paths: Iterable[str],
    persisted_evidence: Iterable[Mapping[str, Any]],
    evidence_digest_verified: bool,
) -> dict[str, Any]:
    """Require integrated DW source + Phase 7 integration-test evidence."""
    raw_changed_paths = list(changed_paths)
    unsafe_paths = sorted({
        str(item) for item in raw_changed_paths
        if _safe_relative_path(item) is None
    })
    paths = sorted({
        safe for item in raw_changed_paths
        if (safe := _safe_relative_path(item)) is not None
    })
    source_paths = [path for path in paths if path.startswith("dw_engine/")]
    test_paths = [path for path in paths if path in PHASE7_INTEGRATION_TEST_PATHS]

    assurance_paths: set[str] = set()
    validation_evidence_verified = False
    for item in persisted_evidence:
        if not isinstance(item, Mapping):
            continue
        if item.get("validation_passed") is not True or item.get("quality_passed") is not True:
            continue
        raw_paths = item.get("assurance_paths", [])
        if not isinstance(raw_paths, list):
            continue
        verified_paths = {
            safe for raw in raw_paths
            if (safe := _safe_relative_path(raw)) is not None
        }
        unsafe_paths.extend(sorted({
            str(raw) for raw in raw_paths
            if _safe_relative_path(raw) is None
        }))
        assurance_paths.update(verified_paths)
        if verified_paths:
            validation_evidence_verified = True

    source_evidence_verified = bool(set(source_paths) & assurance_paths)
    integration_test_evidence_verified = bool(set(test_paths) & assurance_paths)
    task_completed = isinstance(result, Mapping) and result.get("status") == "completed"
    passed = bool(
        task_completed
        and source_paths
        and test_paths
        and source_evidence_verified
        and integration_test_evidence_verified
        and validation_evidence_verified
        and evidence_digest_verified is True
        and not unsafe_paths
    )
    return {
        "source_paths": source_paths,
        "integration_test_paths": test_paths,
        "assurance_paths": sorted(assurance_paths),
        "unsafe_paths": sorted(set(unsafe_paths)),
        "source_evidence_verified": source_evidence_verified,
        "integration_test_evidence_verified": integration_test_evidence_verified,
        "validation_evidence_verified": validation_evidence_verified,
        "evidence_digest_verified": evidence_digest_verified is True,
        "passed": passed,
    }
