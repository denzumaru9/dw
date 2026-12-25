"""Hash-bound, explicitly untrusted regression evidence for native patch reviews.

This module validates the shape and linkage of caller-supplied test records. It
cannot authenticate that a CI system actually ran them; every accepted record
therefore remains provided_unverified and can never independently approve a patch.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any, Iterable

from .native_patch_review import NativePatchReview

_SHA = re.compile(r"[0-9a-f]{40}\Z")
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_ALLOWED_OUTCOMES = {"passed", "failed", "skipped"}


class RegressionEvidenceError(ValueError):
    """Regression evidence is malformed, duplicated, or bound to another patch."""


@dataclass(frozen=True)
class RegressionTestEvidence:
    test_id: str
    command: str
    outcome: str
    source_commit_sha: str
    base_sha256: str
    proposed_sha256: str
    run_url: str | None = None


@dataclass(frozen=True)
class RegressionEvidenceReport:
    status: str
    trust_level: str
    source_commit_sha: str
    base_sha256: str
    proposed_sha256: str
    total: int
    passed: int
    failed: int
    skipped: int
    tests: tuple[RegressionTestEvidence, ...]
    limitations: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["tests"] = [asdict(item) for item in self.tests]
        result["limitations"] = list(self.limitations)
        return result


def validate_regression_evidence(
    evidence: Iterable[RegressionTestEvidence],
    *,
    expected_source_commit_sha: str,
    expected_base_sha256: str,
    expected_proposed_sha256: str,
) -> RegressionEvidenceReport:
    """Validate records against one exact source commit and proposed patch.

    Passing records only establish that the supplied claims are internally
    consistent. The function deliberately does not authenticate run_url or
    treat caller-supplied outcomes as CI attestations.
    """
    if not isinstance(expected_source_commit_sha, str) or not _SHA.fullmatch(expected_source_commit_sha):
        raise RegressionEvidenceError("a full lowercase 40-character source commit SHA is required")
    if not isinstance(expected_base_sha256, str) or not _SHA256.fullmatch(expected_base_sha256):
        raise RegressionEvidenceError("a lowercase 64-character base SHA-256 is required")
    if not isinstance(expected_proposed_sha256, str) or not _SHA256.fullmatch(expected_proposed_sha256):
        raise RegressionEvidenceError("a lowercase 64-character proposed SHA-256 is required")

    try:
        records = tuple(evidence)
    except TypeError as exc:
        raise RegressionEvidenceError("evidence must be an iterable of test records") from exc
    if not records:
        return RegressionEvidenceReport(
            "pending_validation", "none", expected_source_commit_sha,
            expected_base_sha256, expected_proposed_sha256, 0, 0, 0, 0, (),
            ("No regression evidence was supplied.",),
        )

    seen: set[str] = set()
    for item in records:
        if not isinstance(item, RegressionTestEvidence):
            raise RegressionEvidenceError("each evidence item must be RegressionTestEvidence")
        if not isinstance(item.test_id, str) or not item.test_id.strip():
            raise RegressionEvidenceError("test_id must be non-empty")
        if item.test_id in seen:
            raise RegressionEvidenceError("duplicate test_id: " + item.test_id)
        seen.add(item.test_id)
        if not isinstance(item.command, str) or not item.command.strip():
            raise RegressionEvidenceError("test command must be non-empty")
        if not isinstance(item.outcome, str) or item.outcome not in _ALLOWED_OUTCOMES:
            raise RegressionEvidenceError("outcome must be passed, failed, or skipped")
        if item.source_commit_sha != expected_source_commit_sha:
            raise RegressionEvidenceError("test evidence references a different source commit")
        if item.base_sha256 != expected_base_sha256:
            raise RegressionEvidenceError("test evidence references a different patch base")
        if item.proposed_sha256 != expected_proposed_sha256:
            raise RegressionEvidenceError("test evidence references a different proposed patch")
        if item.run_url is not None and (
            not isinstance(item.run_url, str)
            or not item.run_url.startswith("https://github.com/")
            or "/actions/runs/" not in item.run_url
        ):
            raise RegressionEvidenceError("run_url must be a GitHub Actions run URL when supplied")

    passed = sum(item.outcome == "passed" for item in records)
    failed = sum(item.outcome == "failed" for item in records)
    skipped = sum(item.outcome == "skipped" for item in records)
    status = "provided_unverified" if passed == len(records) else "validation_blocked"
    return RegressionEvidenceReport(
        status, "provided_unverified", expected_source_commit_sha,
        expected_base_sha256, expected_proposed_sha256, len(records),
        passed, failed, skipped, records,
        (
            "Evidence is caller-supplied and has not been authenticated against GitHub Actions.",
            "Matching hashes bind the claim to a source snapshot and patch; they do not prove the test command ran.",
            "A provided_unverified report is not a patch approval or a verified regression pass.",
        ),
    )



def validate_patch_review_regression_evidence(
    review: NativePatchReview,
    evidence: Iterable[RegressionTestEvidence],
    *,
    source_commit_sha: str,
) -> RegressionEvidenceReport:
    """Validate evidence against the exact hashes carried by a patch review."""
    if not isinstance(review, NativePatchReview):
        raise RegressionEvidenceError("review must be a NativePatchReview")
    return validate_regression_evidence(
        evidence,
        expected_source_commit_sha=source_commit_sha,
        expected_base_sha256=review.proposal.base_sha256,
        expected_proposed_sha256=review.proposal.proposed_sha256,
    )
