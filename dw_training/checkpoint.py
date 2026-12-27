"""Integrity-checked, atomic local checkpoints."""
from __future__ import annotations
import hashlib
import hmac
import json
import os
from pathlib import Path
import tempfile
from .model import NativeNgramLanguageModel

class CheckpointError(ValueError):
    """Checkpoint is corrupt or unsafe to access."""

def _reject_symlink_components(path: Path) -> None:
    absolute = path.absolute()
    current = Path(absolute.anchor)
    for part in absolute.parts[1:]:
        current = current / part
        if current.is_symlink():
            raise CheckpointError("checkpoint path must not contain symlinks")

def save_checkpoint(model: NativeNgramLanguageModel, path: str | Path, *, metadata: dict | None = None) -> str:
    if not isinstance(model, NativeNgramLanguageModel):
        raise TypeError("model must be a NativeNgramLanguageModel")
    target = Path(path).absolute()
    _reject_symlink_components(target.parent)
    if target.exists() and target.is_symlink():
        raise CheckpointError("checkpoint target must not be a symlink")
    target.parent.mkdir(parents=True, exist_ok=True)
    safe_metadata = metadata or {}
    if not isinstance(safe_metadata, dict):
        raise TypeError("metadata must be an object")
    body = {"schema": 1, "model": model.to_dict(), "metadata": safe_metadata}
    canonical = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    digest = hashlib.sha256(canonical).hexdigest()
    envelope = json.dumps({"sha256": digest, "payload": body}, ensure_ascii=False,
                          sort_keys=True, separators=(",", ":")).encode("utf-8")
    fd, temporary = tempfile.mkstemp(prefix=".dw-checkpoint-", dir=str(target.parent))
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(envelope)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return digest

def load_checkpoint(path: str | Path) -> tuple[NativeNgramLanguageModel, dict]:
    target = Path(path).absolute()
    _reject_symlink_components(target)
    if not target.is_file():
        raise CheckpointError("checkpoint does not exist or is not a regular file")
    try:
        envelope = json.loads(target.read_text(encoding="utf-8"))
        body = envelope["payload"]
        canonical = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        actual = hashlib.sha256(canonical).hexdigest()
        if not isinstance(envelope.get("sha256"), str) or not hmac.compare_digest(actual, envelope["sha256"]):
            raise CheckpointError("checkpoint integrity verification failed")
        if body.get("schema") != 1:
            raise CheckpointError("unsupported checkpoint schema")
        model = NativeNgramLanguageModel.from_dict(body["model"])
        metadata = body.get("metadata", {})
        if not isinstance(metadata, dict):
            raise CheckpointError("checkpoint metadata must be an object")
        return model, metadata
    except CheckpointError:
        raise
    except (OSError, UnicodeError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        raise CheckpointError(f"checkpoint could not be loaded: {exc}") from exc
