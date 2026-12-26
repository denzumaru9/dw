"""Filesystem path guards for the local encrypted knowledge database."""
from __future__ import annotations

import os
import stat
from pathlib import Path


def checked_knowledge_path(path: Path, *, allow_missing: bool = False) -> Path:
    """Return an absolute path after lstat-checking every existing component.

    Checking each prefix with lstat detects symlinks in any ancestor. Parent
    traversal tokens are rejected so normalization cannot hide a symlink.
    """
    candidate = Path(path).expanduser()
    if ".." in candidate.parts:
        raise ValueError("Knowledge database path cannot contain '..'.")
    absolute = Path(os.path.abspath(os.fspath(candidate)))
    current = Path(absolute.anchor)
    for component in absolute.parts[1:]:
        current = current / component
        try:
            info = current.lstat()
        except FileNotFoundError:
            if allow_missing:
                return absolute
            raise
        if stat.S_ISLNK(info.st_mode):
            raise ValueError("Knowledge database path cannot contain symlink components.")
    return absolute
