"""Bounded repository inventory without following symlinks."""
from __future__ import annotations
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from .paths import confined_path
LANGUAGES={".py":"python",".pyi":"python",".js":"javascript",".jsx":"javascript",".mjs":"javascript",".ts":"typescript",".tsx":"typescript",".java":"java",".kt":"kotlin",".go":"go",".rs":"rust",".rb":"ruby",".php":"php",".cs":"csharp",".cpp":"cpp",".c":"c",".swift":"swift",".dart":"dart",".sql":"sql",".sh":"shell",".yml":"yaml",".yaml":"yaml",".toml":"toml",".json":"json"}
IGNORED={".git",".venv","venv","node_modules","__pycache__",".next","dist","build","target",".idea",".gradle"}
@dataclass(frozen=True)
class FileEntry:
    path:str; language:str; size:int
@dataclass(frozen=True)
class RepositoryInventory:
    root:str; files:tuple[FileEntry,...]; languages:dict[str,int]; total_bytes:int; truncated:bool
    def to_dict(self): return {"root":self.root,"files":[asdict(x) for x in self.files],"languages":self.languages,"total_bytes":self.total_bytes,"truncated":self.truncated}
def inspect_repository(root:Path,*,max_files:int=20000,max_file_bytes:int=2000000)->RepositoryInventory:
    root=root.resolve(strict=True)
    if not root.is_dir() or max_files<1 or max_file_bytes<1: raise ValueError("Invalid repository or inventory limits.")
    entries=[]; counts={}; total=0; truncated=False
    for current,dirs,names in os.walk(root,topdown=True,followlinks=False):
        base=Path(current); dirs[:]=sorted(d for d in dirs if d not in IGNORED and not (base/d).is_symlink())
        for name in sorted(names):
            path=base/name
            if path.is_symlink() or not path.is_file(): continue
            rel=path.relative_to(root).as_posix()
            try: safe=confined_path(root,rel,must_exist=True); size=safe.stat().st_size
            except (OSError,ValueError): continue
            if size>max_file_bytes: continue
            if len(entries)>=max_files: truncated=True; break
            lang=LANGUAGES.get(safe.suffix.lower(),"other"); entries.append(FileEntry(rel,lang,size)); counts[lang]=counts.get(lang,0)+1; total+=size
        if truncated: break
    return RepositoryInventory(str(root),tuple(entries),dict(sorted(counts.items())),total,truncated)
