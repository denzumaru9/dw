"""Filesystem path guards for the local encrypted knowledge database."""
from __future__ import annotations

import os
import stat
from pathlib import Path


def _validate_directory_component(component: Path, info: os.stat_result) -> None:
    """Require trusted ownership and prevent untrusted directory replacement.

    Ancestors may be owned by root or the current runtime user. Group/world
    writable directories are rejected, except sticky directories such as
    /tmp: the sticky bit prevents other users from unlinking an entry they do
    not own. The database's immediate parent is separately required to be
    private by KnowledgeStore and retrieval.
    """
    if not stat.S_ISDIR(info.st_mode):
        raise ValueError("Knowledge database path ancestors must be directories.")
    if hasattr(os, "getuid") and info.st_uid not in (0, os.getuid()):
        raise ValueError("Knowledge database path directories must be root- or owner-controlled.")
    writable_by_others = bool(info.st_mode & (stat.S_IWGRP | stat.S_IWOTH))
    sticky = bool(info.st_mode & stat.S_ISVTX)
    if writable_by_others and not sticky:
        raise ValueError("Knowledge database path contains an untrusted writable directory.")


def checked_knowledge_path(path: Path, *, allow_missing: bool = False) -> Path:
    """Return an absolute, trusted path after checking every existing component.

    Symlink components and parent traversal are rejected. Existing ancestors
    must be directories controlled by root/the runtime owner; writable shared
    ancestors are accepted only when the sticky bit protects directory entries.
    The final existing component must be an owner-controlled regular file.
    """
    candidate = Path(path).expanduser()
    if ".." in candidate.parts:
        raise ValueError("Knowledge database path cannot contain '..'.")
    absolute = Path(os.path.abspath(os.fspath(candidate)))
    current = Path(absolute.anchor)
    for index, component in enumerate(absolute.parts[1:], start=1):
        current = current / component
        try:
            info = current.lstat()
        except FileNotFoundError:
            if allow_missing:
                return absolute
            raise
        if stat.S_ISLNK(info.st_mode):
            raise ValueError("Knowledge database path cannot contain symlink components.")
        is_final = index == len(absolute.parts) - 1
        if is_final:
            if not stat.S_ISREG(info.st_mode):
                raise ValueError("Knowledge database path must identify a regular file.")
            if hasattr(os, "getuid") and info.st_uid != os.getuid():
                raise ValueError("Knowledge database file must be owned by the current runtime user.")
        else:
            _validate_directory_component(current, info)
    return absolute
