"""Deterministic end-to-end task pipeline through reviewable PR planning."""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from .autonomy import GateEvidence,next_state
from .contracts import ReviewResult,Task
from .execution import execute_task_patches
from .github import PullRequestPlan,build_pull_request_plan,idempotency_key
from .memory import EngineeringMemory
from .patches import FilePatch
from .quality import run_quality_gate
from .validation import ValidationCommand,run_validation

@dataclass(frozen=True)
class PipelineResult:
    state:str
    changed_paths:tuple[str,...]
    validation:dict
    quality:dict
    review:ReviewResult|None
    pull_request:PullRequestPlan|None
    idempotency_key:str|None
    reason:str

class EngineeringPipeline:
    """Runs a bounded local task and prepares a PR proposal; never merges or deploys."""
    def __init__(self,repository:Path,memory:EngineeringMemory):
        self.repository=repository.resolve(strict=True); self.memory=memory
    def run(self,*,task:Task,patches:list[FilePatch],validation_commands:list[ValidationCommand],reviewer:Callable[[list[str]],ReviewResult],head_branch:str,base_sha:str,required_checks:list[str],high_risk_authorized:bool=False)->PipelineResult:
        paths=tuple(sorted(p.path for p in patches))
        state=next_state("queued",__import__("dw_engine.autonomy",fromlist=["GateEvidence"]).GateEvidence(task_authorized=True))
        state=next_state(state,__import__("dw_engine.autonomy",fromlist=["GateEvidence"]).GateEvidence(paths_authorized=bool(task.allowed_paths)))
        self.memory.append("pipeline_started",{"task_id":task.id,"paths":paths,"risk":task.risk})
        if state=="blocked": return PipelineResult(state,paths,{}, {},None,None,None,"Task paths are not explicitly authorized.")
        try:
            execute_task_patches(self.repository,task,patches,high_risk_authorized=high_risk_authorized)
        except Exception as exc:
            self.memory.append("pipeline_blocked",{"task_id":task.id,"stage":"execution","error":str(exc)[:1000]})
            return PipelineResult("blocked",paths,{}, {},None,None,None,f"Execution blocked: {exc}")
        state=next_state("executing",__import__("dw_engine.autonomy",fromlist=["GateEvidence"]).GateEvidence())
        validation=run_validation(self.repository,validation_commands)
        quality=run_quality_gate(self.repository,list(paths))
        if not validation["passed"] or not quality["passed"]:
            self.memory.append("pipeline_blocked",{"task_id":task.id,"stage":"validation","validation":validation,"quality":quality})
            return PipelineResult("blocked",paths,validation,quality,None,None,None,"Validation or deterministic quality gate failed.")
        state=next_state(state,__import__("dw_engine.autonomy",fromlist=["GateEvidence"]).GateEvidence(validation_passed=True))
        review=reviewer(list(paths))
        if not isinstance(review,ReviewResult) or not review.complete or not review.approved or set(review.reviewed_paths)!=set(paths):
            self.memory.append("pipeline_blocked",{"task_id":task.id,"stage":"review","reason":getattr(review,"reason","Invalid reviewer result")})
            return PipelineResult("blocked",paths,validation,quality,review if isinstance(review,ReviewResult) else None,None,None,"Independent review was incomplete or not approved.")
        state=next_state(state,__import__("dw_engine.autonomy",fromlist=["GateEvidence"]).GateEvidence(review_complete=True,review_approved=True,required_checks_passed=True))
        if state!="ready_to_merge":
            return PipelineResult("blocked",paths,validation,quality,review,None,None,"Acceptance state machine rejected the review result.")
        plan=build_pull_request_plan(title=f"DW: {task.title}",summary=task.description or task.title,head=head_branch,changed_paths=list(paths),checks=required_checks)
        key=idempotency_key(task.id,base_sha,list(paths))
        self.memory.append("pull_request_proposed",{"task_id":task.id,"head":head_branch,"base_sha":base_sha,"paths":paths,"idempotency_key":key,"state":state})
        return PipelineResult(state,paths,validation,quality,review,plan,key,"Validated, quality-checked and reviewed; PR proposal prepared. Merge/deployment not performed.")
