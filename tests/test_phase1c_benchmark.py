from __future__ import annotations

import unittest
from unittest.mock import patch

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


if __name__ == "__main__":
    unittest.main()
