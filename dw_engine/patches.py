"""Preconditioned bounded patch application with rollback."""
from __future__ import annotations
import hashlib,os,tempfile
from dataclasses import dataclass
from pathlib import Path
from .paths import confined_path
@dataclass(frozen=True)
class FilePatch:
    path:str; expected_sha256:str; content:str
class PatchError(RuntimeError): pass
def sha256_text(value:str)->str: return hashlib.sha256(value.encode("utf-8")).hexdigest()
def apply_patches(root:Path,patches:list[FilePatch],*,max_files:int=20,max_total_bytes:int=1000000)->list[str]:
    root=root.resolve(strict=True)
    if not patches or len(patches)>max_files: raise PatchError("Patch count outside configured bounds.")
    if len({p.path for p in patches})!=len(patches): raise PatchError("Duplicate patch paths are forbidden.")
    prepared=[]; total=0
    for patch in patches:
        target=confined_path(root,patch.path,must_exist=True)
        try: old=target.read_text(encoding="utf-8")
        except (OSError,UnicodeError) as exc: raise PatchError(f"Cannot read {patch.path}: {exc}") from exc
        if sha256_text(old)!=patch.expected_sha256: raise PatchError(f"Stale patch precondition: {patch.path}")
        total+=len(patch.content.encode("utf-8"))
        if total>max_total_bytes: raise PatchError("Patch byte limit exceeded.")
        prepared.append((target,old,patch.content))
    written=[]
    try:
        for target,old,new in prepared:
            with tempfile.NamedTemporaryFile("w",encoding="utf-8",newline="\n",dir=target.parent,prefix=".dw-",delete=False) as f:
                temp=Path(f.name); f.write(new); f.flush(); os.fsync(f.fileno())
            os.replace(temp,target); written.append((target,old))
    except Exception as exc:
        failures=[]
        for target,old in reversed(written):
            try:
                with tempfile.NamedTemporaryFile("w",encoding="utf-8",newline="\n",dir=target.parent,prefix=".dw-rollback-",delete=False) as f:
                    temp=Path(f.name); f.write(old); f.flush(); os.fsync(f.fileno())
                os.replace(temp,target)
            except Exception as rollback_exc: failures.append(str(rollback_exc))
        raise PatchError(f"Patch transaction failed: {exc}; rollback_errors={failures}") from exc
    return [p.path for p in patches]
