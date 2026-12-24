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
from .review import verify_review_coverage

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
    def assess_worktree(self, *, reviewer: Callable[[list[str]], ReviewResult],
                        validation_commands: list[ValidationCommand] | None = None) -> dict:
        """Primary post-generation gate for the real HEAD-relative repository diff."""
        import hashlib
        import subprocess
        diff = subprocess.run(
            ["git", "diff", "--binary", "HEAD", "--"], cwd=self.repository,
            capture_output=True, check=True,
        ).stdout
        names = subprocess.run(
            ["git", "diff", "--name-only", "HEAD", "--"], cwd=self.repository,
            capture_output=True, text=True, check=True,
        ).stdout.splitlines()
        paths = sorted(set(names))
        digest = hashlib.sha256(diff).hexdigest()
        if not diff or not paths:
            self.memory.append("pipeline_blocked", {"stage":"evidence", "reason":"empty_head_diff"})
            return {"state":"blocked", "changed_paths":paths, "reason":"No actual HEAD-relative source diff."}
        commands = validation_commands or [
            ValidationCommand("git-diff-check", ("git", "diff", "--check"), timeout_seconds=60),
            ValidationCommand("python-source-compilation", ("python", "-m", "compileall", "-q", "."), timeout_seconds=180),
        ]
        validation = run_validation(self.repository, commands)
        self.memory.append("pipeline_validation_evidence", {
            "changed_paths":paths, "diff_sha256":digest, "validation_passed":bool(validation.get("passed")),
            "checks":[{"name":item.get("name"),"passed":item.get("passed"),"returncode":item.get("returncode")} for item in validation.get("checks",[])],
        })
        if not validation.get("passed"):
            return {"state":"blocked", "changed_paths":paths, "diff_sha256":digest,
                    "validation":validation, "reason":"Unified pipeline validation failed."}
        quality = run_quality_gate(self.repository, paths)
        self.memory.append("pipeline_quality_evidence", {
            "changed_paths":paths, "diff_sha256":digest,
            "quality_passed":bool(quality.get("passed")),
            "finding_count":len(quality.get("findings", [])),
        })
        if not quality.get("passed"):
            return {"state":"blocked", "changed_paths":paths, "diff_sha256":digest,
                    "validation":validation, "quality":quality, "reason":"Deterministic quality gate rejected the actual diff."}
        import inspect
        try:
            parameters = inspect.signature(reviewer).parameters.values()
            contextual = any(item.kind == inspect.Parameter.VAR_POSITIONAL for item in parameters) or len(inspect.signature(reviewer).parameters) >= 4
        except (TypeError, ValueError):
            contextual = False
        result = reviewer(paths, validation, quality, digest) if contextual else reviewer(paths)
        coverage = verify_review_coverage(paths, list(result.reviewed_paths), list(result.findings)) if isinstance(result, ReviewResult) else None
        if (not isinstance(result, ReviewResult) or not result.complete or not result.approved
                or coverage is None or not coverage.complete or not coverage.approved):
            self.memory.append("pipeline_blocked", {"stage":"review", "changed_paths":paths,
                "diff_sha256":digest, "reason":getattr(result,"reason","Invalid reviewer result")})
            return {"state":"blocked", "changed_paths":paths, "diff_sha256":digest,
                    "validation":validation, "quality":quality, "reason":"Diff-bound independent review did not approve."}
        self.memory.append("pipeline_accepted", {"changed_paths":paths, "diff_sha256":digest,
            "quality_passed":True, "reviewed_paths":list(result.reviewed_paths)})
        return {"state":"accepted", "changed_paths":paths, "diff_sha256":digest,
                "validation":validation, "quality":quality, "reviewed_paths":list(result.reviewed_paths),
                "reason":"Actual diff passed deterministic quality and independent review gates."}

    def run(self,*,task:Task,patches:list[FilePatch],validation_commands:list[ValidationCommand],reviewer:Callable[[list[str]],ReviewResult],head_branch:str,base_sha:str,required_checks:list[str],task_authorized:bool=False,high_risk_authorized:bool=False,self_modification_authorized:bool=False,security_scope_authorized:bool=False,repairer:Callable[[list[str],dict,dict,int],list[FilePatch]]|None=None,max_repair_attempts:int=2)->PipelineResult:
        if not 0 <= max_repair_attempts <= 2:
            raise ValueError("max_repair_attempts must be between 0 and 2.")
        paths=tuple(sorted(p.path for p in patches))
        state=next_state("queued",GateEvidence(task_authorized=task_authorized))
        state=next_state(state,GateEvidence(paths_authorized=bool(task.allowed_paths)))
        self.memory.append("pipeline_started",{"task_id":task.id,"paths":paths,"risk":task.risk,
            "repair_budget":max_repair_attempts,"repair_enabled":repairer is not None})
        if state=="blocked": return PipelineResult(state,paths,{}, {},None,None,None,"Task paths are not explicitly authorized.")
        try:
            execute_task_patches(self.repository,task,patches,high_risk_authorized=high_risk_authorized,self_modification_authorized=self_modification_authorized,security_scope_authorized=security_scope_authorized)
        except Exception as exc:
            self.memory.append("pipeline_blocked",{"task_id":task.id,"stage":"execution","error":str(exc)[:1000]})
            return PipelineResult("blocked",paths,{}, {},None,None,None,f"Execution blocked: {exc}")
        state=next_state("executing",GateEvidence())
        validation=run_validation(self.repository,validation_commands)
        quality=run_quality_gate(self.repository,list(paths))
        repair_history=[]
        previous_failure_fingerprint=None
        for repair_attempt in range(1, max_repair_attempts + 1):
            if validation["passed"] and quality["passed"]:
                break
            failure_payload={"validation":validation,"quality":quality}
            fingerprint=__import__("hashlib").sha256(
                __import__("json").dumps(failure_payload,sort_keys=True,default=str).encode("utf-8")
            ).hexdigest()
            if fingerprint==previous_failure_fingerprint:
                break
            previous_failure_fingerprint=fingerprint
            if repairer is None:
                break
            self.memory.append("pipeline_repair_requested",{
                "task_id":task.id,"attempt":repair_attempt,"failure_fingerprint":fingerprint,
                "failed_checks":[{"name":item["name"],"returncode":item.get("returncode")} for item in validation.get("checks",[]) if not item.get("passed")],
                "quality_findings":[{"path":item.get("path"),"rule":item.get("rule"),"severity":item.get("severity")} for item in quality.get("findings",[])],
            })
            try:
                repair_patches=repairer(list(paths),validation,quality,repair_attempt)
                if not isinstance(repair_patches,list) or not repair_patches:
                    raise ValueError("Repairer returned no bounded patch set.")
                repaired_paths=execute_task_patches(
                    self.repository,task,repair_patches,high_risk_authorized=high_risk_authorized,self_modification_authorized=self_modification_authorized,security_scope_authorized=security_scope_authorized
                )
                paths=tuple(sorted(set(paths)|set(repaired_paths)))
                validation=run_validation(self.repository,validation_commands)
                quality=run_quality_gate(self.repository,list(paths))
                repair_history.append({"attempt":repair_attempt,"changed_paths":repaired_paths,
                    "validation_passed":validation["passed"],"quality_passed":quality["passed"]})
                repair_fingerprint=__import__("hashlib").sha256(
                    __import__("json").dumps(
                        [{"path":patch.path,"content":patch.content} for patch in repair_patches],
                        sort_keys=True,ensure_ascii=False,separators=(",",":")
                    ).encode("utf-8")
                ).hexdigest()
                self.memory.append("pipeline_repair_result",{
                    "task_id":task.id,"attempt":repair_attempt,"changed_paths":repaired_paths,
                    "failure_fingerprint":fingerprint,"repair_fingerprint":repair_fingerprint,
                    "validation_passed":validation["passed"],"quality_passed":quality["passed"],
                    "failed_checks":[item.get("name") for item in validation.get("checks",[]) if not item.get("passed")],
                    "quality_rules":[item.get("rule") for item in quality.get("findings",[])],
                    "repair_strategy":"bounded_model_repair",
                })
                if validation["passed"] and quality["passed"]:
                    try:
                        from .verified_learning_sync import enqueue_verified_repair_pattern
                        original_checks = [
                            item.get("name", "unknown")
                            for item in failure_payload["validation"].get("checks", [])
                            if not item.get("passed")
                        ]
                        enqueue_verified_repair_pattern(
                            self.memory,
                            installation_id=__import__("os").getenv("DW_MEMORY_INSTALLATION_ID"),
                            task_id=task.id,
                            failure_fingerprint=fingerprint,
                            repair_fingerprint=repair_fingerprint,
                            changed_paths=list(repaired_paths),
                            failed_checks=original_checks,
                            verified_checks=max(1, min(100, len(validation.get("checks", [])) + 1)),
                            task_title=task.title,
                        )
                    except Exception as sync_error:
                        self.memory.append("hosted_memory_sync_deferred", {
                            "task_id": task.id, "reason": type(sync_error).__name__,
                        })
            except Exception as exc:
                self.memory.append("pipeline_repair_failed",{
                    "task_id":task.id,"attempt":repair_attempt,"error":str(exc)[:1200],
                })
                break
        if not validation["passed"] or not quality["passed"]:
            self.memory.append("pipeline_blocked",{"task_id":task.id,"stage":"validation",
                "failed_checks":[item.get("name") for item in validation.get("checks",[]) if not item.get("passed")],
                "quality_findings":[{"path":item.get("path"),"rule":item.get("rule")} for item in quality.get("findings",[])],
                "repair_history":repair_history})
            return PipelineResult("blocked",paths,validation,quality,None,None,None,
                "Validation or deterministic quality gate failed after bounded repair.")
        state=next_state(state,GateEvidence(validation_passed=True))
        review=reviewer(list(paths))
        coverage = verify_review_coverage(list(paths), list(review.reviewed_paths), list(review.findings)) if isinstance(review, ReviewResult) else None
        if not isinstance(review,ReviewResult) or not review.complete or not review.approved or coverage is None or not coverage.complete or not coverage.approved:
            self.memory.append("pipeline_blocked",{"task_id":task.id,"stage":"review","reason":getattr(review,"reason","Invalid reviewer result")})
            return PipelineResult("blocked",paths,validation,quality,review if isinstance(review,ReviewResult) else None,None,None,"Independent review was incomplete or not approved.")
        state="ready_for_pr"
        plan=build_pull_request_plan(title=f"DW: {task.title}",summary=task.description or task.title,head=head_branch,changed_paths=list(paths),checks=required_checks)
        key=idempotency_key(task.id,base_sha,list(paths))
        self.memory.append("pull_request_proposed",{"task_id":task.id,"head":head_branch,"base_sha":base_sha,"paths":paths,"idempotency_key":key,"state":state,"validation_passed":validation["passed"],"quality_passed":quality["passed"],"reviewed_paths":list(review.reviewed_paths),"review_findings":list(review.findings)})
        return PipelineResult(state,paths,validation,quality,review,plan,key,"Validated, quality-checked and reviewed; PR proposal prepared. Merge/deployment not performed.")
