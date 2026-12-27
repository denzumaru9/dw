"""Local integrity-checked version registry for PEFT adapter directories."""
from __future__ import annotations
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import tempfile


class AdapterRegistryError(ValueError):
    pass


def _safe_version(version: str) -> str:
    if not isinstance(version, str) or not version or len(version) > 64 or any(
        c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-" for c in version
    ):
        raise ValueError("version must be a safe identifier")
    return version


def _digest(root: Path) -> str:
    digest = hashlib.sha256()
    all_paths = list(root.rglob("*"))
    if any(path.is_symlink() for path in all_paths):
        raise AdapterRegistryError("adapter contents must not contain symlinks")
    files = sorted(p for p in all_paths if p.is_file())
    for path in files:
        digest.update(path.relative_to(root).as_posix().encode("utf-8"))
        digest.update(path.read_bytes())
    return digest.hexdigest()


class TransformerAdapterRegistry:
    """Copies immutable adapter snapshots and gates active-version changes."""
    def __init__(self, root: str | Path):
        self.root = Path(root).absolute()
        if self.root.is_symlink():
            raise AdapterRegistryError("registry root must not be a symlink")
        self.root.mkdir(parents=True, exist_ok=True)
        self.manifest = self.root / "registry.json"
        if self.manifest.is_symlink():
            raise AdapterRegistryError("registry manifest must not be a symlink")
        if not self.manifest.exists():
            self._write({"schema": 1, "active": None, "versions": []})

    def _read(self):
        try:
            data = json.loads(self.manifest.read_text(encoding="utf-8"))
            if data.get("schema") != 1 or not isinstance(data.get("versions"), list):
                raise AdapterRegistryError("invalid adapter registry manifest")
            return data
        except (OSError, json.JSONDecodeError, AttributeError) as exc:
            raise AdapterRegistryError(f"registry cannot be read: {exc}") from exc

    def _write(self, data):
        fd, temporary = tempfile.mkstemp(prefix=".adapter-registry-", dir=str(self.root))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(data, stream, sort_keys=True, separators=(",", ":"))
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.manifest)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    def register(self, version: str, adapter_path: str | Path, *, evaluation_score: float) -> dict:
        version = _safe_version(version)
        if isinstance(evaluation_score, bool) or not isinstance(evaluation_score, (int, float)) or not math.isfinite(evaluation_score) or not 0 <= evaluation_score <= 1:
            raise ValueError("evaluation_score must be finite and between 0 and 1")
        source = Path(adapter_path).expanduser().absolute()
        if not source.is_dir() or source.is_symlink():
            raise AdapterRegistryError("adapter_path must be an existing local directory")
        data = self._read()
        if any(item.get("version") == version for item in data["versions"]):
            raise ValueError("adapter version already exists")
        destination = self.root / version
        if destination.exists() or destination.is_symlink():
            raise AdapterRegistryError("adapter destination already exists")
        digest = _digest(source)
        shutil.copytree(source, destination, symlinks=False)
        copied_digest = _digest(destination)
        if copied_digest != digest:
            shutil.rmtree(destination, ignore_errors=True)
            raise AdapterRegistryError("adapter copy integrity verification failed")
        data["versions"].append({"version": version, "path": version,
                                 "sha256": digest, "evaluation_score": float(evaluation_score)})
        self._write(data)
        return {"version": version, "path": str(destination), "sha256": digest}

    def _verified(self, item):
        path = self.root / item["path"]
        if path.is_symlink() or not path.is_dir() or _digest(path) != item["sha256"]:
            raise AdapterRegistryError("adapter snapshot is missing or failed integrity verification")
        return path

    def promote(self, version: str, *, minimum_score: float = 0.8, max_regression: float = 0.02) -> dict:
        version = _safe_version(version)
        if not all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and 0 <= x <= 1
                   for x in (minimum_score, max_regression)):
            raise ValueError("promotion thresholds must be finite and between 0 and 1")
        data = self._read()
        candidate = next((x for x in data["versions"] if x.get("version") == version), None)
        if candidate is None:
            raise ValueError("unknown adapter version")
        if candidate["evaluation_score"] < minimum_score:
            raise AdapterRegistryError("candidate is below the minimum evaluation score")
        active = next((x for x in data["versions"] if x.get("version") == data["active"]), None)
        if active and candidate["evaluation_score"] < active["evaluation_score"] - max_regression:
            raise AdapterRegistryError("candidate exceeds the allowed regression threshold")
        path = self._verified(candidate)
        data["active"] = version
        self._write(data)
        return {"active_version": version, "path": str(path), "sha256": candidate["sha256"]}

    def rollback(self, version: str) -> dict:
        version = _safe_version(version)
        data = self._read()
        item = next((x for x in data["versions"] if x.get("version") == version), None)
        if item is None:
            raise ValueError("unknown adapter version")
        path = self._verified(item)
        data["active"] = version
        self._write(data)
        return {"active_version": version, "path": str(path), "sha256": item["sha256"]}

    def active_path(self) -> str:
        data = self._read()
        item = next((x for x in data["versions"] if x.get("version") == data["active"]), None)
        if item is None:
            raise ValueError("no active adapter version")
        return str(self._verified(item))
