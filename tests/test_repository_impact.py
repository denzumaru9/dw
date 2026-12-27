"""Regression coverage for bounded static repository change-impact analysis."""
import tempfile
import unittest
from pathlib import Path

from dw_engine.graph import build_repository_graph
from dw_engine.impact import ImpactAnalysisError, analyze_change_impact


class RepositoryImpactTests(unittest.TestCase):
    def test_finds_transitive_dependents_of_changed_module(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "base.py").write_text("def value():\n    return 1\n", encoding="utf-8")
            (root / "middle.py").write_text("from base import value\ndef middle():\n    return value()\n", encoding="utf-8")
            (root / "top.py").write_text("from middle import middle\ndef top():\n    return middle()\n", encoding="utf-8")
            graph = build_repository_graph(root)
            result = analyze_change_impact(graph.to_dict(), ["base.py"])
        self.assertEqual(result["impacted_files"], ["middle.py", "top.py"])
        self.assertTrue(result["complete"])
        self.assertEqual(result["method"], "static_reverse_dependency_graph")

    def test_unknown_file_is_reported_instead_of_claiming_no_impact(self):
        graph = {"nodes": [{"id": "file:a.py", "kind": "file", "path": "a.py", "name": "a.py"}],
                 "edges": [], "truncated": False}
        result = analyze_change_impact(graph, ["missing.py"])
        self.assertEqual(result["unknown_changed_paths"], ["missing.py"])
        self.assertFalse(result["complete"])

    def test_truncated_graph_never_claims_complete_impact(self):
        graph = {"nodes": [{"id": "file:a.py", "kind": "file", "path": "a.py", "name": "a.py"}],
                 "edges": [], "truncated": True}
        result = analyze_change_impact(graph, ["a.py"])
        self.assertTrue(result["graph_truncated"])
        self.assertFalse(result["complete"])

    def test_rejects_path_traversal_and_malformed_edges(self):
        graph = {"nodes": [{"id": "file:a.py", "kind": "file", "path": "a.py"}],
                 "edges": [], "truncated": False}
        with self.assertRaises(ImpactAnalysisError):
            analyze_change_impact(graph, ["../outside.py"])
        with self.assertRaises(ImpactAnalysisError):
            analyze_change_impact({**graph, "edges": [{"source": "file:a.py", "target": "missing", "kind": "imports"}]}, ["a.py"])

    def test_unified_brain_invokes_repository_impact_as_a_bound_native_capability(self):
        from dw_engine.runtime import Runtime, RuntimeConfig

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "base.py").write_text("def value():\\n    return 1\\n", encoding="utf-8")
            (root / "consumer.py").write_text(
                "from base import value\\ndef consume():\\n    return value()\\n",
                encoding="utf-8",
            )
            state = root / "state"
            state.mkdir(mode=0o700)
            runtime = Runtime(RuntimeConfig(root, state / "memory.sqlite3"))
            result = runtime.brain.invoke(
                "repository_intelligence", "discover_repository",
                changed_paths=["base.py"],
            )
            self.assertTrue(result.success, result.reason)
            self.assertEqual(result.output["change_impact"]["impacted_files"], ["consumer.py"])
            self.assertTrue(result.output["change_impact"]["complete"])
            health = {item["name"]: item for item in runtime.brain.orchestrator.health_report()}
            self.assertIn("discover_repository", health["repository_intelligence"]["bound_operations"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
