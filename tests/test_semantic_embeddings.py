from __future__ import annotations

import os
import sys
import types
import unittest
from unittest.mock import patch

from dw_engine.semantic_embeddings import LocalSemanticEmbedder, MODEL_NAME, load_local_semantic_embedder


class FakeEmbeddingModel:
    def query_embed(self, values):
        self.query_values = values
        return [[1.0, 0.0]]

    def passage_embed(self, values):
        self.passage_values = values
        return [[1.0, 0.0], [0.0, 1.0]][:len(values)]


class LocalSemanticEmbeddingTests(unittest.TestCase):
    def test_uses_supported_compact_multilingual_fastembed_model(self):
        captured = {}

        class FakeTextEmbedding:
            def __init__(self, **kwargs):
                captured.update(kwargs)

        fake_fastembed = types.SimpleNamespace(TextEmbedding=FakeTextEmbedding)
        with patch.dict(sys.modules, {"fastembed": fake_fastembed}):
            LocalSemanticEmbedder(cache_dir="/tmp/dw-fastembed-test", threads=2)

        self.assertEqual(
            MODEL_NAME,
            "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        )
        self.assertEqual(captured["model_name"], MODEL_NAME)
        self.assertEqual(captured["cache_dir"], "/tmp/dw-fastembed-test")
        self.assertTrue(captured["local_files_only"])

    def test_scores_candidates_with_query_and_passage_api(self):
        model = FakeEmbeddingModel()
        embedder = LocalSemanticEmbedder(model=model)
        scores = embedder.score_candidates("query text", ["related", "unrelated"])
        self.assertEqual(model.query_values, ["query text"])
        self.assertEqual(model.passage_values, ["related", "unrelated"])
        self.assertEqual(scores, [1.0, 0.0])

    def test_rejects_non_finite_vectors(self):
        class InvalidModel(FakeEmbeddingModel):
            def query_embed(self, values):
                return [[float("nan")]]

        with self.assertRaises(ValueError):
            LocalSemanticEmbedder(model=InvalidModel()).score_candidates("q", ["p"])

    def test_rejects_dimension_mismatch(self):
        class MismatchModel(FakeEmbeddingModel):
            def passage_embed(self, values):
                return [[1.0, 0.0, 0.0]]

        with self.assertRaises(ValueError):
            LocalSemanticEmbedder(model=MismatchModel()).score_candidates("q", ["p"])

    def test_disabled_by_default(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(load_local_semantic_embedder())

    def test_enabled_embedder_is_cached_for_repeated_terminal_turns(self):
        from dw_engine.semantic_embeddings import _load_cached_local_semantic_embedder

        _load_cached_local_semantic_embedder.cache_clear()
        with patch.dict(os.environ, {
            "DW_SEMANTIC_EMBEDDINGS_ENABLED": "true",
            "DW_SEMANTIC_EMBEDDING_CACHE": "/tmp/dw-test-embedding-cache",
            "DW_SEMANTIC_EMBEDDING_THREADS": "2",
        }, clear=True):
            with patch("dw_engine.semantic_embeddings.LocalSemanticEmbedder") as constructor:
                instance = object()
                constructor.return_value = instance
                first = load_local_semantic_embedder()
                second = load_local_semantic_embedder()
                self.assertIs(first, instance)
                self.assertIs(second, instance)
                constructor.assert_called_once()
        _load_cached_local_semantic_embedder.cache_clear()

    def test_missing_local_model_falls_back_without_download(self):
        from dw_engine.semantic_embeddings import _load_cached_local_semantic_embedder
        _load_cached_local_semantic_embedder.cache_clear()
        with patch.dict(os.environ, {"DW_SEMANTIC_EMBEDDINGS_ENABLED": "true"}, clear=True):
            with patch("dw_engine.semantic_embeddings.LocalSemanticEmbedder", side_effect=ValueError("cache missing")):
                self.assertIsNone(load_local_semantic_embedder())
        _load_cached_local_semantic_embedder.cache_clear()


if __name__ == "__main__":
    unittest.main()
