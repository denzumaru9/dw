"""Bounded recovery policy; no implicit retries for risky work."""
from dataclasses import dataclass
@dataclass(frozen=True)
class RecoveryDecision:
    action:str; reason:str; retry_allowed:bool
def classify_recovery(*,failure_kind:str,attempts:int,risk:str,validation_failed:bool=False)->RecoveryDecision:
    if attempts<0: raise ValueError("attempts cannot be negative.")
    if risk in {"high","critical"}: return RecoveryDecision("escalate","High-risk work requires explicit human authorization.",False)
    if attempts>=2: return RecoveryDecision("block","Retry budget exhausted; preserve evidence.",False)
    if validation_failed: return RecoveryDecision("repair","Use deterministic validation feedback for one bounded repair.",True)
    if failure_kind in {"provider_unavailable","timeout","transient_io"}: return RecoveryDecision("retry_once","Transient failure permits at most one retry.",attempts==0)
    return RecoveryDecision("block","No safe deterministic recovery strategy established.",False)
