"""Evidence-classified, bounded recovery policy with fail-closed authorization."""
from dataclasses import dataclass

@dataclass(frozen=True)
class RecoveryDecision:
    action: str
    reason: str
    retry_allowed: bool
    owner_input_required: bool = False


_MECHANICAL = {
    "output_json", "summary_contract", "patch_context_mismatch",
    "patch_locality", "source_contract", "runtime_exception",
    "transient_io", "timeout", "provider_unavailable",
}
_DECISION_REQUIRED = {"missing_product_intent", "ambiguous_acceptance", "missing_required_input"}
_AUTH_REQUIRED = {"authorization", "protected_path", "high_risk_change"}


def classify_recovery(*, failure_kind: str, attempts: int, risk: str,
                      validation_failed: bool = False,
                      evidence_available: bool = True) -> RecoveryDecision:
    """Choose recovery from root-cause class; retries never create owner questions."""
    if isinstance(attempts, bool) or attempts < 0:
        raise ValueError("attempts must be a non-negative integer.")
    if risk not in {"low", "normal", "high", "critical"}:
        raise ValueError("unknown task risk.")
    kind = str(failure_kind or "").strip().lower()
    if kind in _AUTH_REQUIRED or risk in {"high", "critical"}:
        return RecoveryDecision(
            "escalate", "Protected or high-risk work requires explicit owner authorization.",
            False, True,
        )
    if kind in _DECISION_REQUIRED:
        return RecoveryDecision(
            "ask_owner", "A product decision or required input is genuinely missing.",
            False, True,
        )
    if not evidence_available:
        return RecoveryDecision(
            "collect_evidence", "Insufficient concrete evidence; capture the failing command and source context.",
            False, False,
        )
    if kind in _MECHANICAL or validation_failed:
        if attempts >= 2:
            return RecoveryDecision(
                "blocked_with_diagnostics",
                "Bounded mechanical repair budget exhausted; preserve exact evidence and continue independent work.",
                False, False,
            )
        return RecoveryDecision(
            "repair", "Repair the identified mechanical root cause using exact source and validator evidence.",
            True, False,
        )
    if attempts >= 2:
        return RecoveryDecision(
            "blocked_with_diagnostics", "Retry budget exhausted; do not convert retries into an owner question.",
            False, False,
        )
    return RecoveryDecision(
        "diagnose", "Classify the earliest failing invariant before selecting a repair.",
        False, False,
    )
