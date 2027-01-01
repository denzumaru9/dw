"""Optional local-only neural embeddings for semantic memory retrieval.

The runtime never downloads model files. Operators must explicitly prepare the
model cache before enabling this backend.
"""
from __future__ import annotations

import math
import os
from functools import lru_cache
from pathlib import Path
from typing import Iterable

# FastEmbed 0.10.1 supports this compact multilingual model (384 dimensions).
# Keep the identifier aligned with the explicit cache-preparation procedure.
MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"


class LocalSemanticEmbedder:
    """FastEmbed-backed multilingual MiniLM model loaded strictly from local cache."""

    def __init__(self, *, cache_dir: str | Path | None = None, threads: int | None = None, model=None):
        if model is None:
            from fastembed import TextEmbedding

            resolved_cache = Path(
                cache_dir
                or os.getenv(
                    "DW_SEMANTIC_EMBEDDING_CACHE",
                    str(Path.home() / ".cache" / "dw" / "fastembed"),
                )
            ).expanduser()
            model = TextEmbedding(
                model_name=MODEL_NAME,
                cache_dir=str(resolved_cache),
                local_files_only=True,
                threads=max(1, min(int(threads if threads is not None else os.getenv("DW_SEMANTIC_EMBEDDING_THREADS", "2")), 4)),
            )
        self._model = model

    @staticmethod
    def _vectors(values: Iterable) -> list[list[float]]:
        vectors = []
        for value in values:
            vector = [float(component) for component in value]
            if not vector or any(not math.isfinite(component) for component in vector):
                raise ValueError("Embedding backend returned an invalid vector.")
            vectors.append(vector)
        return vectors

    @staticmethod
    def _cosine(left: list[float], right: list[float]) -> float:
        if len(left) != len(right):
            raise ValueError("Embedding dimensions do not match.")
        left_norm = math.sqrt(sum(value * value for value in left))
        right_norm = math.sqrt(sum(value * value for value in right))
        if not left_norm or not right_norm:
            return 0.0
        return max(-1.0, min(1.0, sum(a * b for a, b in zip(left, right)) / (left_norm * right_norm)))

    def score_candidates(self, query: str, candidates: list[str]) -> list[float]:
        """Return one cosine similarity per candidate using FastEmbed query/passage modes."""
        if not isinstance(query, str) or not query.strip() or not candidates:
            return []
        if any(not isinstance(item, str) for item in candidates):
            raise TypeError("Embedding candidates must be strings.")
        query_vectors = self._vectors(self._model.query_embed([query]))
        passage_vectors = self._vectors(self._model.passage_embed(candidates))
        if len(query_vectors) != 1 or len(passage_vectors) != len(candidates):
            raise ValueError("Embedding backend returned an unexpected vector count.")
        return [self._cosine(query_vectors[0], vector) for vector in passage_vectors]


@lru_cache(maxsize=4)
def _load_cached_local_semantic_embedder(cache_dir: str, threads: int) -> LocalSemanticEmbedder | None:
    """Load once per process/configuration so each Terminal turn avoids model startup."""
    try:
        return LocalSemanticEmbedder(cache_dir=cache_dir, threads=threads)
    except Exception:
        # Missing package/cache means the deterministic offline scorer remains active.
        return None


def load_local_semantic_embedder() -> LocalSemanticEmbedder | None:
    """Return a process-cached embedder only when explicitly enabled and already cached."""
    if os.getenv("DW_SEMANTIC_EMBEDDINGS_ENABLED", "").strip().lower() != "true":
        return None
    cache_dir = str(Path(os.getenv(
        "DW_SEMANTIC_EMBEDDING_CACHE",
        str(Path.home() / ".cache" / "dw" / "fastembed"),
    )).expanduser())
    try:
        threads = max(1, min(int(os.getenv("DW_SEMANTIC_EMBEDDING_THREADS", "2")), 4))
    except (TypeError, ValueError):
        threads = 2
    return _load_cached_local_semantic_embedder(cache_dir, threads)
