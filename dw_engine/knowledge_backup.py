"""Authenticated, owner-local backups for the encrypted knowledge SQLite database."""
from __future__ import annotations

import os
import secrets
import sqlite3
import stat
import tempfile
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF


MAGIC = b"DWBK1\x00"
NONCE_BYTES = 12
MAX_DATABASE_BYTES = 512 * 1024 * 1024
BACKUP_SALT = b"dw-knowledge-backup-hkdf-sha256-v1"
BACKUP_INFO = b"dw/knowledge/backup/aes-256-gcm/v1"
BACKUP_AAD = b"dw-knowledge-backup:v1"


class KnowledgeBackupError(RuntimeError):
    """Backup creation or restore failed closed."""


def _key(mek: bytes) -> bytes:
    if not isinstance(mek, bytes) or len(mek) != 32:
        raise ValueError("Knowledge backup requires the 32-byte runtime MEK.")
    return HKDF(
        algorithm=hashes.SHA256(), length=32, salt=BACKUP_SALT, info=BACKUP_INFO
    ).derive(mek)


def _check_path(path: Path, *, allow_missing: bool) -> Path:
    if not path.is_absolute() or ".." in path.parts:
        raise KnowledgeBackupError("Backup paths must be absolute and cannot contain traversal.")
    current = Path(path.anchor)
    for part in path.parts[1:]:
        current = current / part
        try:
            info = current.lstat()
        except FileNotFoundError:
            if not allow_missing:
                raise
            continue
        if stat.S_ISLNK(info.st_mode):
            raise KnowledgeBackupError("Backup paths cannot contain symlink components.")
    return path


def _private_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    _check_path(path.parent, allow_missing=False)
    parent_info = path.parent.stat()
    if hasattr(os, "getuid") and parent_info.st_uid != os.getuid():
        raise KnowledgeBackupError("Backup directory must be owned by the current runtime user.")
    os.chmod(path.parent, 0o700)
    if path.parent.stat().st_mode & 0o077:
        raise KnowledgeBackupError("Backup directory must be private (0700 or stricter).")


def create_knowledge_backup(database_path: Path, backup_path: Path, mek: bytes) -> dict:
    """Create an encrypted SQLite-consistent snapshot; never overwrite a backup."""
    source = _check_path(Path(database_path), allow_missing=False)
    target = _check_path(Path(backup_path), allow_missing=True)
    if not source.is_file():
        raise KnowledgeBackupError("Knowledge database must be a regular file.")
    source_info = source.stat()
    if source_info.st_mode & 0o077:
        raise KnowledgeBackupError("Knowledge database permissions must be 0600 or stricter.")
    if hasattr(os, "getuid") and source_info.st_uid != os.getuid():
        raise KnowledgeBackupError("Knowledge database must be owned by the current runtime user.")
    if source.parent.stat().st_mode & 0o077:
        raise KnowledgeBackupError("Knowledge database directory must be private (0700 or stricter).")
    if target.exists():
        raise FileExistsError("Backup target already exists; refusing to overwrite it.")
    _private_parent(target)
    with tempfile.TemporaryDirectory(prefix="dw-knowledge-backup-") as temp_dir:
        os.chmod(temp_dir, 0o700)
        snapshot = Path(temp_dir) / "snapshot.sqlite3"
        with sqlite3.connect(source.as_uri() + "?mode=ro", uri=True) as src, sqlite3.connect(snapshot) as dst:
            src.backup(dst)
        payload = snapshot.read_bytes()
    if not payload or len(payload) > MAX_DATABASE_BYTES:
        raise KnowledgeBackupError("Knowledge database is empty or exceeds the backup size limit.")
    nonce = secrets.token_bytes(NONCE_BYTES)
    encrypted = AESGCM(_key(mek)).encrypt(nonce, payload, BACKUP_AAD)
    blob = MAGIC + nonce + encrypted
    fd, temp_name = tempfile.mkstemp(prefix=".dw-backup-", dir=target.parent)
    temp_path = Path(temp_name)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(blob)
            stream.flush()
            os.fsync(stream.fileno())
        # Hard-link creation is atomic and fails if the destination already exists.
        os.link(temp_path, target, follow_symlinks=False)
        os.chmod(target, 0o600)
    finally:
        try:
            temp_path.unlink()
        except FileNotFoundError:
            pass
    return {"path": str(target), "bytes": len(blob), "encrypted": True}


def restore_knowledge_backup(
    backup_path: Path, target_database_path: Path, mek: bytes, *, overwrite: bool = False
) -> dict:
    """Restore an authenticated snapshot; overwrite requires an explicit flag."""
    source = _check_path(Path(backup_path), allow_missing=False)
    target = _check_path(Path(target_database_path), allow_missing=True)
    if not source.is_file():
        raise KnowledgeBackupError("Backup source must be a regular file.")
    source_info = source.stat()
    if source_info.st_mode & 0o077:
        raise KnowledgeBackupError("Backup source permissions must be 0600 or stricter.")
    if source.parent.stat().st_mode & 0o077:
        raise KnowledgeBackupError("Backup source directory must be private (0700 or stricter).")
    if hasattr(os, "getuid") and source_info.st_uid != os.getuid():
        raise KnowledgeBackupError("Backup source must be owned by the current runtime user.")
    if hasattr(os, "getuid") and source.parent.stat().st_uid != os.getuid():
        raise KnowledgeBackupError("Backup source directory must be owned by the current runtime user.")
    if source_info.st_size > MAX_DATABASE_BYTES + len(MAGIC) + NONCE_BYTES + 16:
        raise KnowledgeBackupError("Backup file exceeds the configured size limit.")
    if target.exists() and not overwrite:
        raise FileExistsError("Restore target exists; set overwrite=True explicitly to replace it.")
    _private_parent(target)
    blob = source.read_bytes()
    if len(blob) < len(MAGIC) + NONCE_BYTES + 16 or not blob.startswith(MAGIC):
        raise KnowledgeBackupError("Backup format is invalid or truncated.")
    nonce_start = len(MAGIC)
    try:
        payload = AESGCM(_key(mek)).decrypt(
            blob[nonce_start:nonce_start + NONCE_BYTES],
            blob[nonce_start + NONCE_BYTES:],
            BACKUP_AAD,
        )
    except (InvalidTag, ValueError) as exc:
        raise KnowledgeBackupError("Backup authentication failed.") from exc
    if not payload or len(payload) > MAX_DATABASE_BYTES:
        raise KnowledgeBackupError("Restored database payload is empty or exceeds the size limit.")
    fd, temp_name = tempfile.mkstemp(prefix=".dw-restore-", suffix=".sqlite3", dir=target.parent)
    temp_path = Path(temp_name)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        with sqlite3.connect(temp_path.as_uri() + "?mode=ro", uri=True) as db:
            result = db.execute("PRAGMA integrity_check").fetchone()
        if not result or result[0] != "ok":
            raise KnowledgeBackupError("Restored SQLite integrity check failed.")
        if target.exists():
            if not overwrite:
                raise FileExistsError("Restore target appeared during restore; refusing to replace it.")
            os.replace(temp_path, target)
        else:
            os.link(temp_path, target, follow_symlinks=False)
        os.chmod(target, 0o600)
    finally:
        try:
            temp_path.unlink()
        except FileNotFoundError:
            pass
    return {"path": str(target), "bytes": len(payload), "integrity": "ok", "overwritten": bool(overwrite)}
