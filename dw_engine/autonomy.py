"""Explicit autonomous state machine with hard acceptance gates."""
from dataclasses import dataclass
@dataclass(frozen=True)
class GateEvidence:
    task_authorized:bool=False; paths_authorized:bool=False; validation_passed:bool=False; review_complete:bool=False; review_approved:bool=False; required_checks_passed:bool=False; merge_authorized:bool=False; deployment_authorized:bool=False
def next_state(state:str,evidence:GateEvidence,*,risk:str="normal")->str:
    gates={"queued":("planned",evidence.task_authorized),"planned":("executing",evidence.paths_authorized),"executing":("validating",True),"validating":("reviewing",evidence.validation_passed),"reviewing":("ready_to_merge",evidence.review_complete and evidence.review_approved and evidence.required_checks_passed),"ready_to_merge":("merged",evidence.merge_authorized and risk not in {"high","critical"}),"merged":("ready_to_deploy",True),"ready_to_deploy":("deployed",evidence.deployment_authorized and risk not in {"high","critical"})}
    if state in {"blocked","failed","deployed"}: return state
    if state not in gates: raise ValueError(f"Unknown state: {state}")
    target,allowed=gates[state]; return target if allowed else "blocked"
