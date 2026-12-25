"""Compose DW-native synthesis output into a review-only patch report."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .native_engine import NativeEngineeringDraft
from .native_patch import PatchProposal, create_patch_proposal
from .native_patch_impact import PatchImpactReport, analyze_python_patch_impact


@dataclass(frozen=True)
class NativePatchReview:
    status: str
    proposal: PatchProposal
    impact: PatchImpactReport
    review_required: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "proposal": self.proposal.to_dict(),
            "impact": self.impact.to_dict(),
            "review_required": self.review_required,
        }


def prepare_native_patch_review(
    target_path: str,
    original_content: str,
    proposed_content: str,
    *,
    expected_base_sha256: str,
) -> NativePatchReview:
    """Return a hash-bound diff plus AST impact signals without applying it."""
    proposal = create_patch_proposal(
        target_path, original_content, proposed_content,
        expected_base_sha256=expected_base_sha256,
    )
    if not target_path.endswith(".py"):
        raise ValueError("composed structural patch review currently supports Python only")
    impact = analyze_python_patch_impact(
        target_path, original_content, proposed_content,
        expected_base_sha256=expected_base_sha256,
    )
    return NativePatchReview(
        status="ready_for_human_review",
        proposal=proposal,
        impact=impact,
        review_required=True,
    )


def prepare_synthesis_patch_review(
    draft: NativeEngineeringDraft,
    original_content: str,
    *,
    expected_base_sha256: str,
) -> NativePatchReview:
    """Turn a ready native synthesis draft into a review-only patch report.

    The target must be the single path explicitly accepted by draft preparation.
    No source file is opened or modified; original_content is caller supplied.
    """
    if not isinstance(draft, NativeEngineeringDraft):
        raise TypeError("draft must be a NativeEngineeringDraft")
    if draft.status != "ready_for_review" or not draft.target_path or not draft.generated_source:
        raise ValueError("only a ready native engineering draft can become a patch review")
    if tuple(draft.task_spec.get("target_paths", ())) != (draft.target_path,):
        raise ValueError("draft target does not match its explicit task-spec path")
    return prepare_native_patch_review(
        draft.target_path,
        original_content,
        draft.generated_source,
        expected_base_sha256=expected_base_sha256,
    )
