"""Filesystem confinement; reject symlinks and traversal."""
from pathlib import Path, PurePosixPath
class UnsafePath(ValueError): pass
def confined_path(root: Path, relative: str, *, must_exist: bool=False) -> Path:
    root=root.resolve(strict=True)
    if not isinstance(relative,str) or not relative or "\\" in relative: raise UnsafePath("Expected a POSIX relative path.")
    rel=PurePosixPath(relative)
    if rel.is_absolute() or any(p in {"",".",".."} for p in rel.parts): raise UnsafePath(f"Unsafe path: {relative!r}")
    candidate=root.joinpath(*rel.parts); current=root
    for part in rel.parts:
        current=current/part
        if current.is_symlink(): raise UnsafePath(f"Symlink rejected: {relative!r}")
    resolved=candidate.resolve(strict=must_exist)
    if resolved != root and root not in resolved.parents: raise UnsafePath("Path escapes repository root.")
    if must_exist and not resolved.is_file(): raise UnsafePath("Expected a regular file.")
    return resolved
