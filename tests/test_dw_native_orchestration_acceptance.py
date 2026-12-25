"""Acceptance of production Brain -> Runtime -> native pipeline routing."""
import hashlib
import tempfile
import unittest
from pathlib import Path

from dw_engine.runtime import Runtime, RuntimeConfig


class NativeProductionOrchestrationTests(unittest.TestCase):
    def test_brain_capability_routes_natural_language_into_runtime_pipeline_and_ledger(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            repository = root / "repository"
            repository.mkdir()
            memory_path = root / "engineering-memory.sqlite3"
            runtime = Runtime(RuntimeConfig(repository, memory_path))
            request = (
                "Implement a Python function named max_of_two that returns "
                "the maximum of two numbers in src/solution.py"
            )
            result = runtime.brain.orchestrator.invoke(
                "native_engineering", "prepare_engineering",
                request=request, original_content="",
                expected_source_commit_sha="a" * 40,
                expected_base_sha256=hashlib.sha256(b"").hexdigest(),
                task_id="acceptance-max-of-two",
            )
            self.assertTrue(result.success, result.reason)
            report = result.output
            self.assertEqual(report["draft"]["status"], "ready_for_review")
            self.assertIn("def max_of_two", report["draft"]["generated_source"])
            self.assertEqual(report["continuity"]["task_ledger"]["status"], "queued")
            self.assertFalse(report["continuity"]["completion_claimed"])
            self.assertTrue(runtime.memory.verify() >= 1)


if __name__ == "__main__":
    unittest.main()
