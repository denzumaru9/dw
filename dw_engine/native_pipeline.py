"""Read-only DW-native engineering pipeline composition.

Connects task understanding, bounded synthesis, patch review, and regression-
evidence intake. It never reads/writes repository files, executes generated
code or tests, calls a model, or accesses the network.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from typing import Any

from .native_engine import DebuggingCase, EngineeringPlan, KnowledgeContext, NativeEngineeringDraft, open_debugging_case, prepare_native_engineering_draft
from .native_patch_review import NativePatchReview, prepare_synthesis_patch_review
from .native_patch_validation import (
    RegressionEvidenceReport,
    RegressionTestEvidence,
    validate_patch_review_regression_evidence,
)


@dataclass(frozen=True)
class NativePipelineReport:
    status: str
    stages: tuple[tuple[str, str], ...]
    draft: NativeEngineeringDraft
    debugging_case: DebuggingCase | None
    patch_review: NativePatchReview | None
    regression_evidence: RegressionEvidenceReport | None
    limitations: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "stages": {name: state for name, state in self.stages},
            "draft": {
                "status": self.draft.status,
                "task_spec": self.draft.task_spec,
                "plan_order": list(self.draft.plan_order),
                "target_path": self.draft.target_path,
                "generated_source": self.draft.generated_source,
                "reason": self.draft.reason,
                "knowledge_context": (
                    asdict(self.draft.knowledge_context)
                    if self.draft.knowledge_context is not None else None
                ),
            },
            "debugging_case": asdict(self.debugging_case) if self.debugging_case else None,
            "patch_review": self.patch_review.to_dict() if self.patch_review else None,
            "regression_evidence": (
                self.regression_evidence.to_dict()
                if self.regression_evidence else None
            ),
            "limitations": list(self.limitations),
        }


def prepare_native_engineering_pipeline(
    request: str,
    original_content: str,
    *,
    expected_source_commit_sha: str,
    expected_base_sha256: str,
    plan: EngineeringPlan | None = None,
    ir: dict[str, Any] | None = None,
    regression_evidence: tuple[RegressionTestEvidence, ...] = (),
    db_path=None,
    max_knowledge_chars: int = 5000,
    verified_learning_context: str = "",
    debugging_evidence: str = "",
) -> NativePipelineReport:
    """Compose the deterministic path over caller-provided source snapshots.

    The original source is not resolved from Git. All outputs remain proposals.
    Supplied regression records are shape/hash checked but remain unverified.
    """
    draft = prepare_native_engineering_draft(
        request, plan=plan, ir=ir, db_path=db_path,
        max_knowledge_chars=max_knowledge_chars,
    )
    if not isinstance(verified_learning_context, str) or len(verified_learning_context) > 12000:
        raise ValueError("verified_learning_context must be bounded text")
    if draft.status == "ready_for_review" and verified_learning_context.strip():
        existing = draft.knowledge_context
        base_text = existing.text if existing is not None else ""
        learning = verified_learning_context.strip()
        separator = "\n[VERIFIED ENGINEERING LEARNING — hash-chain checked successful outcomes]\n"
        merged = (learning + separator + base_text)[:max_knowledge_chars]
        draft = replace(draft, knowledge_context=KnowledgeContext(
            query=request,
            text=merged,
            character_count=len(merged),
            provenance_status="verified_journal_learning_plus_aggregate_knowledge",
            source_ids=(),
            limitation=(
                "Learning context is drawn only from successful validated journal outcomes "
                "and verified hosted repair envelopes; item-level repository provenance remains limited."
            ),
        ))

    if not isinstance(debugging_evidence, str) or len(debugging_evidence) > 12000:
        raise ValueError("debugging_evidence must be bounded text")
    debugging_case = open_debugging_case(debugging_evidence) if debugging_evidence.strip() else None
    if debugging_case is not None:
        debugging_case.validate()

    if draft.status != "ready_for_review":
        return NativePipelineReport(
            status="blocked" if draft.status == "blocked" else "unsupported",
            stages=(
                ("instruction_understanding", "completed"),
                ("knowledge_and_planning", "completed" if draft.plan_order else "not_reached"),
                ("code_synthesis", draft.status),
                ("debugging", "classified_unconfirmed" if debugging_case else "no_failure_evidence"),
                ("patch_review", "not_reached"),
                ("regression_validation", "not_reached"),
                ("evaluation", "not_reached"),
            ),
            draft=draft, debugging_case=debugging_case, patch_review=None, regression_evidence=None,
            limitations=(
                "The request did not produce a supported, explicitly authorized Python draft.",
                "No repository file was read or changed; no code or tests were executed.",
            ),
        )

    review = prepare_synthesis_patch_review(
        draft, original_content, expected_base_sha256=expected_base_sha256,
    )
    evidence_report = validate_patch_review_regression_evidence(
        review, regression_evidence, source_commit_sha=expected_source_commit_sha,
    )
    status = (
        "validation_blocked"
        if evidence_report.status == "validation_blocked"
        else "pending_validation"
    )
    evaluation_state = (
        "blocked"
        if evidence_report.status == "validation_blocked"
        else "awaiting_authenticated_execution_and_evidence"
    )
    return NativePipelineReport(
        status=status,
        stages=(
            ("instruction_understanding", "completed"),
            ("knowledge_and_planning", "completed"),
            ("code_synthesis", "completed"),
            ("debugging", "classified_unconfirmed" if debugging_case else "no_failure_evidence"),
            ("patch_review", "ready_for_human_review"),
            ("regression_validation", evidence_report.status),
            ("evaluation", evaluation_state),
        ),
        draft=draft, debugging_case=debugging_case, patch_review=review, regression_evidence=evidence_report,
        limitations=(
            "The source snapshot is caller-supplied and is not independently resolved from the repository.",
            "Patch review is proposal-only; it does not apply or commit the patch.",
            "Generated code and regression commands are not executed by this pipeline.",
            "Caller-supplied regression records remain unverified and cannot approve a patch.",
            "The current natural-language grammar supports only a narrow Python subset.",
        ),
    )
