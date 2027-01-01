from __future__ import annotations

import unittest
from unittest.mock import patch

import json
from pathlib import Path

from scripts.benchmark_phase1c_retrieval import _rank_hybrid


class FakeEmbedder:
    def score_candidates(self, query, candidates):
        return [0.0, 1.0]


class Phase1CHybridBenchmarkTests(unittest.TestCase):
    def test_neural_weight_changes_ranking(self):
        candidates = [
            {"id": "lexical", "text": "first"},
            {"id": "neural", "text": "second"},
        ]
        with patch(
            "scripts.benchmark_phase1c_retrieval.hybrid_relevance_score",
            side_effect=[
                {"score": 1.0}, {"score": 0.0},
                {"score": 1.0}, {"score": 0.0},
            ],
        ):
            lexical_heavy = _rank_hybrid(
                "query", candidates, FakeEmbedder(), neural_weight=0.10
            )
            neural_heavy = _rank_hybrid(
                "query", candidates, FakeEmbedder(), neural_weight=0.80
            )

        self.assertEqual(lexical_heavy[0][0], "lexical")
        self.assertEqual(neural_heavy[0][0], "neural")

    def test_rejects_invalid_neural_weight(self):
        candidates = [{"id": "one", "text": "candidate"}]
        for weight in (-0.01, 0.93, float("nan"), float("inf")):
            with self.subTest(weight=weight), self.assertRaises(ValueError):
                _rank_hybrid(
                    "query", candidates, FakeEmbedder(), neural_weight=weight
                )

    def test_rejects_embedding_count_mismatch(self):
        class MismatchEmbedder:
            def score_candidates(self, query, candidates):
                return []

        with self.assertRaises(RuntimeError):
            _rank_hybrid(
                "query", [{"id": "one", "text": "candidate"}],
                MismatchEmbedder(),
            )

    def test_retrieval_fixture_has_representative_bilingual_coverage(self):
        fixture = Path(__file__).parent / "fixtures" / "phase1c_retrieval_corpus.json"
        corpus = json.loads(fixture.read_text(encoding="utf-8"))
        queries = corpus["queries"]
        self.assertGreaterEqual(len(queries), 20)
        query_ids = [item["id"] for item in queries]
        self.assertEqual(len(query_ids), len(set(query_ids)))
        self.assertTrue(any(len(item["relevant_ids"]) > 1 for item in queries))
        for item in queries:
            candidate_ids = [candidate["id"] for candidate in item["candidates"]]
            self.assertEqual(len(candidate_ids), len(set(candidate_ids)))
            self.assertEqual(6, len(candidate_ids))
            self.assertTrue(set(item["relevant_ids"]).issubset(candidate_ids))
            self.assertTrue(item["query"].strip())
            self.assertTrue(all(candidate["text"].strip() for candidate in item["candidates"]))


if __name__ == "__main__":
    unittest.main()
