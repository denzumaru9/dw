"""IEC-8 evidence-gated learning proposals and capability evaluation.

This module is deliberately proposal-only: it never writes to DW knowledge stores,
trains models, runs inference, or promotes benchmark observations to trusted knowledge.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from typing import Any, Iterable

from .native_engine import BenchmarkSuite, score_run_bundle

_SHA40 = re.compile(r"[0-9a-f]{40}\Z")
_SHA64 = re.compile(r"[0-9a-f]{64}\Z")


class LearningEvaluationError(ValueError):
    """A learning/evaluation input is incomplete, stale, or untrustworthy."""


@dataclass(frozen=True)
class LearningCandidate:
    candidate_id: str
    suite_id: str
    suite_sha256: str
    track: str
    task_id: str
    category: str
    outcome: str
    evidence_ref: str
    source_commit_sha: str
    run_id: str
    status: str = "proposal_only"
    trust_level: str = "unverified_benchmark_observation"
    promotion_allowed: bool = False
    limitations: tuple[str, ...] = (
        "Benchmark observations are not automatically trusted knowledge.",
        "Public development tasks do not establish held-out generalization.",
        "No persistent knowledge store was changed.",
    )

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["limitations"] = list(self.limitations)
        return result


@dataclass(frozen=True)
class CapabilityEvaluation:
    suite_id: str
    suite_sha256: str
    track: str
    run_count: int
    task_count: int
    passed: int
    failed: int
    pass_rate: float
    by_category: dict[str, dict[str, int | float]]
    source_commits: tuple[str, ...]
    run_ids: tuple[str, ...]
    status: str
    generalization_claim: str
    limitations: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["source_commits"] = list(self.source_commits)
        result["run_ids"] = list(self.run_ids)
        result["limitations"] = list(self.limitations)
        return result


def _validate_run_identity(bundle: dict[str, Any]) -> tuple[str, str]:
    run_id = bundle.get("run_id")
    commit = bundle.get("commit_sha")
    if not isinstance(run_id, str) or not run_id.strip() or len(run_id) > 128:
        raise LearningEvaluationError("each completed run requires a bounded non-empty run_id")
    if not isinstance(commit, str) or not _SHA40.fullmatch(commit):
        raise LearningEvaluationError("each run requires a full lowercase source commit SHA")
    return run_id, commit


def create_learning_candidates(
    suite: BenchmarkSuite, bundle: dict[str, Any]
) -> tuple[LearningCandidate, ...]:
    """Create isolated proposal records from a fully validated completed run."""
    try:
        score_run_bundle(suite, bundle)
    except (TypeError, ValueError, KeyError) as exc:
        raise LearningEvaluationError(f"run bundle rejected: {exc}") from exc
    run_id, commit = _validate_run_identity(bundle)
    candidates = []
    for row in bundle["results"]:
        task_id = row["task_id"]
        evidence = row["evidence"]
        if not isinstance(evidence, str) or not evidence.strip():
            raise LearningEvaluationError("every candidate requires an evidence reference")
        identity = {
            "suite": suite.suite_id,
            "suite_sha256": suite.suite_sha256,
            "track": bundle["track"],
            "task_id": task_id,
            "outcome": "passed" if row["passed"] else "failed",
            "evidence": evidence,
            "commit": commit,
            "run_id": run_id,
        }
        candidate_id = hashlib.sha256(
            json.dumps(identity, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        candidates.append(LearningCandidate(
            candidate_id=candidate_id,
            suite_id=suite.suite_id,
            suite_sha256=suite.suite_sha256,
            track=bundle["track"],
            task_id=task_id,
            category=suite.task_categories[task_id],
            outcome=identity["outcome"],
            evidence_ref=evidence,
            source_commit_sha=commit,
            run_id=run_id,
        ))
    return tuple(candidates)


def evaluate_capability_runs(
    suite: BenchmarkSuite,
    bundles: Iterable[dict[str, Any]],
    *,
    expected_track: str | None = None,
) -> CapabilityEvaluation:
    """Aggregate only complete, exact-suite runs; native/Qwen/hybrid stay separate."""
    try:
        items = tuple(bundles)
    except TypeError as exc:
        raise LearningEvaluationError("bundles must be an iterable of completed run bundles") from exc
    if not items:
        raise LearningEvaluationError("at least one completed run is required")

    seen_runs: set[str] = set()
    tracks: set[str] = set()
    commits: set[str] = set()
    run_ids: list[str] = []
    category_totals: dict[str, dict[str, int]] = {}
    passed = failed = 0

    for bundle in items:
        if not isinstance(bundle, dict):
            raise LearningEvaluationError("each run bundle must be an object")
        try:
            score = score_run_bundle(suite, bundle)
        except (TypeError, ValueError, KeyError) as exc:
            raise LearningEvaluationError(f"run bundle rejected: {exc}") from exc
        run_id, commit = _validate_run_identity(bundle)
        if run_id in seen_runs:
            raise LearningEvaluationError("duplicate run_id; repeated evidence cannot inflate sample size")
        seen_runs.add(run_id)
        run_ids.append(run_id)
        commits.add(commit)
        tracks.add(bundle["track"])
        if expected_track is not None and bundle["track"] != expected_track:
            raise LearningEvaluationError("run track differs from expected_track")
        for result in bundle["results"]:
            task_id = result["task_id"]
            category = suite.task_categories[task_id]
            bucket = category_totals.setdefault(category, {"passed": 0, "failed": 0})
            if result["passed"]:
                passed += 1
                bucket["passed"] += 1
            else:
                failed += 1
                bucket["failed"] += 1

    if len(tracks) != 1:
        raise LearningEvaluationError("native, Qwen-only and hybrid runs must never be aggregated together")
    track = next(iter(tracks))
    total = passed + failed
    by_category = {}
    for category, counts in sorted(category_totals.items()):
        count = counts["passed"] + counts["failed"]
        by_category[category] = {
            **counts,
            "total": count,
            "pass_rate": round(counts["passed"] / count, 6),
        }
    return CapabilityEvaluation(
        suite_id=suite.suite_id,
        suite_sha256=suite.suite_sha256,
        track=track,
        run_count=len(items),
        task_count=total,
        passed=passed,
        failed=failed,
        pass_rate=round(passed / total, 6),
        by_category=by_category,
        source_commits=tuple(sorted(commits)),
        run_ids=tuple(run_ids),
        status="measured_development_suite",
        generalization_claim="not_established",
        limitations=(
            "Only completed runs with exact suite hashes and exact task coverage are included.",
            "This suite contains public development tasks, not a sealed held-out set.",
            "Repeated tasks across runs are repeated observations, not independent task coverage.",
            "A pass rate is not proof of reasoning quality, causal learning, or general intelligence.",
            "This report does not authenticate evidence references or test execution.",
            "No knowledge store, model weights, or external service was modified.",
        ),
    )



@dataclass(frozen=True)
class PairedCapabilityComparison:
    suite_id: str
    suite_sha256: str
    left_track: str
    right_track: str
    left_run_id: str
    right_run_id: str
    left_commit_sha: str
    right_commit_sha: str
    left_model_id: str | None
    right_model_id: str | None
    left_passed: int
    right_passed: int
    task_count: int
    paired: dict[str, Any]
    status: str = "measured_paired_development_comparison"
    generalization_claim: str = "not_established"
    limitations: tuple[str, ...] = (
        "Both bundles must be completed runs over the exact same frozen public suite.",
        "This is a paired development-suite comparison, not a sealed holdout result.",
        "The evaluator validates metadata shape but does not authenticate artifact references or model identity.",
        "A small task set cannot establish broad capability parity or generalization.",
        "No model inference, training, network call, or persistent write is performed.",
    )

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["limitations"] = list(self.limitations)
        return result


def compare_capability_bundles(
    suite: BenchmarkSuite,
    left: dict[str, Any],
    right: dict[str, Any],
    *,
    left_track: str = "dw_native",
    right_track: str = "qwen_only",
) -> PairedCapabilityComparison:
    """Compare two already-produced runs task-by-task; this function runs no models."""
    from .native_engine import compare_paired

    if left_track == right_track:
        raise LearningEvaluationError("paired comparison requires two distinct tracks")
    if {left_track, right_track} != {"dw_native", "qwen_only"}:
        raise LearningEvaluationError("this comparison gate accepts DW-native versus Qwen-only only")
    validated: dict[str, tuple[str, str, dict[str, Any]]] = {}
    for label, bundle, expected in (
        ("left", left, left_track),
        ("right", right, right_track),
    ):
        try:
            score = score_run_bundle(suite, bundle)
        except (TypeError, ValueError, KeyError) as exc:
            raise LearningEvaluationError(f"{label} run bundle rejected: {exc}") from exc
        run_id, commit = _validate_run_identity(bundle)
        if bundle["track"] != expected:
            raise LearningEvaluationError(f"{label} run is not the declared {expected} track")
        validated[label] = (run_id, commit, score)

    left_id, left_commit, left_score = validated["left"]
    right_id, right_commit, right_score = validated["right"]
    if left_id == right_id:
        raise LearningEvaluationError("paired runs must have distinct run IDs")
    if left_score["attempted"] != right_score["attempted"]:
        raise LearningEvaluationError("paired runs must cover the same exact suite")
    left_model = left["config"].get("model_id")
    right_model = right["config"].get("model_id")
    return PairedCapabilityComparison(
        suite_id=suite.suite_id,
        suite_sha256=suite.suite_sha256,
        left_track=left_track,
        right_track=right_track,
        left_run_id=left_id,
        right_run_id=right_id,
        left_commit_sha=left_commit,
        right_commit_sha=right_commit,
        left_model_id=left_model,
        right_model_id=right_model,
        left_passed=left_score["passed"],
        right_passed=right_score["passed"],
        task_count=left_score["attempted"],
        paired=compare_paired(suite, left["results"], right["results"]),
    )
