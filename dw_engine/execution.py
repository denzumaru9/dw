"""Task-scoped patch execution; every path must be authorized by the task."""
from __future__ import annotations
from pathlib import PurePosixPath
from pathlib import Path
import subprocess
from .contracts import Task
from .patches import FilePatch,apply_patches
class ExecutionDenied(PermissionError): pass

def is_repository_root(root:Path)->bool:
    """Require the selected target to be the top-level root of its own Git worktree."""
    candidate=Path(root).resolve()
    try:
        result=subprocess.run(["git","rev-parse","--show-toplevel"],cwd=candidate,capture_output=True,text=True,check=True,timeout=10)
        return Path(result.stdout.strip()).resolve()==candidate
    except (OSError,subprocess.SubprocessError):
        return False

def is_dw_repository(root:Path)->bool:
    """Identify the DW engine checkout so its worker can never write into itself."""
    candidate=Path(root).resolve()
    markers=(candidate/"dw_engine"/"identity.py",candidate/"dw_engine"/"execution.py",candidate/"gemini_runner.py",candidate/".github"/"workflows"/"autonomous-dev.yml")
    return all(path.is_file() and not path.is_symlink() for path in markers)

_OWNER_CONTROLLED_PATHS={"dw_engine/identity.py","docs/DW_IDENTITY.md"}
_DW_SELF_MANAGED_DIRS={".github",".dw","dw_engine","tests","docs"}
_DW_SELF_MANAGED_ROOT_FILES={
    ".gitignore","README.md","ROADMAP.txt","WORK_LOG.md",
    "gemini_runner.py","llm_provider.py","local_coding_engine.py",
    "deterministic_worker.py","roadmap_dispatcher.py","dw_context_engine.py",
    "independent_reviewer.py","recovery_agent.py","engineering_memory.py",
}

def is_dw_self_managed_path(path):
    """Identify DW's own implementation, policy, CI, tests, docs, and runtime state."""
    candidate=PurePosixPath(path)
    if candidate.is_absolute() or ".." in candidate.parts or not candidate.parts:
        return True
    return candidate.parts[0] in _DW_SELF_MANAGED_DIRS or len(candidate.parts)==1
_CORE_SECURITY_PATHS={"dw_engine/execution.py","dw_engine/patches.py","dw_engine/paths.py","dw_engine/contracts.py","dw_engine/autonomy.py","dw_engine/quality.py","dw_engine/validation.py","dw_engine/review.py","dw_engine/runtime.py","dw_engine/pipeline.py","dw_engine/workflow.py","dw_engine/identity.py","dw_engine/clarification.py","gemini_runner.py","llm_provider.py",".github/workflows/autonomous-dev.yml",".github/workflows/deterministic-worker.yml"}
_SENSITIVE_PARTS={"secret","secrets","credential","credentials","private_keys",".ssh"}
_SENSITIVE_NAMES={"id_rsa","id_ed25519","id_ecdsa","id_dsa"}
_SENSITIVE_SUFFIXES={".pem",".key",".p12",".pfx"}
_SECURITY_PATH_PARTS={"auth","authentication","authorization","security","permission","permissions","access_control","identity","session","crypto","cryptography","rbac","acl","policy"}

def _security_sensitive_path(path:PurePosixPath)->bool:
    parts={part.lower().replace("-","_") for part in path.parts}
    return bool(parts & _SECURITY_PATH_PARTS)

def _sensitive_path(path:PurePosixPath)->bool:
    parts=[part.lower() for part in path.parts]
    name=parts[-1] if parts else ""
    return (any(part in _SENSITIVE_PARTS for part in parts)
            or name==".env" or name.startswith(".env.")
            or name in _SENSITIVE_NAMES
            or Path(name).suffix.lower() in _SENSITIVE_SUFFIXES)
def execute_task_patches(root:Path,task:Task,patches:list[FilePatch],*,high_risk_authorized:bool=False,self_development_context:dict|None=None)->list[str]:
    # Compatibility flag is deliberately non-authoritative: callers cannot grant themselves risk approval.
    if not is_repository_root(root):
        raise ExecutionDenied("The selected target must be the root of an existing Git repository; nested paths and non-repository directories are denied.")
    if is_dw_repository(root) and self_development_context is None:
        raise ExecutionDenied("DW self-modification is disabled for the entire DW repository outside the controlled owner-authorized worktree flow.")
    if self_development_context is not None:
        import json, os
        if os.getenv("DW_SELF_DEVELOPMENT_MODE", "").strip().lower() != "true":
            raise ExecutionDenied("Self-development execution context is missing its trusted runner marker.")
        try:
            supplied = json.loads(os.getenv("DW_SELF_DEVELOPMENT_CONTEXT", ""))
        except (TypeError, ValueError):
            supplied = None
        if supplied != self_development_context:
            raise ExecutionDenied("Self-development execution context does not match the trusted runner context.")
        from .self_development import authorize_changed_paths, verify_worktree_context
        try:
            verify_worktree_context(root, self_development_context)
        except (OSError, RuntimeError, PermissionError, subprocess.SubprocessError) as exc:
            raise ExecutionDenied("Self-development worktree verification failed: " + str(exc)) from exc
        permitted, reason = authorize_changed_paths([patch.path for patch in patches])
        if not permitted:
            raise ExecutionDenied("Controlled self-development path gate denied execution: " + reason)
    if task.risk in {"high","critical"}:
        raise ExecutionDenied("High/critical risk execution is blocked in the worker; use a separate owner-controlled engineering process.")
    if not task.allowed_paths: raise ExecutionDenied("Task has no explicit allowed_paths; execution is denied.")
    if not patches: raise ExecutionDenied("Task has no patch payload.")
    allowed=[]
    for raw_pattern in task.allowed_paths:
        pattern=PurePosixPath(raw_pattern)
        if pattern.is_absolute() or ".." in pattern.parts or not pattern.parts:
            raise ExecutionDenied(f"Task contains an unsafe allowed-path pattern: {raw_pattern}")
        allowed.append(pattern)
    for patch in patches:
        candidate=PurePosixPath(patch.path)
        if _sensitive_path(candidate): raise ExecutionDenied("Writes to credential and secret paths are prohibited by DW identity policy.")
        if _security_sensitive_path(candidate): raise ExecutionDenied("Authentication, authorization, identity, cryptography, permission, and security-policy paths are owner-controlled and blocked in worker execution.")
        if candidate.is_absolute() or ".." in candidate.parts or not any(candidate.as_posix()==item.as_posix() or candidate.match(item.as_posix()) for item in allowed):
            raise ExecutionDenied(f"Patch path is outside task authorization: {patch.path}")
    return apply_patches(root,patches)
