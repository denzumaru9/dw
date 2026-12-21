"""Runtime-backed workflow coordinator; legacy specialists remain narrow adapters."""
from __future__ import annotations
import argparse,json,subprocess,os
from pathlib import Path
from .runtime import Runtime,RuntimeConfig

def _runtime(root:Path,memory:Path)->Runtime:
    return Runtime(RuntimeConfig(root.resolve(),memory))

def _run_local_generator_adapter(runtime:Runtime)->None:
    """Compatibility adapter for patch proposal; all acceptance is owned by EngineeringPipeline."""
    import gemini_runner
    names=("DW_RUNTIME_MEMORY_CONTEXT",)
    previous={name:os.environ.get(name) for name in names}
    os.environ["DW_RUNTIME_MEMORY_CONTEXT"]=runtime.memory.learning_context()
    try:
        gemini_runner.main()
    finally:
        for name,value in previous.items():
            if value is None: os.environ.pop(name,None)
            else: os.environ[name]=value

def preflight(root:Path,memory_path:Path)->dict:
    runtime=_runtime(root,memory_path); discovered=runtime.discover(); verified=runtime.memory.verify()
    return {"status":"ready","identity_id":runtime.identity["id"],"identity_name":runtime.identity["name"],
            "identity_fingerprint":runtime.identity_fingerprint,"inventory_files":len(discovered["inventory"].files),
            "graph_nodes":len(discovered["graph"]["nodes"]),"graph_edges":len(discovered["graph"]["edges"]),
            "graph_truncated":discovered["graph"]["truncated"],"toolchains":discovered["toolchains"],
            "memory_events":verified}

def dispatch(root:Path,memory_path:Path,github_output:str="")->dict:
    from roadmap_dispatcher import select_next_task,load_json,write_github_output
    runtime=_runtime(root,memory_path)
    result=select_next_task((root/"ROADMAP.txt").read_text(encoding="utf-8"),
        load_json(root/"roadmap_execution.json",{}),load_json(root/"engineering-memory.json",{"records":[]}),
        load_json(root/"roadmap_evidence.json",{"schema":1,"verified_existing_tasks":[]}),root)
    runtime.memory.append("workflow_task_dispatch",{"status":result.get("status"),"task_id":result.get("task_id"),"phase":result.get("phase")})
    phase=result.get("phase")
    runtime.record_development("task_dispatched",{"status":str(result.get("status") or "unknown"),"task_id":str(result.get("task_id") or "")[:100],"phase":phase if isinstance(phase,(int,str)) else -1})
    if github_output: write_github_output(github_output,result)
    return result

def generate(root:Path,memory_path:Path)->dict:
    runtime=_runtime(root,memory_path)
    runtime.memory.append("workflow_generation_started",{"task":os.getenv("USER_TASK","")[:500]})
    _run_local_generator_adapter(runtime)
    changed=subprocess.run(["git","ls-files","--modified","--others","--exclude-standard"],cwd=root,capture_output=True,text=True,check=True).stdout.splitlines()
    if not changed: raise RuntimeError("Coder completed without tracked or untracked file changes.")
    untracked=subprocess.run(["git","ls-files","--others","--exclude-standard"],cwd=root,capture_output=True,text=True,check=True).stdout.splitlines()
    if untracked: subprocess.run(["git","add","-N","--",*untracked],cwd=root,check=True)
    from .pipeline import EngineeringPipeline
    from .contracts import ReviewResult
    pipeline=EngineeringPipeline(root,runtime.memory)

    def independent_review(paths):
        review_result=review(root,memory_path)
        report_path=root/"review-report.json"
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

    assessment=pipeline.assess_worktree(reviewer=independent_review)
    if assessment.get("state")!="accepted":
        runtime.memory.append("workflow_generation_blocked",assessment)
        raise RuntimeError("Unified EngineeringPipeline blocked generated changes: "+str(assessment.get("reason","unknown")))
    runtime.memory.append("workflow_generation_accepted",{
        "changed_paths":assessment["changed_paths"],"diff_sha256":assessment["diff_sha256"],
        "quality_passed":True,"reviewed_paths":assessment["reviewed_paths"],
    })
    runtime.record_development("generation_accepted",{"files":assessment["changed_paths"],"status":"accepted"})
    return {"status":"generated","changed_paths":assessment["changed_paths"],
            "diff_sha256":assessment["diff_sha256"],"quality":assessment["quality"],
            "reviewed_paths":assessment["reviewed_paths"],"pipeline":"unified"}

def repair(root:Path,memory_path:Path,feedback_file:Path)->dict:
    """Run one explicitly requested local-model repair using captured validator evidence."""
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
    runtime=_runtime(root,memory_path)
    before=subprocess.run(["git","diff","--binary","HEAD"],cwd=root,capture_output=True,check=True).stdout
    before_hash=__import__("hashlib").sha256(before).hexdigest()
    previous=os.environ.get("VALIDATION_FEEDBACK")
    os.environ["VALIDATION_FEEDBACK"]=feedback
    try:
        _run_local_generator_adapter(runtime)
    finally:
        if previous is None:
            os.environ.pop("VALIDATION_FEEDBACK",None)
        else:
            os.environ["VALIDATION_FEEDBACK"]=previous
    after=subprocess.run(["git","diff","--binary","HEAD"],cwd=root,capture_output=True,check=True).stdout
    after_hash=__import__("hashlib").sha256(after).hexdigest()
    if after_hash==before_hash:
        raise RuntimeError("Local repair made no progress; refusing to repeat an unchanged patch.")
    changed=subprocess.run(
        ["git","ls-files","--modified","--others","--exclude-standard"],
        cwd=root,capture_output=True,text=True,check=True,
    ).stdout.splitlines()
    changed=sorted(set(changed))
    if not changed:
        raise RuntimeError("Local repair produced no changed files.")
    untracked=subprocess.run(
        ["git","ls-files","--others","--exclude-standard"],
        cwd=root,capture_output=True,text=True,check=True,
    ).stdout.splitlines()
    if untracked:
        subprocess.run(["git","add","-N","--",*untracked],cwd=root,check=True)
    quality=runtime.quality(changed)
    runtime.memory.append("workflow_validation_repair",{
        "changed_paths":changed,"quality_passed":quality["passed"],
        "feedback_sha256":__import__("hashlib").sha256(feedback.encode("utf-8")).hexdigest(),
        "feedback_chars":len(feedback),
    })
    if not quality["passed"]:
        raise RuntimeError("Repair patch failed deterministic quality gate.")
    runtime.record_development("validation_repair_accepted",{"files":changed,"status":"accepted"})
    return {"status":"repaired","changed_paths":changed,"quality":quality}


def review(root:Path,memory_path:Path)->dict:
    """Review the actual working-tree diff with evidence derived from repository artifacts."""
    import hashlib
    import independent_reviewer
    root=root.resolve(strict=True)
    runtime=_runtime(root,memory_path)
    diff=subprocess.run(["git","diff","--binary","HEAD"],cwd=root,capture_output=True,check=True).stdout
    changed=subprocess.run(["git","diff","--name-only","HEAD"],cwd=root,capture_output=True,text=True,check=True).stdout.splitlines()
    if not diff or not changed:
        raise RuntimeError("Independent review blocked: no actual changed-file diff exists.")
    validation_path=root/"validation.log"
    validation_text=validation_path.read_text(encoding="utf-8",errors="replace")[-16000:] if validation_path.is_file() and not validation_path.is_symlink() else ""
    evidence={
        "changed_paths":sorted(set(changed)),
        "diff_sha256":hashlib.sha256(diff).hexdigest(),
        "diff_bytes":len(diff),
        "validation_log_sha256":hashlib.sha256(validation_text.encode("utf-8")).hexdigest() if validation_text else None,
        "validation_log_present":bool(validation_text),
        "validation_log_excerpt":validation_text[-8000:],
    }
    os.environ["WORKER_SUMMARY"]="DW review of actual changed paths: "+", ".join(sorted(set(changed)))
    os.environ["VALIDATION_EVIDENCE"]=json.dumps(evidence,sort_keys=True,ensure_ascii=False)
    status=independent_reviewer.main()
    report_path=root/"review-report.json"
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
    parser.add_argument("command",choices=["preflight","dispatch","generate","repair","review"])
    parser.add_argument("--root",type=Path,default=Path.cwd())
    parser.add_argument("--memory",type=Path,default=Path(".dw/engineering-memory.sqlite"))
    parser.add_argument("--github-output",default="")
    parser.add_argument("--feedback-file",type=Path,default=Path("validation.log"))
    args=parser.parse_args(argv)
    if args.command=="preflight": result=preflight(args.root,args.memory)
    elif args.command=="dispatch": result=dispatch(args.root,args.memory,args.github_output)
    elif args.command=="generate": result=generate(args.root,args.memory)
    elif args.command=="repair": result=repair(args.root,args.memory,args.feedback_file)
    else: result=review(args.root,args.memory)
    print(json.dumps(result,sort_keys=True,ensure_ascii=False))
    return 0
if __name__=="__main__": raise SystemExit(main())
