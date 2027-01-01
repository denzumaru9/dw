#!/usr/bin/env python3
"""Reproducible offline benchmark for DW Phase 1.C memory retrieval.

The neural mode reads an already-populated local FastEmbed cache only. It never
downloads model artifacts. Run from the repository root.
"""
from __future__ import annotations

import argparse
import json
import math
import resource
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dw_engine.knowledge_retrieval import hybrid_relevance_score
from dw_engine.semantic_embeddings import LocalSemanticEmbedder, MODEL_NAME


CORPUS = ROOT / "tests" / "fixtures" / "phase1c_retrieval_corpus.json"


def _dcg(relevances: list[int], k: int) -> float:
    return sum(rel / math.log2(index + 2) for index, rel in enumerate(relevances[:k]))


def ranking_metrics(ranked_ids: list[str], relevant_ids: set[str], k: int = 3) -> dict[str, float]:
    top = ranked_ids[:k]
    hits = [1 if item in relevant_ids else 0 for item in top]
    precision = sum(hits) / max(1, k)
    recall = sum(hits) / max(1, len(relevant_ids))
    first_rank = next((index + 1 for index, item in enumerate(ranked_ids) if item in relevant_ids), None)
    reciprocal_rank = 1.0 / first_rank if first_rank else 0.0
    ideal = [1] * min(len(relevant_ids), k)
    ndcg = _dcg(hits, k) / _dcg(ideal, k) if ideal else 0.0
    return {
        f"precision@{k}": precision,
        f"recall@{k}": recall,
        "mrr": reciprocal_rank,
        f"ndcg@{k}": ndcg,
        f"irrelevant_share@{k}": 1.0 - (sum(hits) / max(1, len(top))),
    }


def _rank_deterministic(query: str, candidates: list[dict]) -> list[tuple[str, float]]:
    scored = []
    for item in candidates:
        features = hybrid_relevance_score(query, item["text"])
        # Same freshness assumption for all fixture items; freshness therefore
        # cannot bias the benchmark ordering.
        score = 0.88 * features["score"] + 0.12
        scored.append((item["id"], score))
    return sorted(scored, key=lambda item: (-item[1], item[0]))


def _rank_neural(query: str, candidates: list[dict], embedder: LocalSemanticEmbedder) -> list[tuple[str, float]]:
    texts = [item["text"] for item in candidates]
    similarities = embedder.score_candidates(query, texts)
    if len(similarities) != len(candidates):
        raise RuntimeError("Embedding result count differs from candidate count.")
    scored = []
    for item, similarity in zip(candidates, similarities):
        base = hybrid_relevance_score(query, item["text"])["score"]
        # Mirrors the Terminal blend with equal freshness for fixture candidates.
        score = 0.70 * base + 0.22 * max(-1.0, min(1.0, similarity)) + 0.08
        scored.append((item["id"], score))
    return sorted(scored, key=lambda item: (-item[1], item[0]))


def _rank_hybrid(
    query: str,
    candidates: list[dict],
    embedder: LocalSemanticEmbedder,
    *,
    neural_weight: float = 0.22,
) -> list[tuple[str, float]]:
    """Rank with deterministic features + neural similarity + fixed freshness.

    The neural weight is swept offline; the remaining relevance weight is
    0.92 - neural_weight and freshness remains 0.08, matching the live blend's
    coefficient budget. This benchmark does not change production defaults.
    """
    if not math.isfinite(neural_weight) or not 0.0 <= neural_weight <= 0.92:
        raise ValueError("neural_weight must be finite and between 0 and 0.92")
    similarities = embedder.score_candidates(
        query, [item["text"] for item in candidates]
    )
    if len(similarities) != len(candidates):
        raise RuntimeError("Embedding result count differs from candidate count.")
    relevance_weight = 0.92 - neural_weight
    scored = []
    for item, similarity in zip(candidates, similarities):
        base = hybrid_relevance_score(query, item["text"])["score"]
        score = relevance_weight * base + neural_weight * max(-1.0, min(1.0, similarity)) + 0.08
        scored.append((item["id"], score))
    return sorted(scored, key=lambda item: (-item[1], item[0]))


def evaluate(corpus: dict, mode: str, embedder=None, *, neural_weight: float = 0.22) -> dict:
    per_query = []
    per_language = {}
    elapsed = []
    warmup_ms = 0.0
    if mode in {"neural", "hybrid"}:
        warm_query = corpus["queries"][0]
        warmup_started = time.perf_counter()
        embedder.score_candidates(warm_query["query"], [item["text"] for item in warm_query["candidates"]])
        warmup_ms = (time.perf_counter() - warmup_started) * 1000
    cpu_started = time.process_time()
    for query in corpus["queries"]:
        started = time.perf_counter()
        if mode == "deterministic":
            ranked = _rank_deterministic(query["query"], query["candidates"])
        elif mode == "hybrid":
            ranked = _rank_hybrid(
                query["query"], query["candidates"], embedder,
                neural_weight=neural_weight,
            )
        else:
            ranked = _rank_neural(query["query"], query["candidates"], embedder)
        elapsed.append((time.perf_counter() - started) * 1000)
        metrics = ranking_metrics(
            [item_id for item_id, _score in ranked],
            set(query["relevant_ids"]),
            k=3,
        )
        per_query.append({"query_id": query["id"], "language": query.get("language", "unspecified"), **metrics})
        per_language.setdefault(query.get("language", "unspecified"), []).append(metrics)
    keys = list(per_query[0])
    metric_keys = [key for key in keys if key not in {"query_id", "language"}]
    averages = {
        key: round(statistics.mean(item[key] for item in per_query), 6)
        for key in metric_keys
    }
    language_averages = {
        language: {
            "queries": len(items),
            "metrics_macro_average": {
                key: round(statistics.mean(item[key] for item in items), 6)
                for key in metric_keys
            },
        }
        for language, items in sorted(per_language.items())
    }
    return {
        "mode": mode,
        "queries": len(per_query),
        "candidate_count": sum(len(item["candidates"]) for item in corpus["queries"]),
        "metrics_macro_average": averages,
        "metrics_by_language": language_averages,
        "warmup_latency_ms": round(warmup_ms, 3),
        "latency_ms": {
            "mean": round(statistics.mean(elapsed), 3),
            "p95": round(sorted(elapsed)[min(len(elapsed) - 1, math.ceil(0.95 * len(elapsed)) - 1)], 3),
        },
        "cpu_seconds": round(time.process_time() - cpu_started, 4),
        "per_query": per_query,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("deterministic", "neural", "hybrid", "both"), default="both")
    parser.add_argument("--cache-dir", default=None)
    parser.add_argument("--threads", type=int, default=2)
    args = parser.parse_args()

    corpus = json.loads(CORPUS.read_text(encoding="utf-8"))
    report = {
        "corpus_version": corpus["version"],
        "model": MODEL_NAME,
        "model_cache_policy": "local-files-only; no download",
        "k": 3,
        "results": {},
    }

    if args.mode in ("deterministic", "hybrid", "both"):
        report["results"]["deterministic"] = evaluate(corpus, "deterministic")

    if args.mode in ("neural", "hybrid", "both"):
        started = time.perf_counter()
        cpu_started = time.process_time()
        embedder = LocalSemanticEmbedder(cache_dir=args.cache_dir, threads=args.threads)
        report["neural_cold_load_seconds"] = round(time.perf_counter() - started, 3)
        report["neural_cold_load_cpu_seconds"] = round(time.process_time() - cpu_started, 4)
        if args.mode in ("neural", "both"):
            report["results"]["neural"] = evaluate(corpus, "neural", embedder)
        if args.mode == "hybrid":
            weights = (0.10, 0.15, 0.18, 0.22, 0.26)
            report["results"]["hybrid_weight_sweep"] = {
                f"neural_{weight:.2f}": evaluate(
                    corpus, "hybrid", embedder, neural_weight=weight
                )
                for weight in weights
            }
        report["peak_rss_mb"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 2)

    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
