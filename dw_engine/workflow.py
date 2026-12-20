"""Runtime-backed workflow coordinator; legacy specialists remain narrow adapters."""
from __future__ import annotations
import argparse,json,subprocess,os
from pathlib import Path
from .runtime import Runtime,RuntimeConfig

def _runtime(root:Path,memory:Path)->Runtime:
    return Runtime(RuntimeConfig(root.resolve(),memory))

def preflight(root:Path,memory_path:Path)->dict:
    runtime=_runtime(root,memory_path); discovered=runtime.discover(); verified=runtime.memory.verify()
    return {"status":"ready","inventory_files":len(discovered["inventory"].files),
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
    if github_output: write_github_output(github_output,result)
    return result

def generate(root:Path,memory_path:Path)->dict:
    import gemini_runner
    runtime=_runtime(root,memory_path)
    runtime.memory.append("workflow_generation_started",{"task":os.getenv("USER_TASK","")[:500]})
    gemini_runner.main()
    changed=subprocess.run(["git","ls-files","--modified","--others","--exclude-standard"],cwd=root,capture_output=True,text=True,check=True).stdout.splitlines()
    if not changed: raise RuntimeError("Coder completed without tracked or untracked file changes.")
    untracked=subprocess.run(["git","ls-files","--others","--exclude-standard"],cwd=root,capture_output=True,text=True,check=True).stdout.splitlines()
    if untracked: subprocess.run(["git","add","-N","--",*untracked],cwd=root,check=True)
    quality=runtime.quality(changed)
    if not quality["passed"]:
        runtime.memory.append("workflow_generation_blocked",{"quality":quality})
        raise RuntimeError("Runtime quality gate rejected the generated patch.")
    runtime.memory.append("workflow_generation_accepted",{"changed_paths":sorted(changed)})
    return {"status":"generated","changed_paths":sorted(changed),"quality":quality}

def review(root:Path,memory_path:Path)->dict:
    import independent_reviewer
    runtime=_runtime(root,memory_path)
    status=independent_reviewer.main()
    report_path=root/"review-report.json"
    report=json.loads(report_path.read_text(encoding="utf-8")) if report_path.is_file() else {}
    runtime.memory.append("workflow_independent_review",{"exit_code":status,"gate_result":report.get("gate_result"),
        "review_chunks":report.get("review_chunks",[]),"finding_count":len(report.get("findings",[]))})
    if status!=0: raise RuntimeError("Independent reviewer rejected or could not complete review.")
    return {"status":"passed","review_chunks":report.get("review_chunks",[])}

def main(argv=None):
    parser=argparse.ArgumentParser(prog="dw-workflow")
    parser.add_argument("command",choices=["preflight","dispatch","generate","review"])
    parser.add_argument("--root",type=Path,default=Path.cwd())
    parser.add_argument("--memory",type=Path,default=Path(".dw/engineering-memory.sqlite"))
    parser.add_argument("--github-output",default="")
    args=parser.parse_args(argv)
    if args.command=="preflight": result=preflight(args.root,args.memory)
    elif args.command=="dispatch": result=dispatch(args.root,args.memory,args.github_output)
    elif args.command=="generate": result=generate(args.root,args.memory)
    else: result=review(args.root,args.memory)
    print(json.dumps(result,sort_keys=True,ensure_ascii=False))
    return 0
if __name__=="__main__": raise SystemExit(main())
