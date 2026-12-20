"""Fail-closed review coverage contract."""
from .contracts import ReviewResult
def verify_review_coverage(changed_paths:list[str],reviewed_paths:list[str],findings:list[str]|None=None)->ReviewResult:
    expected=set(changed_paths); reviewed=set(reviewed_paths); issues=tuple(findings or ())
    if not expected: return ReviewResult(False,False,tuple(sorted(reviewed)),issues,"No changed-file evidence supplied.")
    if len(expected)!=len(changed_paths) or len(reviewed)!=len(reviewed_paths): return ReviewResult(False,False,tuple(sorted(reviewed)),issues,"Duplicate path evidence is invalid.")
    missing=sorted(expected-reviewed); extra=sorted(reviewed-expected)
    if missing or extra: return ReviewResult(False,False,tuple(sorted(reviewed)),issues,f"Incomplete review coverage; missing={missing}, extra={extra}.")
    return ReviewResult(True,not issues,tuple(sorted(reviewed)),issues,"Complete review coverage." if not issues else "Findings require remediation.")
