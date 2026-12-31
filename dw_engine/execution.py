"""Task-scoped patch execution; every path must be authorized by the task."""
from __future__ import annotations
from pathlib import PurePosixPath
from pathlib import Path
import subprocess
import os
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
# Owner approval enables task-scoped DW engineering across the project. The worker
# still requires an explicit per-run path list; task.allowed_paths remains a second
# independent boundary. Credential material is denied separately below.
_DW_SELF_MODIFICATION_ALLOWLIST={
    "dw_engine/*", "tests/*", "docs/*", ".dw/*", ".github/workflows/*",
    "README.md", "ROADMAP.txt", "WORK_LOG.md", ".gitignore",
    "gemini_runner.py", "llm_provider.py", "local_coding_engine.py",
    "deterministic_worker.py", "roadmap_dispatcher.py", "dw_context_engine.py",
    "independent_reviewer.py", "recovery_agent.py", "engineering_memory.py",
}
_DW_SELF_MODIFICATION_APPROVAL_ENV="DW_SELF_MODIFICATION_APPROVAL"
_DW_SELF_MODIFICATION_APPROVAL_VALUE="OWNER_APPROVED"
_DW_SELF_MODIFICATION_PATHS_ENV="DW_SELF_MODIFICATION_PATHS"

def dw_self_modification_paths()->frozenset[str]:
    """Return explicitly owner-approved DW path patterns; default is deny."""
    if os.environ.get(_DW_SELF_MODIFICATION_APPROVAL_ENV, "") != _DW_SELF_MODIFICATION_APPROVAL_VALUE:
        return frozenset()
    requested={item.strip() for item in os.environ.get(_DW_SELF_MODIFICATION_PATHS_ENV, "").split(",") if item.strip()}
    if not requested:
        return frozenset()

    # Existing workflow callers may pass the configured patterns directly.
    if requested.issubset(_DW_SELF_MODIFICATION_ALLOWLIST):
        return frozenset(requested)

    # Terminal coding narrows Owner's durable directory grant to exact files.
    # Validate each exact path against the base patterns without accepting
    # caller-supplied wildcards, traversal, symlinks-by-name, or protected areas.
    exact_paths=set()
    for raw in requested:
        path=PurePosixPath(raw)
        candidate=path.as_posix()
        if (path.is_absolute() or not path.parts or ".." in path.parts
                or candidate != raw or "*" in raw or "?" in raw
                or any(pattern.endswith("/*") and candidate.startswith(pattern[:-1])
                       for pattern in _DW_SELF_MODIFICATION_ALLOWLIST) is False
                and candidate not in _DW_SELF_MODIFICATION_ALLOWLIST):
            return frozenset()
        if (candidate in _CORE_SECURITY_PATHS or _security_sensitive_path(path)
                or _sensitive_path(path) or candidate.startswith(".github/")):
            return frozenset()
        if not any(candidate == pattern or
                   (pattern.endswith("/*") and candidate.startswith(pattern[:-1]))
                   for pattern in _DW_SELF_MODIFICATION_ALLOWLIST):
            return frozenset()
        exact_paths.add(candidate)
    return frozenset(exact_paths)

def _dw_self_path_is_authorized(path:PurePosixPath,patterns:frozenset[str])->bool:
    """Match a changed file against owner-approved exact paths or directory scopes."""
    candidate=path.as_posix()
    for pattern in patterns:
        if candidate==pattern:
            return True
        if pattern.endswith("/*") and candidate.startswith(pattern[:-1]):
            return True
    return False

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
def _phase_security_scope_authorized(root:Path,task:Task)->bool:
    """Verify security scope from durable owner authorization, never caller flags alone."""
    import json,re
    match=re.fullmatch(r"phase-(\d{2})-task-\d{2}",str(getattr(task,"id","")))
    if not match:
        return False
    phase=int(match.group(1))
    try:
        state=json.loads((Path(root)/"roadmap_execution.json").read_text(encoding="utf-8"))
        auth=state.get("authorization",{}) if isinstance(state,dict) else {}
        return (auth.get("granted") is True
            and state.get("dispatch_mode")=="implementation_queue"
            and phase in state.get("implementation_queue",[])
            and phase in state.get("authorized_phases",[])
            and phase in auth.get("security_scope_authorized_phases",[]))
    except (OSError,ValueError,TypeError,AttributeError):
        return False


def execute_task_patches(root:Path,task:Task,patches:list[FilePatch],*,high_risk_authorized:bool=False,self_modification_authorized:bool=False,security_scope_authorized:bool=False)->list[str]:
    # Compatibility flag is deliberately non-authoritative: callers cannot grant themselves risk approval.
    if not is_repository_root(root):
        raise ExecutionDenied("The selected target must be the root of an existing Git repository; nested paths and non-repository directories are denied.")
    dw_self_target=is_dw_repository(root)
    self_paths=dw_self_modification_paths()
    if dw_self_target and (not self_modification_authorized or not self_paths):
        raise ExecutionDenied("DW self-modification requires explicit owner approval and a non-empty explicit path-pattern allowlist.")
    if not dw_self_target and self_modification_authorized:
        raise ExecutionDenied("Self-modification authorization cannot be used outside the DW repository.")
    verified_security_scope = bool(dw_self_target and self_modification_authorized and security_scope_authorized and _phase_security_scope_authorized(root,task))
    task_text=(str(getattr(task,"title",""))+" "+str(getattr(task,"id",""))+" "+" ".join(p.path for p in patches)).lower()
    security_task=any(term in task_text for term in ("auth","security","permission","identity","session","rbac","access control","security policy"))
    non_overridable=any(term in task_text for term in ("credential","secret","private key","cryptograph","crypto","privilege escalation","ci privilege","deployment","production","paid service"))
    if task.risk in {"high","critical"} and not (verified_security_scope and security_task and not non_overridable):
        raise ExecutionDenied("High/critical risk execution requires explicit phase-scoped owner security authorization; secret, crypto, CI privilege, deployment, production and paid-resource work remains blocked.")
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
        if _security_sensitive_path(candidate) and not (verified_security_scope and security_task and not non_overridable and _dw_self_path_is_authorized(candidate,self_paths)): raise ExecutionDenied("Authentication, authorization, identity, cryptography, permission, and security-policy paths require explicit phase-scoped owner authorization.")
        if dw_self_target and not _dw_self_path_is_authorized(candidate,self_paths): raise ExecutionDenied("DW self-modification patch is outside the explicit owner allowlist.")
        if candidate.is_absolute() or ".." in candidate.parts or not any(candidate.as_posix()==item.as_posix() or candidate.match(item.as_posix()) for item in allowed):
            raise ExecutionDenied(f"Patch path is outside task authorization: {patch.path}")
    return apply_patches(root,patches)
