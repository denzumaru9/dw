"""Runtime-backed workflow coordinator; legacy specialists remain narrow adapters."""
from __future__ import annotations
import argparse,json,subprocess,os,sys
from pathlib import Path
from .runtime import Runtime,RuntimeConfig
from .runner import resolve_memory_path,state_directory

_SAFE_WORKER_ENV = {
    "PATH", "HOME", "USERPROFILE", "SYSTEMROOT", "WINDIR", "TMP", "TEMP",
    "LANG", "LC_ALL", "PYTHONIOENCODING", "DW_LOCAL_MODEL_URL", "DW_LOCAL_MODEL",
    "DW_REVIEW_LOCAL_MODEL", "DW_LOCAL_TIMEOUT_SECONDS", "DW_MAX_OUTPUT_TOKENS",
    "DW_LOCAL_CONTEXT_CHARS", "DW_LOCAL_FEEDBACK_CHARS", "DW_LOCAL_MEMORY_CHARS", "DW_LOCAL_REJECTION_SOURCE_CHARS", "DW_CODING_PROVIDER",
    "DW_LOCAL_MODEL_KEEP_ALIVE", "DW_LOCAL_NUM_CTX", "DW_LOCAL_NUM_PREDICT",
    "DW_SELF_MODIFICATION_APPROVAL", "DW_SELF_MODIFICATION_PATHS",
}

def _worker_environment() -> dict:
    """Pass only runtime/model configuration; never inherit GitHub or cloud credentials."""
    return {key: value for key, value in os.environ.items() if key in _SAFE_WORKER_ENV}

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
    env["DW_RUNTIME_MEMORY_CONTEXT"]=runtime.memory.learning_context()
    env["DW_LEGACY_MEMORY_PATH"]=str(runtime.config.memory_path.parent/"engineering-memory.json")
    env["DW_STATE_DIR"]=str(runtime.config.memory_path.parent)
    subprocess.run([sys.executable,str(script)],cwd=runtime.config.repository,env=env,check=True)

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
            "inference":local_runtime_status(),"brain_state":reconciled}

def dispatch(root:Path,memory_path:Path,github_output:str="")->dict:
    from roadmap_dispatcher import select_next_task,load_json,write_github_output
    runtime=_runtime(root,memory_path)
    result=select_next_task((root/"ROADMAP.txt").read_text(encoding="utf-8"),
        load_json(root/"roadmap_execution.json",{}),load_json(runtime.config.memory_path.parent/"engineering-memory.json",{"records":[]}),
        load_json(root/"roadmap_evidence.json",{"schema":1,"verified_existing_tasks":[]}),root)
    runtime.memory.append("workflow_task_dispatch",{"status":result.get("status"),"task_id":result.get("task_id"),"phase":result.get("phase")})
    phase=result.get("phase")
    runtime.record_development("task_dispatched",{"status":str(result.get("status") or "unknown"),"task_id":str(result.get("task_id") or "")[:100],"phase":phase if isinstance(phase,(int,str)) else -1})
    from .terminal import notify_owner
    notify_owner(f"DW task dispatch: status={result.get('status')}; task_id={str(result.get('task_id') or '')[:100]}; phase={phase}.")
    if github_output: write_github_output(github_output,result)
    return result

def _authorize_generation_target(policy, root:Path, self_modification:bool, approved_paths)->tuple[bool,str]:
    """Bind self-edit authorization to the canonical repo and exact owner path set."""
    if self_modification:
        paths=tuple(sorted(set(approved_paths)))
        return policy.authorize("write_worker_repository", target_repository=policy.repository_id, target_paths=paths, risk="normal")
    return policy.authorize("run_task", target_repository=str(root), risk="normal")


def _authorize_generation_target(policy, root:Path, self_modification:bool, approved_paths)->tuple[bool,str]:
    """Bind self-edit authorization to the canonical repo and exact owner path set."""
    if self_modification:
        paths=tuple(sorted(set(approved_paths)))
        return policy.authorize("write_worker_repository", target_repository=policy.repository_id, target_paths=paths, risk="normal")
    return policy.authorize("run_task", target_repository=str(root), risk="normal")


def _working_tree_changes(root:Path, baseline_untracked:set[str])->tuple[list[str],list[str]]:
    """Separate tracked edits from new files without touching pre-existing owner files."""
    tracked=subprocess.run(
        ["git","diff","--name-only","HEAD","--"],cwd=root,capture_output=True,text=True,check=True
    ).stdout.splitlines()
    current_untracked=set(subprocess.run(
        ["git","ls-files","--others","--exclude-standard"],cwd=root,capture_output=True,text=True,check=True
    ).stdout.splitlines())
    return sorted(set(tracked)), sorted(current_untracked-set(baseline_untracked))


def _baseline_untracked(root:Path)->set[str]:
    return set(subprocess.run(
        ["git","ls-files","--others","--exclude-standard"],cwd=root,capture_output=True,text=True,check=True
    ).stdout.splitlines())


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
    self_modification=is_dw_repository(root)
    if self_modification and not dw_self_modification_paths():
        raise RuntimeError("DW self-modification denied: set explicit owner approval and a comma-separated allowlist containing only approved DW engineering files.")
    runtime=_runtime(root,memory_path)
    allowed,reason=_authorize_generation_target(runtime.brain.policy,root,self_modification,dw_self_modification_paths())
    if not allowed: raise RuntimeError("Unified Brain policy denied selected target: "+reason)
    active_task=(task if task is not None else os.getenv("USER_TASK",""))[:4000]
    if not active_task.strip(): raise RuntimeError("A non-empty USER_TASK or --task is required for generation.")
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
        validation=run_validation(root,validation_commands)
        if not validation.get("passed"):
            return {"state":"blocked","changed_paths":paths,"diff_sha256":digest,"validation":validation,"reason":"DW regression validation failed."}
        # Regression evidence is supplied by the complete test suite above. Keep
        # every other deterministic quality/security check enabled.
        quality=run_quality_gate(root,paths,require_tests_for_source=False)
        if not quality.get("passed"):
            return {"state":"blocked","changed_paths":paths,"diff_sha256":digest,"validation":validation,"quality":quality,"reason":"Deterministic quality gate rejected the self-change."}
        result=independent_review(paths,validation,quality,digest)
        coverage=verify_review_coverage(paths,list(result.reviewed_paths),list(result.findings))
        if not result.complete or not result.approved or not coverage.complete or not coverage.approved:
            return {"state":"blocked","changed_paths":paths,"diff_sha256":digest,"validation":validation,"quality":quality,"reason":"Diff-bound independent review did not approve."}
        return {"state":"accepted","changed_paths":paths,"diff_sha256":digest,"validation":validation,"quality":quality,"reviewed_paths":list(result.reviewed_paths),"reason":"Full DW regression suite, deterministic quality checks and independent diff review passed."}

    baseline_untracked=_baseline_untracked(root)
    max_repairs=2
    feedback=""
    assessment=None
    for generation_round in range(max_repairs+1):
        _run_local_generator_adapter(runtime,active_task,feedback or None)
        changed,new_untracked=_working_tree_changes(root,baseline_untracked)
        if new_untracked:
            raise RuntimeError("DW generator created untracked files; additions are denied: "+", ".join(new_untracked[:20]))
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
        runtime.memory.append("workflow_generation_blocked",assessment or {"reason":"no assessment evidence"})
        from .terminal import notify_owner
        notify_owner("DW generation blocked by validation/review gates: "+str((assessment or {}).get("reason","unknown"))[:500])
        raise RuntimeError("Unified EngineeringPipeline blocked generated changes after bounded repair: "+str((assessment or {}).get("reason","unknown")))
    runtime.memory.append("workflow_generation_accepted",{
        "changed_paths":assessment["changed_paths"],"diff_sha256":assessment["diff_sha256"],
        "quality_passed":True,"reviewed_paths":assessment["reviewed_paths"],
        "validation_checks":[{"name":item.get("name"),"passed":item.get("passed")} for item in assessment.get("validation",{}).get("checks",[]) if isinstance(item,dict)],
    })
    runtime.record_development("generation_accepted",{"files":assessment["changed_paths"],"status":"accepted"})
    from .terminal import notify_owner
    notify_owner("DW generation accepted after validation and independent review. Changed paths: "+", ".join(assessment["changed_paths"][:20]))
    return {"status":"generated","changed_paths":assessment["changed_paths"],
            "diff_sha256":assessment["diff_sha256"],"quality":assessment["quality"],
            "validation":assessment.get("validation",{}),"reviewed_paths":assessment["reviewed_paths"],
            "pipeline":"unified","repair_attempts":generation_round}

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
    parser.add_argument("command",choices=["preflight","dispatch","generate","repair","review","run"])
    parser.add_argument("--root",type=Path,default=Path.cwd())
    parser.add_argument("--memory",type=Path,default=None)
    parser.add_argument("--task",default="")
    parser.add_argument("--github-output",default="")
    parser.add_argument("--feedback-file",type=Path,default=Path("validation.log"))
    args=parser.parse_args(argv)
    if args.command=="preflight": result=preflight(args.root,args.memory)
    elif args.command=="dispatch": result=dispatch(args.root,args.memory,args.github_output)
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
