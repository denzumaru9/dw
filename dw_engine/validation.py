"""Argv-only validation runner; no shell interpolation."""
from __future__ import annotations
import subprocess
from dataclasses import dataclass
from pathlib import Path
from .paths import UnsafePath,confined_path
@dataclass(frozen=True)
class ValidationCommand:
    name:str; argv:tuple[str,...]; cwd:str="."; timeout_seconds:int=300
class ValidationError(ValueError): pass
def run_validation(root:Path,commands:list[ValidationCommand],*,max_commands:int=20)->dict:
    root=root.resolve(strict=True)
    if not commands or len(commands)>max_commands: raise ValidationError("Validation command count outside bounds.")
    results=[]
    for item in commands:
        if not item.name or not item.argv or not all(isinstance(x,str) and x for x in item.argv): raise ValidationError("Each check requires name and argv.")
        if not 1<=item.timeout_seconds<=1800: raise ValidationError("Timeout must be 1..1800 seconds.")
        try: cwd=root if item.cwd=="." else confined_path(root,item.cwd)
        except UnsafePath as exc: raise ValidationError(str(exc)) from exc
        if not cwd.is_dir(): raise ValidationError("Validation cwd must be a directory.")
        try:
            run=subprocess.run(list(item.argv),cwd=cwd,capture_output=True,text=True,timeout=item.timeout_seconds,check=False,shell=False)
            results.append({"name":item.name,"passed":run.returncode==0,"returncode":run.returncode,"stdout":run.stdout[-12000:],"stderr":run.stderr[-12000:]})
        except subprocess.TimeoutExpired: results.append({"name":item.name,"passed":False,"returncode":None,"stdout":"","stderr":"Validation timed out."})
        except OSError as exc: results.append({"name":item.name,"passed":False,"returncode":None,"stdout":"","stderr":str(exc)})
    return {"passed":all(x["passed"] for x in results),"checks":results}
