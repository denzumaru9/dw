"""GitHub PR planning contracts; no credentials or writes in this module."""
from dataclasses import dataclass
@dataclass(frozen=True)
class PullRequestPlan:
    title:str; body:str; head:str; base:str="main"; changed_paths:tuple[str,...]=(); checks_required:tuple[str,...]=()
def build_pull_request_plan(*,title:str,summary:str,head:str,changed_paths:list[str],checks:list[str])->PullRequestPlan:
    if not title.strip() or not summary.strip() or not head.strip() or not changed_paths: raise ValueError("PR plan requires title, summary, branch and paths.")
    if len(set(changed_paths))!=len(changed_paths): raise ValueError("Duplicate changed paths.")
    body="\n".join(["## Summary",summary,"","## Changed paths",*[f"- {p}" for p in sorted(changed_paths)],"","## Required checks",*[f"- [ ] {c}" for c in checks],"","## Safety","- This plan does not merge or deploy."])
    return PullRequestPlan(title.strip(),body,head,"main",tuple(sorted(changed_paths)),tuple(checks))


def idempotency_key(task_id: str, base_sha: str, changed_paths: list[str]) -> str:
    """Stable proposal key for safe retry/deduplication of the same task and source state."""
    import hashlib
    if not task_id.strip() or not base_sha.strip() or not changed_paths or len(set(changed_paths)) != len(changed_paths):
        raise ValueError("Idempotency key requires task, base SHA and unique changed paths.")
    payload = "\\n".join([task_id, base_sha, *sorted(changed_paths)])
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
