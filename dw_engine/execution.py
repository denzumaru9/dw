"""Task-scoped patch execution; every path must be authorized by the task."""
from __future__ import annotations
from pathlib import PurePosixPath
from pathlib import Path
from .contracts import Task
from .patches import FilePatch,apply_patches
class ExecutionDenied(PermissionError): pass

_OWNER_CONTROLLED_PATHS={"dw_engine/identity.py","docs/DW_IDENTITY.md"}
_CORE_SECURITY_PATHS={"dw_engine/execution.py","dw_engine/patches.py","dw_engine/paths.py","dw_engine/contracts.py","dw_engine/autonomy.py","dw_engine/quality.py","dw_engine/validation.py","dw_engine/review.py","dw_engine/runtime.py","dw_engine/pipeline.py","dw_engine/workflow.py","dw_engine/identity.py","dw_engine/clarification.py","gemini_runner.py","llm_provider.py",".github/workflows/autonomous-dev.yml",".github/workflows/deterministic-worker.yml"}
_SENSITIVE_PARTS={"secret","secrets","credential","credentials","private_keys",".ssh"}
_SENSITIVE_NAMES={"id_rsa","id_ed25519","id_ecdsa","id_dsa"}
_SENSITIVE_SUFFIXES={".pem",".key",".p12",".pfx"}

def _sensitive_path(path:PurePosixPath)->bool:
    parts=[part.lower() for part in path.parts]
    name=parts[-1] if parts else ""
    return (any(part in _SENSITIVE_PARTS for part in parts)
            or name==".env" or name.startswith(".env.")
            or name in _SENSITIVE_NAMES
            or Path(name).suffix.lower() in _SENSITIVE_SUFFIXES)
def execute_task_patches(root:Path,task:Task,patches:list[FilePatch],*,high_risk_authorized:bool=False)->list[str]:
    if task.risk in {"high","critical"} and not high_risk_authorized: raise ExecutionDenied("High/critical risk execution requires separate explicit authorization.")
    if not task.allowed_paths: raise ExecutionDenied("Task has no explicit allowed_paths; execution is denied.")
    if not patches: raise ExecutionDenied("Task has no patch payload.")
    allowed=[PurePosixPath(p) for p in task.allowed_paths]
    for patch in patches:
        candidate=PurePosixPath(patch.path)
        if candidate.as_posix() in _OWNER_CONTROLLED_PATHS: raise ExecutionDenied("DW identity contract is owner-controlled and cannot be modified by worker execution.")
        if candidate.as_posix() in _CORE_SECURITY_PATHS: raise ExecutionDenied("Core authorization/execution/security modules are immutable to model-generated patches; owner-controlled maintenance is required.")
        if _sensitive_path(candidate): raise ExecutionDenied("Writes to credential and secret paths are prohibited by DW identity policy.")
        if candidate.is_absolute() or ".." in candidate.parts or candidate.as_posix() not in {item.as_posix() for item in allowed}:
            raise ExecutionDenied(f"Patch path is outside task authorization: {patch.path}")
    return apply_patches(root,patches)
