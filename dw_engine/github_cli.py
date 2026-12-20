"""Idempotent GitHub PR create/update adapter using the installed gh CLI."""
from __future__ import annotations
import json
import os
import subprocess
from dataclasses import dataclass

class GitHubAdapterError(RuntimeError):
    pass

@dataclass(frozen=True)
class PullRequestResult:
    number:int
    url:str
    head_sha:str
    action:str

def _run(args:list[str],*,env:dict|None=None)->str:
    try:
        result=subprocess.run(args,capture_output=True,text=True,check=True,timeout=45,env=env)
    except (OSError,subprocess.SubprocessError) as exc:
        raise GitHubAdapterError(f"GitHub CLI operation failed: {type(exc).__name__}") from exc
    return result.stdout.strip()

def create_or_update_pull_request(*,repository:str,head:str,base:str,title:str,body:str)->PullRequestResult:
    """Create or update one PR for a branch; refuse a second active DW worker PR."""
    if repository!="denzumaru9/dw":
        raise GitHubAdapterError("Repository boundary rejected the requested target.")
    if not head.startswith("dw/") or not head or base!="main":
        raise GitHubAdapterError("PR branch/base policy rejected the request.")
    if not title.strip() or not body.strip():
        raise GitHubAdapterError("PR title and body are required.")
    token=os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not token:
        raise GitHubAdapterError("A workflow-scoped GitHub token is required.")
    env=dict(os.environ); env["GH_TOKEN"]=token
    raw=_run(["gh","pr","list","--repo",repository,"--state","open","--base",base,
              "--json","number,headRefName,baseRefName,url"],env=env)
    try: opened=json.loads(raw or "[]")
    except json.JSONDecodeError as exc: raise GitHubAdapterError("GitHub returned invalid PR metadata.") from exc
    same=[item for item in opened if item.get("headRefName")==head]
    other=[item for item in opened if str(item.get("headRefName","")).startswith("dw/") and item.get("headRefName")!=head]
    if len(same)>1 or other:
        raise GitHubAdapterError("Another active DW PR exists; refusing to create overlapping work.")
    if same:
        number=int(same[0]["number"])
        _run(["gh","pr","edit",str(number),"--repo",repository,"--title",title,"--body",body],env=env)
        action="updated"
    else:
        _run(["gh","pr","create","--repo",repository,"--base",base,"--head",head,
              "--title",title,"--body",body],env=env)
        raw_view=_run(["gh","pr","view",head,"--repo",repository,"--json","number,url"],env=env)
        try:
            view=json.loads(raw_view); number=int(view["number"])
        except (ValueError,KeyError,json.JSONDecodeError) as exc:
            raise GitHubAdapterError("Created PR could not be resolved for verification.") from exc
        action="created"
    view=json.loads(_run(["gh","pr","view",str(number),"--repo",repository,
                          "--json","number,url,headRefOid,headRefName,baseRefName"],env=env))
    local_sha=_run(["git","rev-parse","HEAD"])
    if view.get("headRefName")!=head or view.get("baseRefName")!=base or view.get("headRefOid")!=local_sha:
        raise GitHubAdapterError("PR head/base does not match the exact local commit.")
    return PullRequestResult(number,str(view["url"]),local_sha,action)
