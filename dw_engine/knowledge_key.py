"""Owner-local MEK file provisioning and loading.

The MEK is never generated implicitly by the runtime: an absent key must be
provisioned explicitly so restarts cannot silently strand existing ciphertext.
"""
from __future__ import annotations

import os
import secrets
import stat
from pathlib import Path


MEK_BYTES = 32
DEFAULT_MEK_PATH = Path.home() / ".config" / "dw" / "knowledge.mek"


def _mek_path() -> Path:
    configured = os.environ.get("DW_KNOWLEDGE_MEK_FILE")
    path = Path(configured).expanduser() if configured else DEFAULT_MEK_PATH
    if not path.is_absolute() or ".." in path.parts:
        raise ValueError("DW_KNOWLEDGE_MEK_FILE must be an absolute path without traversal.")
    return path


def _check_no_symlink(path: Path) -> None:
    current = Path(path.anchor)
    for part in path.parts[1:]:
        current = current / part
        try:
            info = current.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode):
            raise ValueError("MEK path cannot contain symlink components.")


def create_runtime_mek(path: Path | None = None) -> Path:
    """Create a fresh owner-only MEK file; refuse to overwrite any existing path."""
    target = path.expanduser() if path is not None else _mek_path()
    if not target.is_absolute() or ".." in target.parts:
        raise ValueError("MEK path must be absolute and cannot contain traversal.")
    _check_no_symlink(target)
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    parent_info = target.parent.stat()
    if not stat.S_ISDIR(parent_info.st_mode):
        raise ValueError("MEK parent must be a directory.")
    if hasattr(os, "getuid") and parent_info.st_uid != os.getuid():
        raise PermissionError("MEK directory must be owned by the current runtime user.")
    os.chmod(target.parent, 0o700)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = os.open(target, flags, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(secrets.token_bytes(MEK_BYTES))
            stream.flush()
            os.fsync(stream.fileno())
    except Exception:
        try:
            target.unlink()
        except OSError:
            pass
        raise
    os.chmod(target, 0o600)
    return target


def load_runtime_mek(path: Path | None = None) -> bytes:
    """Load an existing MEK without creating or printing it."""
    target = path.expanduser() if path is not None else _mek_path()
    if not target.is_absolute() or ".." in target.parts:
        raise ValueError("MEK path must be absolute and cannot contain traversal.")
    _check_no_symlink(target)
    info = target.stat()
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("MEK path must be a regular file.")
    if info.st_mode & 0o077:
        raise PermissionError("MEK file permissions must be 0600 or stricter.")
    if hasattr(os, "getuid") and info.st_uid != os.getuid():
        raise PermissionError("MEK file must be owned by the current runtime user.")
    parent_info = target.parent.stat()
    if parent_info.st_mode & 0o077:
        raise PermissionError("MEK directory permissions must be 0700 or stricter.")
    if hasattr(os, "getuid") and parent_info.st_uid != os.getuid():
        raise PermissionError("MEK directory must be owned by the current runtime user.")
    flags = os.O_RDONLY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = os.open(target, flags)
    with os.fdopen(descriptor, "rb") as stream:
        opened = os.fstat(stream.fileno())
        if not stat.S_ISREG(opened.st_mode) or opened.st_mode & 0o077:
            raise PermissionError("Opened MEK file is not a private regular file.")
        if hasattr(os, "getuid") and opened.st_uid != os.getuid():
            raise PermissionError("Opened MEK file is not owned by the current runtime user.")
        value = stream.read(MEK_BYTES + 1)
    if len(value) != MEK_BYTES:
        raise ValueError("MEK file must contain exactly 32 bytes.")
    return value


def load_configured_mek() -> bytes:
    """Resolve the runtime MEK from the explicit environment value or owner file."""
    import base64

    configured = os.environ.get("DW_KNOWLEDGE_ENCRYPTION_KEY")
    if configured is None or configured == "":
        return load_runtime_mek()
    try:
        value = base64.b64decode(configured.encode("ascii"), altchars=b"-_", validate=True)
    except (UnicodeEncodeError, ValueError) as exc:
        raise ValueError("DW_KNOWLEDGE_ENCRYPTION_KEY must be valid base64.") from exc
    if len(value) != MEK_BYTES:
        raise ValueError("DW_KNOWLEDGE_ENCRYPTION_KEY must encode exactly 32 bytes.")
    return value
