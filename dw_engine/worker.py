"""Execute one registered deterministic task through the new DW Runtime."""
from __future__ import annotations
import argparse,json,subprocess
from pathlib import Path,PurePosixPath
from .contracts import Task
from .patches import FilePatch,sha256_text,NEW_FILE_PRECONDITION
from .runtime import Runtime,RuntimeConfig

class WorkerTaskError(RuntimeError): pass

def run_registered_task(root:Path,manifest_path:Path,task_id:str|None=None)->dict:
    root=Path(root).resolve(strict=True)
    manifest=json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    tasks=manifest.get("tasks") if isinstance(manifest,dict) else None
    if not isinstance(tasks,list): raise WorkerTaskError("Task manifest must contain a tasks array.")
    for item in tasks:
        if not isinstance(item,dict): raise WorkerTaskError("Task manifest entries must be objects.")
        if task_id and item.get("id")!=task_id: continue
        required=("id","path","before","after")
        if any(not isinstance(item.get(k),str) for k in required) or not item["id"] or not item["path"] or not item["after"]:
            raise WorkerTaskError("Task is missing a valid id/path/after field.")
        path=item["path"]; relative=PurePosixPath(path)
        if relative.is_absolute() or ".." in relative.parts or not path:
            raise WorkerTaskError("Task path is not repository-relative.")
        unresolved=root/path
        if unresolved.is_symlink(): raise WorkerTaskError("Task target cannot be a symlink.")
        creating=not unresolved.exists()
        target=unresolved.resolve(strict=not creating)
        if root not in target.parents or (not creating and not target.is_file()):
            raise WorkerTaskError("Task target must be a confined regular file.")
        if creating and item["before"]!="":
            raise WorkerTaskError("A new-file task must use an empty before value.")
        if not creating and not item["before"]:
            raise WorkerTaskError("An existing-file task must provide a non-empty before value.")
        tracked=subprocess.run(["git","-C",str(root),"ls-files","--error-unmatch",relative.as_posix()],
            capture_output=True,text=True,check=False)
        if (not creating and tracked.returncode!=0) or (creating and tracked.returncode==0):
            raise WorkerTaskError("Existing targets must be tracked; new targets must not already be tracked.")
        current="" if creating else target.read_text(encoding="utf-8")
        expected=item.get("expected_occurrences",1)
        if not isinstance(expected,int) or expected<1: raise WorkerTaskError("Invalid expected_occurrences.")
        count=current.count(item["before"]) if item["before"] else (0 if creating else 1)
        if not creating and count==0:
            if task_id: return {"status":"stale","task_id":item["id"],"path":path}
            continue
        if not creating and count!=expected:
            raise WorkerTaskError(f"Task {item['id']} expected {expected} matches, found {count}.")
        updated=item["after"] if creating else current.replace(item["before"],item["after"])
        task=Task(id=item["id"],title=item.get("summary",item["id"]),description=item.get("summary",""),
                  allowed_paths=(path,),risk=item.get("risk","normal"))
        runtime=Runtime(RuntimeConfig(root,root/".dw"/"engineering-memory.sqlite"))
        precondition=NEW_FILE_PRECONDITION if creating else sha256_text(current)
        changed=runtime.execute(task,[FilePatch(path,precondition,updated)])
        runtime.memory.append("deterministic_task_applied",{"task_id":task.id,"changed_paths":changed})
        return {"status":"applied","task_id":task.id,"path":path,"summary":item.get("summary",task.title)}
    return {"status":"no_pending_task" if not task_id else "not_found"}

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,default=Path.cwd())
    parser.add_argument("--task-file",type=Path,default=Path("deterministic_tasks.json"))
    parser.add_argument("--task-id")
    args=parser.parse_args(argv)
    task_file=args.task_file if args.task_file.is_absolute() else args.root/args.task_file
    result=run_registered_task(args.root,task_file,args.task_id)
    print(json.dumps(result,ensure_ascii=False))
    if result["status"] not in {"applied","no_pending_task"}: raise SystemExit(2)
    return 0
if __name__=="__main__": raise SystemExit(main())
