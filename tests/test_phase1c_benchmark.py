from __future__ import annotations

import unittest
from unittest.mock import patch

import json
from pathlib import Path

from scripts.benchmark_phase1c_retrieval import _rank_hybrid, evaluate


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
        language_counts = {language: sum(item.get("language") == language for item in queries) for language in ("id", "en")}
        self.assertTrue(all(count >= 6 for count in language_counts.values()), language_counts)
        for item in queries:
            candidate_ids = [candidate["id"] for candidate in item["candidates"]]
            self.assertEqual(len(candidate_ids), len(set(candidate_ids)))
            self.assertEqual(6, len(candidate_ids))
            self.assertTrue(set(item["relevant_ids"]).issubset(candidate_ids))
            self.assertTrue(item["query"].strip())
            self.assertTrue(all(candidate["text"].strip() for candidate in item["candidates"]))

    def test_validates_owner_supplied_corpus_schema_and_relevance_labels(self):
        from scripts.benchmark_phase1c_retrieval import validate_corpus
        validate_corpus({
            "version": "owner-v1",
            "queries": [{
                "id": "q1", "query": "pertanyaan", "language": "id",
                "relevant_ids": ["candidate-1"],
                "candidates": [
                    {"id": "candidate-1", "text": "bukti relevan"},
                    {"id": "candidate-2", "text": "bukti pembanding"},
                ],
            }],
        })

    def test_rejects_invalid_owner_corpus_labels(self):
        from scripts.benchmark_phase1c_retrieval import validate_corpus
        invalid = (
            {"version": "v1", "queries": []},
            {"version": "v1", "queries": [
                {"id": "q1", "query": "a", "language": "id", "relevant_ids": ["missing"],
                 "candidates": [{"id": "candidate-1", "text": "evidence"}]}
            ]},
            {"version": "v1", "queries": [
                {"id": "q1", "query": "a", "language": "id", "relevant_ids": ["candidate-1"],
                 "candidates": [{"id": "candidate-1", "text": "one"}, {"id": "candidate-1", "text": "duplicate"}]}
            ]},
        )
        for corpus in invalid:
            with self.subTest(corpus=corpus), self.assertRaises(ValueError):
                validate_corpus(corpus)

    def test_deterministic_benchmark_reports_language_strata(self):
        fixture = Path(__file__).parent / "fixtures" / "phase1c_retrieval_corpus.json"
        corpus = json.loads(fixture.read_text(encoding="utf-8"))
        report = evaluate(corpus, "deterministic")
        self.assertEqual(set(report["metrics_by_language"]), {"en", "id"})
        self.assertEqual(report["metrics_by_language"]["en"]["queries"], 12)
        self.assertEqual(report["metrics_by_language"]["id"]["queries"], 8)
        for language_report in report["metrics_by_language"].values():
            self.assertIn("precision@3", language_report["metrics_macro_average"])
            self.assertIn("ndcg@3", language_report["metrics_macro_average"])


if __name__ == "__main__":
    unittest.main()
