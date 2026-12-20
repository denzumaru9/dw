"""Task-scoped patch execution; every path must be authorized by the task."""
from __future__ import annotations
from pathlib import PurePosixPath
from pathlib import Path
from .contracts import Task
from .patches import FilePatch,apply_patches
class ExecutionDenied(PermissionError): pass
def execute_task_patches(root:Path,task:Task,patches:list[FilePatch],*,high_risk_authorized:bool=False)->list[str]:
    if task.risk in {"high","critical"} and not high_risk_authorized: raise ExecutionDenied("High/critical risk execution requires separate explicit authorization.")
    if not task.allowed_paths: raise ExecutionDenied("Task has no explicit allowed_paths; execution is denied.")
    if not patches: raise ExecutionDenied("Task has no patch payload.")
    allowed=[PurePosixPath(p) for p in task.allowed_paths]
    for patch in patches:
        candidate=PurePosixPath(patch.path)
        if candidate.is_absolute() or ".." in candidate.parts or not any(candidate.match(pattern.as_posix()) for pattern in allowed):
            raise ExecutionDenied(f"Patch path is outside task authorization: {patch.path}")
    return apply_patches(root,patches)
