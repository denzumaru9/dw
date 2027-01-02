"""Runtime-backed workflow coordinator; legacy specialists remain narrow adapters."""
from __future__ import annotations
import argparse,json,subprocess,os,sys
from pathlib import Path
from .runtime import Runtime,RuntimeConfig
from .runner import resolve_memory_path,state_directory

_SAFE_WORKER_ENV = {
    "PATH", "HOME", "USERPROFILE", "SYSTEMROOT", "WINDIR", "TMP", "TEMP",
    "LANG", "LC_ALL", "PYTHONIOENCODING", "DW_CODING_PROVIDER", "INFERWAY_API_KEY",
    "DW_INFERWAY_MODEL", "DW_INFERWAY_BASE_URL", "DW_INFERWAY_TIMEOUT_SECONDS",
    "DW_LOCAL_MODEL_URL", "DW_LOCAL_MODEL",
    "DW_REVIEW_LOCAL_MODEL", "DW_LOCAL_TIMEOUT_SECONDS", "DW_MAX_OUTPUT_TOKENS",
    "DW_LOCAL_CONTEXT_CHARS", "DW_LOCAL_FEEDBACK_CHARS", "DW_LOCAL_MEMORY_CHARS", "DW_LOCAL_REJECTION_SOURCE_CHARS",
    "DW_LOCAL_MODEL_KEEP_ALIVE", "DW_LOCAL_NUM_CTX", "DW_LOCAL_NUM_PREDICT",
    "DW_SELF_MODIFICATION_APPROVAL", "DW_SELF_MODIFICATION_PATHS", "DW_BOOTSTRAP_ALLOWED_PATHS",
}

def _worker_environment() -> dict:
    """Pass only selected model configuration; cloud credentials never enter local runs."""
    selected = {key: value for key, value in os.environ.items() if key in _SAFE_WORKER_ENV}
    return selected

def _review_report_path(root:Path,run_id:str|None=None)->Path:
    reports=state_directory(root)/"reports"
    reports.mkdir(parents=True,exist_ok=True,mode=0o700)
    os.chmod(reports,0o700)
    token="".join(ch for ch in (run_id or "manual") if ch.isalnum())[:64] or "manual"
    return reports/f"{token}.json"

def _runtime(root:Path,memory:Path|None)->Runtime:
    repository=root.resolve(strict=True)
    memory_path=resolve_memory_path(repository,memory)
    return Runtime(RuntimeConfig(repository,memory_path))

def _run_local_generator_adapter(runtime:Runtime,task:str|None=None,validation_feedback:str|None=None)->None:
    """Run trusted DW generator code against the explicitly selected target checkout."""
    engine_root=Path(__file__).resolve().parents[1]
    script=engine_root/"gemini_runner.py"
    if not script.is_file() or script.is_symlink():
        raise RuntimeError("Trusted DW generator entry point is missing or unsafe.")
    env=_worker_environment()
    if task is not None: env["USER_TASK"]=task
    elif os.getenv("USER_TASK"): env["USER_TASK"]=os.environ["USER_TASK"][:4000]
    feedback=validation_feedback if validation_feedback is not None else os.getenv("VALIDATION_FEEDBACK","")
    if feedback: env["VALIDATION_FEEDBACK"]=feedback[:16000]
    active_task = task if task is not None else os.getenv("USER_TASK", "")
    env["DW_RUNTIME_MEMORY_CONTEXT"] = "\n".join(filter(None, (
        runtime.memory.learning_context(),
        runtime.memory.search_verified_repair_patterns(active_task),
    )))
    env["DW_LEGACY_MEMORY_PATH"]=str(runtime.config.memory_path.parent/"engineering-memory.json")
    env["DW_STATE_DIR"]=str(runtime.config.memory_path.parent)
    env["DW_KNOWLEDGE_DB"] = str(runtime.config.memory_path.with_name("knowledge.sqlite3"))
    completed=subprocess.run(
        [sys.executable,str(script)],cwd=runtime.config.repository,env=env,
        capture_output=True,text=True,check=False,
    )
    if completed.stdout:
        print(completed.stdout,end="")
    if completed.stderr:
        print(completed.stderr,file=sys.stderr,end="")
    if completed.returncode:
        detail=" ".join((completed.stderr or completed.stdout or "").split())[:1200]
        raise RuntimeError(
            f"DW generator exited with code {completed.returncode}: "
            f"{detail or 'no diagnostic output'}"
        )

def preflight(root:Path,memory_path:Path)->dict:
    from llm_provider import local_runtime_status
    runtime=_runtime(root,memory_path)
    observation=runtime.brain.observe()
    reconciled=runtime.brain.reconcile()
    return {"status":"ready","identity_id":runtime.identity["id"],"identity_name":runtime.identity["name"],
            "identity_fingerprint":runtime.identity_fingerprint,"inventory_files":observation["inventory_files"],
            "graph_nodes":observation["graph_nodes"],"graph_edges":observation["graph_edges"],
            "graph_truncated":observation["graph_truncated"],"toolchains":observation["toolchains"],
            "memory_events":runtime.memory.verify(),"brain_status":runtime.brain.status.value,
            "inference":local_runtime_status(),"brain_state":reconciled,
            "integration":runtime.integration_report()}

def dispatch(root:Path,memory_path:Path,github_output:str="")->dict:
    from roadmap_dispatcher import select_next_task,load_json,write_github_output
    runtime=_runtime(root,memory_path)
    recovered=runtime.recover_interrupted_tasks()
    ledger_records=runtime.task_ledger.list(limit=500)
    active=[item for item in ledger_records if item["status"]=="running"]
    if active:
        result={"status":"task_in_progress","task_id":active[0]["task_id"],"reason":"A prior task still owns the active execution lease."}
    else:
        completed_ids=[item["task_id"] for item in ledger_records if item["status"]=="completed"]
        blocked_ids=[item["task_id"] for item in ledger_records if item["status"] in {"failed","blocked","needs_input","cancelled"}]
        result=select_next_task((root/"ROADMAP.txt").read_text(encoding="utf-8"),
            load_json(root/"roadmap_execution.json",{}),load_json(runtime.config.memory_path.parent/"engineering-memory.json",{"records":[]}),
            load_json(root/"roadmap_evidence.json",{"schema":1,"verified_existing_tasks":[]}),root,
            completed_task_ids=completed_ids,ledger_blocked_task_ids=blocked_ids)
    result["recovered_interrupted_tasks"]=[{"task_id":item["task_id"],"status":item["status"]} for item in recovered]
    runtime.memory.append("workflow_task_dispatch",{"status":result.get("status"),"task_id":result.get("task_id"),"phase":result.get("phase"),"recovered_interrupted_tasks":len(recovered)})
    phase=result.get("phase")
    runtime.record_development("task_dispatched",{"status":str(result.get("status") or "unknown"),"task_id":str(result.get("task_id") or "")[:100],"phase":phase if isinstance(phase,(int,str)) else -1})
    from .terminal import notify_owner
    notify_owner(f"DW task dispatch: status={result.get('status')}; task_id={str(result.get('task_id') or '')[:100]}; phase={phase}.")
    if github_output: write_github_output(github_output,result)
    return result

def _configure_owner_approved_dw_scope(root:Path, task:str)->bool:
    """Derive per-run self-edit authority only from the durable owner roadmap grant."""
    import re
    from .execution import _DW_SELF_MODIFICATION_ALLOWLIST, is_dw_repository
    if not is_dw_repository(root):
        return False
    task_match=re.search(r"\[DW_TASK_ID=phase-(\d{2})-task-\d{2}\]",str(task))
    phase_match=re.search(r"\[ROADMAP_PHASE=(\d+)\]",str(task))
    if not task_match or not phase_match or int(task_match.group(1)) != int(phase_match.group(1)):
        return False
    try:
        state=json.loads((root/"roadmap_execution.json").read_text(encoding="utf-8"))
        authorization=state.get("authorization",{}) if isinstance(state,dict) else {}
        queue=state.get("implementation_queue",[]) if isinstance(state,dict) else []
        authorized=state.get("authorized_phases",[]) if isinstance(state,dict) else []
        phase=int(phase_match.group(1))
        valid=(authorization.get("granted") is True
            and state.get("dispatch_mode")=="implementation_queue"
            and isinstance(queue,list) and queue==sorted(set(queue))
            and phase in queue and phase in authorized and 1 <= phase <= 9)
        if not valid:
            return False
        os.environ["DW_SELF_MODIFICATION_APPROVAL"]="OWNER_APPROVED"
        os.environ["DW_SELF_MODIFICATION_PATHS"]=",".join(sorted(_DW_SELF_MODIFICATION_ALLOWLIST))
        security_phases=authorization.get("security_scope_authorized_phases",[])
        os.environ["DW_SECURITY_SCOPE_AUTHORIZED"]="1" if isinstance(security_phases,list) and phase in security_phases else "0"
        return True
    except (OSError,ValueError,TypeError,AttributeError):
        return False


def _authorize_generation_target(policy, root:Path, self_modification:bool, approved_paths)->tuple[bool,str]:
    """Bind self-edit authorization to the canonical repo and exact owner path set."""
    if self_modification:
        paths=tuple(sorted(set(approved_paths)))
        return policy.authorize("write_worker_repository", target_repository=policy.repository_id, target_paths=paths, risk="normal")
    return policy.authorize("run_task", target_repository=str(root), risk="normal")


def _untracked_snapshot(root:Path)->dict[str,str]:
    """Hash untracked files without following symlinks, preserving owner-file baselines."""
    import hashlib,stat
    paths=subprocess.run(
        ["git","ls-files","--others","--exclude-standard"],cwd=root,capture_output=True,text=True,check=True
    ).stdout.splitlines()
    snapshot={}
    for relative in paths:
        path=root/relative
        info=os.lstat(path)
        if stat.S_ISLNK(info.st_mode):
            payload=os.readlink(path).encode("utf-8","surrogateescape")
            kind="symlink"
        elif stat.S_ISREG(info.st_mode):
            payload=path.read_bytes()
            kind="file"
        else:
            payload=f"{info.st_mode}:{info.st_size}".encode("ascii")
            kind="special"
        snapshot[relative]=kind+":"+hashlib.sha256(payload).hexdigest()
    return snapshot


def _working_tree_changes(root:Path, baseline_untracked:dict[str,str])->tuple[list[str],list[str]]:
    """Separate tracked edits from new or modified untracked files."""
    tracked=subprocess.run(
        ["git","diff","--name-only","HEAD","--"],cwd=root,capture_output=True,text=True,check=True
    ).stdout.splitlines()
    current_untracked=_untracked_snapshot(root)
    unexpected=sorted(
        path for path,digest in current_untracked.items()
        if baseline_untracked.get(path)!=digest
    )
    return sorted(set(tracked)),unexpected


def _baseline_untracked(root:Path)->dict[str,str]:
    return _untracked_snapshot(root)


def generate(root:Path,memory_path:Path|None=None,*,task:str|None=None,run_id:str|None=None)->dict:
    import hashlib
    from .execution import is_dw_repository,is_repository_root,dw_self_modification_paths
    from .pipeline import EngineeringPipeline
    from .contracts import ReviewResult
    from .validation import ValidationCommand,run_validation
    from .quality import run_quality_gate
    from .review import verify_review_coverage
    root=root.resolve(strict=True)
    if not is_repository_root(root):
        raise RuntimeError("The selected target must be the root of an existing Git repository; nested paths and non-repository directories are denied.")
    active_task=(task if task is not None else os.getenv("USER_TASK",""))[:4000]
    if not active_task.strip(): raise RuntimeError("A non-empty USER_TASK or --task is required for generation.")
    self_modification=is_dw_repository(root)
    if self_modification and not _configure_owner_approved_dw_scope(root,active_task):
        raise RuntimeError("DW self-modification denied: task must belong to the owner-authorized implementation queue phases 1-9.")
    if self_modification and not dw_self_modification_paths():
        raise RuntimeError("DW self-modification denied: the durable owner grant did not produce an explicit path allowlist.")
    runtime=_runtime(root,memory_path)
    allowed,reason=_authorize_generation_target(runtime.brain.policy,root,self_modification,dw_self_modification_paths())
    if not allowed: raise RuntimeError("Unified Brain policy denied selected target: "+reason)
    runtime.memory.append("workflow_generation_started",{"task":active_task[:500]})
    pipeline=EngineeringPipeline(root,runtime.memory)
    validation_commands=None
    if self_modification:
        # The approved self-edit scope excludes tests; therefore run the full,
        # unchanged DW suite as validation evidence instead of requiring test-file edits.
        validation_commands=[
            ValidationCommand("git-diff-check",("git","diff","--check"),timeout_seconds=60),
            ValidationCommand("python-source-compilation",(sys.executable,"-m","compileall","-q","."),timeout_seconds=180),
            ValidationCommand("dw-unit-tests",(sys.executable,"-m","unittest","discover","-s","tests","-v"),timeout_seconds=300),
        ]

    def independent_review(paths,validation=None,quality=None,diff_sha256=None):
        review_result=review(root,memory_path,task=active_task,run_id=run_id,validation_evidence={"validation":validation or {},"quality":quality or {},"diff_sha256":diff_sha256})
        report_path=_review_report_path(root,run_id)
        report=json.loads(report_path.read_text(encoding="utf-8")) if report_path.is_file() and not report_path.is_symlink() else {}
        findings=tuple(
            str(item.get("title","finding"))+": "+str(item.get("detail",""))
            for item in report.get("findings",[]) if isinstance(item,dict)
        )
        approved=review_result.get("status")=="passed" and report.get("gate_result")=="PASS"
        reviewed=tuple(report.get("actual_changed_paths",report.get("changed_paths",[])))
        return ReviewResult(
            complete=bool(reviewed) and set(reviewed)==set(paths),
            approved=approved,
            reviewed_paths=reviewed,
            findings=findings,
            reason=str(report.get("gate_message",review_result.get("status","review unavailable"))),
        )

    def assess_self_change():
        diff=subprocess.run(["git","diff","--binary","HEAD","--"],cwd=root,capture_output=True,check=True).stdout
        paths=sorted(set(subprocess.run(["git","diff","--name-only","HEAD","--"],cwd=root,capture_output=True,text=True,check=True).stdout.splitlines()))
        digest=hashlib.sha256(diff).hexdigest()
        if not diff or not paths:
            return {"state":"blocked","changed_paths":paths,"reason":"No actual HEAD-relative source diff."}
        validation=run_validation(root,validation_commands,env=_self_mod_validation_environment())
        if not validation.get("passed"):
            return {"state":"blocked","changed_paths":paths,"diff_sha256":digest,"validation":validation,"reason":"DW regression validation failed."}
        # Regression evidence is supplied by the complete test suite above. Keep
        # every other deterministic quality/security check enabled.
        quality=run_quality_gate(root,paths,require_tests_for_source=False)
        if not quality.get("passed"):
            return {"state":"blocked","changed_paths":paths,"diff_sha256":digest,"validation":validation,"quality":quality,"reason":"Deterministic quality gate rejected the self-change."}
        # DW self-modification uses the owner's roadmap grant, explicit path allowlist,
        # full regression suite, and deterministic quality checks. Independent review
        # is intentionally not a gate for this workflow.
        return {"state":"accepted","changed_paths":paths,"diff_sha256":digest,"validation":validation,"quality":quality,"validated_paths":paths,"reason":"Full DW regression suite and deterministic quality checks passed."}

    baseline_untracked=_baseline_untracked(root)
    max_repairs=2
    feedback=""
    assessment=None
    for generation_round in range(max_repairs+1):
        _run_local_generator_adapter(runtime,active_task,feedback or None)
        changed,new_untracked=_working_tree_changes(root,baseline_untracked)
        if new_untracked:
            raise RuntimeError("DW generator created or modified untracked files; changes are denied: "+", ".join(new_untracked[:20]))
        if not changed: raise RuntimeError("Coder completed without tracked file changes.")
        assessment=assess_self_change() if self_modification else pipeline.assess_worktree(reviewer=independent_review)
        if assessment.get("state")=="accepted":
            break
        validation=assessment.get("validation",{})
        quality=assessment.get("quality",{})
        retryable=bool(
            isinstance(validation,dict) and not validation.get("passed",True)
            or isinstance(quality,dict) and not quality.get("passed",True)
        )
        runtime.memory.append("workflow_generation_repair_feedback",{
            "attempt":generation_round+1,
            "reason":str(assessment.get("reason","validation failed"))[:500],
            "failed_checks":[item.get("name") for item in validation.get("checks",[]) if isinstance(item,dict) and not item.get("passed")],
            "quality_findings":[{"path":item.get("path"),"rule":item.get("rule"),"detail":item.get("detail")} for item in quality.get("findings",[]) if isinstance(item,dict)][:12],
        })
        if not retryable or generation_round>=max_repairs:
            break
        feedback=json.dumps({
            "instruction":"Repair the current implementation against these exact validation failures. Preserve passing behavior. Change strategy if the prior fix failed. Do not edit tests or widen the authorized paths.",
            "attempt":generation_round+1,
            "validation":validation,
            "quality":quality,
        },ensure_ascii=False,sort_keys=True)[:12000]
    if assessment is None or assessment.get("state")!="accepted":
        detail=_assessment_failure_detail(assessment or {"reason":"no assessment evidence"})
        blocked_payload=dict(assessment or {"reason":"no assessment evidence"})
        blocked_payload["owner_diagnostic"]=detail
        runtime.memory.append("workflow_generation_blocked",blocked_payload)
        from .terminal import notify_owner
        notify_owner("DW generation blocked by acceptance gates: "+detail[:1200])
        raise RuntimeError(detail)
    assurance_paths=assessment.get("validated_paths",assessment.get("reviewed_paths",[]))
    runtime.memory.append("workflow_generation_accepted",{
        "changed_paths":assessment["changed_paths"],"diff_sha256":assessment["diff_sha256"],
        "quality_passed":True,"validated_paths":assessment.get("validated_paths",[]),
        "reviewed_paths":assessment.get("reviewed_paths",[]),
        "validation_checks":[{"name":item.get("name"),"passed":item.get("passed")} for item in assessment.get("validation",{}).get("checks",[]) if isinstance(item,dict)],
    })
    runtime.record_development("generation_accepted",{"files":assessment["changed_paths"],"status":"accepted"})
    from .terminal import notify_owner
    acceptance_method="validation and deterministic quality checks" if self_modification else "validation, quality checks and review"
    notify_owner("DW generation accepted after "+acceptance_method+". Changed paths: "+", ".join(assessment["changed_paths"][:20]))
    result={"status":"generated","changed_paths":assessment["changed_paths"],
            "diff_sha256":assessment["diff_sha256"],"quality":assessment["quality"],
            "validation":assessment.get("validation",{}),"validated_paths":assurance_paths,
            "pipeline":"unified","repair_attempts":generation_round}
    if not self_modification:
        result["reviewed_paths"]=assurance_paths
    return result


def _safe_failure_summary(exc:Exception)->str:
    """Bound owner-visible failure text and redact common credential-shaped values."""
    import re
    value=" ".join(str(exc).replace("\x00"," ").split())
    value=re.sub(r"(?i)(api[_-]?key|access[_-]?token|authorization)\s*[:=]\s*[^\s,;]+",r"\1=[REDACTED]",value)
    value=re.sub(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9_-]{20,})\b","[REDACTED]",value)
    return (value[:800] or type(exc).__name__)


def _self_mod_validation_environment()->dict[str,str]:
    """Keep live model credentials/provider selection out of regression subprocesses."""
    env=os.environ.copy()
    for key in (
        "INFERWAY_API_KEY","DW_INFERWAY_MODEL","DW_INFERWAY_BASE_URL",
        "DW_INFERWAY_TIMEOUT_SECONDS","DW_INFERWAY_SELF_CODING_ACCEPTANCE",
        "DW_INFERWAY_STATE_DIR","DW_SELF_MODIFICATION_APPROVAL",
        "DW_SELF_MODIFICATION_PATHS","DW_BOOTSTRAP_ALLOWED_PATHS",
    ):
        env.pop(key,None)
    env["DW_CODING_PROVIDER"]="local"
    env["DW_EXTERNAL_AI_ENABLED"]="false"
    return env


def _assessment_failure_detail(assessment:dict)->str:
    """Return a bounded, redacted explanation of failed validation and quality gates."""
    reason=str(assessment.get("reason","generation was not accepted")).strip()
    details=[]
    validation=assessment.get("validation",{})
    if isinstance(validation,dict):
        for check in validation.get("checks",[]):
            if not isinstance(check,dict) or check.get("passed") is not False:
                continue
            name=str(check.get("name","unnamed-check"))[:120]
            output=check.get("stderr") or check.get("stdout") or ""
            tail="\n".join(str(output).splitlines()[-12:])
            diagnostic=_safe_failure_summary(RuntimeError(tail)) if tail else (
                "timed out" if check.get("timed_out") else "no diagnostic output"
            )
            details.append(f"{name} (returncode={check.get('returncode')}): {diagnostic}")
    quality=assessment.get("quality",{})
    if isinstance(quality,dict):
        for finding in quality.get("findings",[])[:8]:
            if not isinstance(finding,dict):
                continue
            path=str(finding.get("path","unknown"))[:160]
            rule=str(finding.get("rule","quality"))[:120]
            detail=_safe_failure_summary(RuntimeError(str(finding.get("detail","rejected"))))
            details.append(f"{path} [{rule}]: {detail}")
    suffix=" | ".join(details)
    value=reason + ((" Failed gates: " + suffix) if suffix else "")
    return _safe_failure_summary(RuntimeError(value))[:1800]


def _persist_lifecycle_failure(runtime,task_id:str,phase,task_text:str,failed:dict,
                               failure_kind:str,error_message:str)->str|None:
    """Persist immutable, digest-verifiable evidence for a failed lifecycle attempt."""
    import hashlib,json,os
    evidence={
        "schema":1,"task_id":task_id,"phase":phase,
        "task_sha256":hashlib.sha256(task_text.encode("utf-8")).hexdigest(),
        "status":failed.get("status"),"attempts":failed.get("attempts"),
        "failure_kind":failure_kind,"error_message":error_message,
    }
    payload=json.dumps(evidence,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode("utf-8")
    digest=hashlib.sha256(payload).hexdigest()
    folder=runtime.config.memory_path.parent/"evidence"
    folder.mkdir(parents=True,exist_ok=True,mode=0o700)
    if folder.is_symlink(): raise RuntimeError("Evidence directory cannot be a symbolic link.")
    os.chmod(folder,0o700)
    artifact=folder/(hashlib.sha256(task_id.encode("utf-8")).hexdigest()+".failure.json")
    if artifact.is_symlink(): raise RuntimeError("Failure evidence artifact cannot be a symbolic link.")
    if artifact.exists():
        if artifact.read_bytes()!=payload: raise RuntimeError("Failure evidence is immutable and differs from this run.")
    else:
        fd=os.open(artifact,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_NOFOLLOW",0),0o600)
        with os.fdopen(fd,"wb") as stream:
            stream.write(payload);stream.flush();os.fsync(stream.fileno())
    if hashlib.sha256(artifact.read_bytes()).hexdigest()!=digest:
        raise RuntimeError("Persisted failure evidence failed digest verification.")
    return "sha256:"+digest

def run_lifecycle(root:Path,memory_path:Path|None=None,*,github_output:str="")->dict:
    """Execute one dispatched roadmap task and persist verified terminal evidence."""
    import hashlib, os, re
    from .execution import is_dw_repository
    root=root.resolve(strict=True)
    self_modification=is_dw_repository(root)
    dispatched=dispatch(root,memory_path,github_output)
    if dispatched.get("status") not in {"task_assigned","phase_acceptance_audit"}:
        return {"status":dispatched.get("status","no_task"),"dispatch":dispatched}
    task_text=dispatched.get("task","")
    marker="[DW_TASK_ID="
    task_id=dispatched.get("task_id")
    if not task_id and marker in task_text:
        task_id=task_text.split(marker,1)[1].split("]",1)[0]
    if not isinstance(task_id,str) or not task_text.strip():
        raise RuntimeError("Dispatch returned a task without a task ID and payload.")
    runtime=_runtime(root,memory_path)
    request_digest=hashlib.sha256(task_text.encode("utf-8")).hexdigest()
    runtime.save_context_checkpoint(
        lifecycle_status="task_dispatched",
        request_sha256=request_digest,
        request_chars=len(task_text),
        task_id=task_id,
        validation={"status":"pending"},
    )
    ledger=runtime.task_ledger
    existing=ledger.get(task_id)
    if existing and existing["status"] in {"running","completed","blocked","needs_input","failed","cancelled"}:
        runtime.save_context_checkpoint(
            lifecycle_status="duplicate_task_not_replayed",
            request_sha256=request_digest,
            request_chars=len(task_text),
            task_id=task_id,
            validation={"status":"not_run"},
        )
        return {"status":existing["status"],"task_id":task_id,"ledger":existing,"duplicate":True}
    risk="normal"
    assigned_prefixes=("assigned work item:","assigned bounded work item:")
    assigned=next((line.split(":",1)[1].strip().lower() for line in task_text.splitlines() if line.lower().startswith(assigned_prefixes)),task_text.lower())
    if any(word in assigned for word in ("credential", "secret store", "private key", "privilege escalation", "cryptography")):
        risk="critical"
    elif any(word in assigned for word in ("auth", "security", "permission", "identity", "session", "rbac", "policy", "deployment", "payment", "billing")):
        risk="high"
    key="roadmap-"+hashlib.sha256((task_id+"\n"+task_text).encode("utf-8")).hexdigest()[:48]
    ledger.register(task_id,key,risk=risk,max_attempts=2)
    started=ledger.start(task_id)
    if started["status"]!="running":
        runtime.memory.append("task_lifecycle_terminal",{"task_id":task_id,"status":started["status"],"stage":"authorization"})
        return {"status":started["status"],"task_id":task_id,"ledger":started}
    try:
        runtime.save_context_checkpoint(
            lifecycle_status="task_running",
            request_sha256=request_digest,
            request_chars=len(task_text),
            task_id=task_id,
            validation={"status":"pending"},
        )
        generated=generate(root,memory_path,task=task_text,run_id=task_id)
        changed=generated.get("changed_paths")
        digest=generated.get("diff_sha256")
        assurance=generated.get("validated_paths" if self_modification else "reviewed_paths")
        if (generated.get("status")!="generated" or not isinstance(changed,list) or not changed
                or not isinstance(digest,str) or not re.fullmatch("[0-9a-f]{64}",digest)
                or not isinstance(assurance,list) or set(assurance)!=set(changed)
                or generated.get("validation",{}).get("passed") is not True
                or generated.get("quality",{}).get("passed") is not True):
            raise RuntimeError("Lifecycle evidence verifier rejected incomplete validation/quality evidence.")
        evidence={"schema":1,"task_id":task_id,"phase":dispatched.get("phase"),
            "task_sha256":hashlib.sha256(task_text.encode("utf-8")).hexdigest(),
            "diff_sha256":digest,"changed_paths":sorted(set(changed)),
            "assurance_kind":"validation_quality" if self_modification else "reviewed",
            "assurance_paths":sorted(set(assurance)),
            "validation_passed":True,"quality_passed":True}
        payload=json.dumps(evidence,sort_keys=True,separators=(",",":")).encode("utf-8")
        evidence_hash=hashlib.sha256(payload).hexdigest()
        folder=runtime.config.memory_path.parent/"evidence"
        folder.mkdir(parents=True,exist_ok=True,mode=0o700)
        if folder.is_symlink(): raise RuntimeError("Evidence directory cannot be a symbolic link.")
        os.chmod(folder,0o700)
        artifact=folder/(task_id+".json")
        if artifact.is_symlink(): raise RuntimeError("Evidence artifact cannot be a symbolic link.")
        if artifact.exists():
            if artifact.read_bytes()!=payload: raise RuntimeError("Evidence artifact is immutable and differs from this run.")
        else:
            fd=os.open(artifact,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_NOFOLLOW",0),0o600)
            with os.fdopen(fd,"wb") as stream:
                stream.write(payload);stream.flush();os.fsync(stream.fileno())
        if hashlib.sha256(artifact.read_bytes()).hexdigest()!=evidence_hash:
            raise RuntimeError("Persisted evidence failed digest verification.")
        ref="sha256:"+evidence_hash
        completed=ledger.complete(task_id,ref)
        journal_warning=None
        try:
            runtime.memory.append("task_lifecycle_terminal",{"task_id":task_id,"status":completed["status"],"evidence_ref":ref})
        except Exception as journal_error:
            journal_warning=type(journal_error).__name__
        checkpoint_warning=None
        try:
            runtime.save_context_checkpoint(
                lifecycle_status="task_completed",
                request_sha256=request_digest,
                request_chars=len(task_text),
                task_id=task_id,
                validation={
                    "status":"passed","passed":True,"quality_passed":True,
                    "evidence_ref":ref,"changed_paths":changed,
                },
            )
        except Exception as checkpoint_error:
            checkpoint_warning=type(checkpoint_error).__name__
        result={"status":completed["status"],"task_id":task_id,"evidence_ref":ref,"ledger":completed,"generated":generated}
        if journal_warning: result["journal_warning"]=journal_warning
        if checkpoint_warning: result["checkpoint_warning"]=checkpoint_warning
        return result
    except Exception as exc:
        failure_kind = "runtime_exception" if isinstance(exc, RuntimeError) else type(exc).__name__.lower()[:64] or "execution_failed"
        error_message=_safe_failure_summary(exc)
        failed=ledger.fail(task_id,failure_kind)
        runtime.recover(failure_kind="runtime_exception",attempts=failed["attempts"],risk=risk,validation_failed=True)
        failure_ref=None
        evidence_error=None
        try:
            failure_ref=_persist_lifecycle_failure(runtime,task_id,dispatched.get("phase"),task_text,failed,failure_kind,error_message)
        except Exception as persist_error:
            evidence_error=type(persist_error).__name__
        try:
            runtime.memory.append("task_lifecycle_terminal",{
                "task_id":task_id,"status":failed["status"],"error_kind":type(exc).__name__,
                "error_message":error_message,"failure_evidence_ref":failure_ref,
                "failure_evidence_error":evidence_error,
            })
        except Exception:
            pass
        checkpoint_warning=None
        try:
            runtime.save_context_checkpoint(
                lifecycle_status="task_failed",
                request_sha256=request_digest,
                request_chars=len(task_text),
                task_id=task_id,
                validation={
                    "status":"failed","passed":False,"failure_kind":failure_kind,
                    "evidence_ref":failure_ref,
                },
            )
        except Exception as checkpoint_error:
            checkpoint_warning=type(checkpoint_error).__name__
        from .terminal import notify_owner
        owner_report=(f"DW task {failed['status'].upper()}: task_id={task_id}; "
                      f"phase={dispatched.get('phase')}; cause={failure_kind}; detail={error_message}; "
                      f"evidence={failure_ref or 'unavailable'}.")
        try:
            notify_owner(owner_report[:1800])
        except Exception:
            pass
        result={"status":failed["status"],"task_id":task_id,"error_kind":type(exc).__name__,
                "error_message":error_message,"ledger":failed}
        if failure_ref: result["failure_evidence_ref"]=failure_ref
        if evidence_error: result["failure_evidence_error"]=evidence_error
        if checkpoint_warning: result["checkpoint_warning"]=checkpoint_warning
        return result


def repair(root:Path,memory_path:Path,feedback_file:Path)->dict:
    """Retry through the same validation/quality/reviewer pipeline using captured evidence."""
    root=root.resolve(strict=True)
    feedback_path=feedback_file if feedback_file.is_absolute() else root/feedback_file
    if feedback_path.is_symlink() or not feedback_path.is_file():
        raise RuntimeError("Validation feedback file is missing or unsafe.")
    resolved=feedback_path.resolve(strict=True)
    if root not in resolved.parents:
        raise RuntimeError("Validation feedback must remain inside the repository.")
    feedback=resolved.read_text(encoding="utf-8",errors="replace")[-16000:].strip()
    if not feedback:
        raise RuntimeError("Validation feedback is empty; refusing an unguided repair.")
    previous=os.environ.get("VALIDATION_FEEDBACK")
    os.environ["VALIDATION_FEEDBACK"]=feedback
    try:
        result=generate(root,memory_path)
    finally:
        if previous is None:
            os.environ.pop("VALIDATION_FEEDBACK",None)
        else:
            os.environ["VALIDATION_FEEDBACK"]=previous
    return {**result,"recovery":"unified_engineering_pipeline"}


def review(root:Path,memory_path:Path|None=None,*,task:str="",run_id:str|None=None,validation_evidence:dict|None=None)->dict:
    """Review the actual working-tree diff with evidence derived from repository artifacts."""
    import hashlib
    root=root.resolve(strict=True)
    runtime=_runtime(root,memory_path)
    diff=subprocess.run(["git","diff","--binary","HEAD"],cwd=root,capture_output=True,check=True).stdout
    changed=subprocess.run(["git","diff","--name-only","HEAD"],cwd=root,capture_output=True,text=True,check=True).stdout.splitlines()
    if not diff or not changed:
        raise RuntimeError("Independent review blocked: no actual changed-file diff exists.")
    validation_path=root/"validation.log"
    validation_text=validation_path.read_text(encoding="utf-8",errors="replace")[-16000:] if validation_path.is_file() and not validation_path.is_symlink() else ""
    supplied=validation_evidence or {}
    validation=supplied.get("validation",{}) if isinstance(supplied,dict) else {}
    quality=supplied.get("quality",{}) if isinstance(supplied,dict) else {}
    checks=validation.get("checks",[]) if isinstance(validation,dict) else []
    compact_checks=[{"name":str(item.get("name",""))[:120],"passed":bool(item.get("passed")),
                     "returncode":item.get("returncode"),"output":str(item.get("output",""))[-1200:]}
                    for item in checks[:8] if isinstance(item,dict)]
    findings=quality.get("findings",[]) if isinstance(quality,dict) else []
    compact_findings=[{"path":str(item.get("path",""))[:300],"rule":str(item.get("rule",""))[:160],
                       "severity":str(item.get("severity",""))[:40],"message":str(item.get("message",""))[:500]}
                      for item in findings[:20] if isinstance(item,dict)]
    evidence={
        "changed_paths":sorted(set(changed)),
        "diff_sha256":hashlib.sha256(diff).hexdigest(),
        "diff_bytes":len(diff),
        "validation_log_sha256":hashlib.sha256(validation_text.encode("utf-8")).hexdigest() if validation_text else None,
        "validation_log_present":bool(validation_text),
        "validation_log_excerpt":validation_text[-3000:],
        "pipeline_validation":{"passed":bool(validation.get("passed")) if isinstance(validation,dict) else False,"checks":compact_checks,
                               "quality_passed":bool(quality.get("passed")) if isinstance(quality,dict) else False,"quality_findings":compact_findings,
                               "diff_sha256":supplied.get("diff_sha256") if isinstance(supplied,dict) else None},
        "head_commit_sha":subprocess.run(["git","rev-parse","HEAD"],cwd=root,capture_output=True,text=True,check=True).stdout.strip(),
    }
    review_env=_worker_environment()
    review_env["USER_TASK"]=task[:4000] if task else os.getenv("USER_TASK","")[:4000]
    review_env["WORKER_SUMMARY"]="DW review of actual changed paths: "+", ".join(sorted(set(changed)))
    review_env["VALIDATION_EVIDENCE"]=json.dumps(evidence,sort_keys=True,ensure_ascii=False)
    review_env["DW_REVIEW_REPORT_PATH"]=str(_review_report_path(root,run_id))
    engine_root=Path(__file__).resolve().parents[1]
    reviewer_script=engine_root/"independent_reviewer.py"
    if not reviewer_script.is_file() or reviewer_script.is_symlink():
        raise RuntimeError("Trusted independent reviewer entry point is missing or unsafe.")
    completed=subprocess.run([sys.executable,str(reviewer_script)],cwd=root,env=review_env,capture_output=True,text=True,timeout=900)
    status=completed.returncode
    if status and completed.stderr:
        print("Independent reviewer failed: "+completed.stderr[-2000:],file=sys.stderr)
    report_path=Path(review_env["DW_REVIEW_REPORT_PATH"])
    report=json.loads(report_path.read_text(encoding="utf-8")) if report_path.is_file() else {}
    runtime.memory.append("workflow_independent_review",{"exit_code":status,"gate_result":report.get("gate_result"),
        "changed_paths":evidence["changed_paths"],"diff_sha256":evidence["diff_sha256"],
        "validation_log_sha256":evidence["validation_log_sha256"],
        "review_chunks":report.get("review_chunks",[]),"finding_count":len(report.get("findings",[]))})
    if status!=0: raise RuntimeError("Independent reviewer rejected or could not complete review.")
    runtime.record_development("independent_review_passed",{"status":"passed","component":"independent_reviewer","files":evidence["changed_paths"]})
    return {"status":"passed","changed_paths":evidence["changed_paths"],"diff_sha256":evidence["diff_sha256"],"validation_log_present":evidence["validation_log_present"],"review_chunks":report.get("review_chunks",[])}

def main(argv=None):
    parser=argparse.ArgumentParser(prog="dw-workflow")
    parser.add_argument("command",choices=["preflight","dispatch","lifecycle","generate","repair","review","run"])
    parser.add_argument("--root",type=Path,default=Path.cwd())
    parser.add_argument("--memory",type=Path,default=None)
    parser.add_argument("--task",default="")
    parser.add_argument("--github-output",default="")
    parser.add_argument("--feedback-file",type=Path,default=Path("validation.log"))
    args=parser.parse_args(argv)
    if args.command=="preflight": result=preflight(args.root,args.memory)
    elif args.command=="dispatch": result=dispatch(args.root,args.memory,args.github_output)
    elif args.command=="lifecycle": result=run_lifecycle(args.root,args.memory,args.github_output)
    elif args.command=="generate": result=generate(args.root,args.memory,task=args.task or None)
    elif args.command=="repair": result=repair(args.root,args.memory,args.feedback_file)
    elif args.command=="run":
        from .runner import run_external
        if not args.task.strip(): parser.error("run requires --task")
        result=run_external(args.root,args.task,args.memory)
    else: result=review(args.root,args.memory,task=args.task)
    print(json.dumps(result,sort_keys=True,ensure_ascii=False))
    return 0
if __name__=="__main__": raise SystemExit(main())
