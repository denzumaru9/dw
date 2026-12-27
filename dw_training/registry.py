"""Local model registry with evaluation-gated promotion and rollback."""
from __future__ import annotations
import json
import math
from pathlib import Path
from .checkpoint import load_checkpoint, save_checkpoint
from .model import NativeNgramLanguageModel

class PromotionRejected(ValueError):
    pass

class ModelRegistry:
    def __init__(self, root: str | Path):
        self.root = Path(root).absolute()
        if self.root.is_symlink():
            raise ValueError("registry root must not be a symlink")
        self.root.mkdir(parents=True, exist_ok=True)
        self.manifest = self.root / "registry.json"
        if self.manifest.is_symlink():
            raise ValueError("registry manifest must not be a symlink")
        if not self.manifest.exists():
            self._write({"schema": 1, "active": None, "versions": []})

    def _read(self):
        try:
            data = json.loads(self.manifest.read_text(encoding="utf-8"))
            if data.get("schema") != 1 or not isinstance(data.get("versions"), list):
                raise ValueError("invalid registry manifest")
            return data
        except (OSError, json.JSONDecodeError, AttributeError) as exc:
            raise ValueError(f"registry cannot be read: {exc}") from exc

    def _write(self, data):
        temporary = self.manifest.with_suffix(".tmp")
        temporary.write_text(json.dumps(data, sort_keys=True, separators=(",", ":")), encoding="utf-8")
        temporary.replace(self.manifest)

    def register(self, version: str, model: NativeNgramLanguageModel, *, evaluation_score: float) -> Path:
        if not isinstance(version, str) or not version or len(version) > 64 or any(
            c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-" for c in version
        ):
            raise ValueError("version must be a safe identifier")
        if isinstance(evaluation_score, bool) or not isinstance(evaluation_score, (int, float)) or not math.isfinite(evaluation_score) or not 0 <= evaluation_score <= 1:
            raise ValueError("evaluation_score must be finite and between 0 and 1")
        if not isinstance(model, NativeNgramLanguageModel):
            raise TypeError("model must be a NativeNgramLanguageModel")
        data = self._read()
        if any(item.get("version") == version for item in data["versions"]):
            raise ValueError("model version already exists")
        checkpoint = self.root / f"{version}.dwckpt"
        digest = save_checkpoint(model, checkpoint, metadata={"version": version, "evaluation_score": evaluation_score})
        data["versions"].append({"version": version, "checkpoint": checkpoint.name,
                                 "sha256": digest, "evaluation_score": float(evaluation_score)})
        self._write(data)
        return checkpoint

    def promote(self, version: str, *, minimum_score: float = 0.8, max_regression: float = 0.02) -> None:
        if not all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and 0 <= x <= 1
                   for x in (minimum_score, max_regression)):
            raise ValueError("promotion thresholds must be finite and between 0 and 1")
        data = self._read()
        candidate = next((item for item in data["versions"] if item.get("version") == version), None)
        if candidate is None:
            raise ValueError("unknown model version")
        if candidate["evaluation_score"] < minimum_score:
            raise PromotionRejected("candidate is below the minimum evaluation score")
        active = next((item for item in data["versions"] if item.get("version") == data["active"]), None)
        if active and candidate["evaluation_score"] < active["evaluation_score"] - max_regression:
            raise PromotionRejected("candidate exceeds the allowed regression threshold")
        load_checkpoint(self.root / candidate["checkpoint"])
        data["active"] = version
        self._write(data)

    def rollback(self, version: str) -> None:
        data = self._read()
        target = next((item for item in data["versions"] if item.get("version") == version), None)
        if target is None:
            raise ValueError("unknown rollback version")
        load_checkpoint(self.root / target["checkpoint"])
        data["active"] = version
        self._write(data)

    def load_active(self) -> NativeNgramLanguageModel:
        data = self._read()
        active = next((item for item in data["versions"] if item.get("version") == data["active"]), None)
        if active is None:
            raise ValueError("no active model version")
        model, _ = load_checkpoint(self.root / active["checkpoint"])
        return model
