"""Acceptance tests for Brain-bound local generative engineering proposals."""
import tempfile
import unittest
from pathlib import Path

from dw_engine.brain.generative import BrainGenerativeEngineering, _read_repository_sources
from dw_engine.runtime import Runtime, RuntimeConfig


class FakeLocalEngine:
    def __init__(self, payloads=None):
        self.payloads = list(payloads or [])
        self.prompts = []
        self.calls = 0

    def generate_json(self, prompt):
        self.prompts.append(prompt)
        self.calls += 1
        if not self.payloads:
            raise AssertionError("unexpected generation call")
        return self.payloads.pop(0), "local", "fake-local"

    def generate_text(self, prompt):
        self.prompts.append(prompt)
        self.calls += 1
        return "DW local response", "local", "fake-local"


class BrainGenerativeTests(unittest.TestCase):
    def test_patch_generation_returns_source_anchored_proposal_without_mutation(self):
        source = "def add(a, b):\n    return a - b\n"
        engine = FakeLocalEngine([{
            "summary": "Correct addition behavior",
            "edits": [{"path": "src/math_ops.py", "old": "return a - b", "new": "return a + b"}],
        }])
        generator = BrainGenerativeEngineering(engine=engine)
        result = generator.generate_patch(
            "Fix addition", {"src/math_ops.py": source}, ["src/*.py"]
        )
        self.assertEqual(result["status"], "proposal_ready")
        self.assertFalse(result["validation"]["patch_applied"])
        self.assertFalse(result["validation"]["tests_executed"])
        self.assertIn("return a + b", result["changes"][0]["content"])
        self.assertEqual(source, "def add(a, b):\n    return a - b\n")

    def test_repair_retries_with_validation_feedback_after_rejected_candidate(self):
        source = "def value():\n    return 1\n"
        engine = FakeLocalEngine([
            {"summary": "Bad anchor", "edits": [{"path": "src/value.py", "old": "missing", "new": "2"}]},
            {"summary": "Repair return value", "edits": [{"path": "src/value.py", "old": "return 1", "new": "return 2"}]},
        ])
        generator = BrainGenerativeEngineering(engine=engine, max_attempts=2)
        result = generator.repair_patch(
            "Fix value", {"src/value.py": source}, ["src/*.py"],
            {"summary": "Previous candidate"}, "AssertionError: expected 2, got 1",
        )
        self.assertEqual(result["status"], "proposal_ready")
        self.assertEqual(result["attempts"], 2)
        self.assertIn("AssertionError", engine.prompts[-1])

    def test_self_development_reads_only_explicit_allowlisted_repository_sources(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "dw_engine" / "sample.py"
            source.parent.mkdir()
            source.write_text("def value():\\n    return 1\\n", encoding="utf-8")
            loaded = _read_repository_sources(root, ["dw_engine/sample.py"], ["dw_engine/*"])
            self.assertEqual(loaded, {"dw_engine/sample.py": "def value():\\n    return 1\\n"})
            with self.assertRaises(ValueError):
                _read_repository_sources(root, ["README.md"], ["dw_engine/*"])

    def test_self_development_stays_blocked_without_canonical_dw_grant(self):
        with tempfile.TemporaryDirectory() as directory:
            engine = FakeLocalEngine()
            generator = BrainGenerativeEngineering(engine=engine)
            result = generator.synthesize_self_development(
                Path(directory), "[DW_TASK_ID=phase-01-task-01] [ROADMAP_PHASE=1] Improve a bounded feature",
                {"src/example.py": "def value():\n    return 1\n"},
            )
            self.assertEqual(result["status"], "blocked")
            self.assertFalse(result["execution_started"])
            self.assertEqual(engine.calls, 0)

    def test_brain_exposes_generative_operations_through_orchestrator(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(__file__).resolve().parents[1]
            runtime = Runtime(RuntimeConfig(root, Path(directory) / "memory.sqlite3"))
            brain = runtime.brain
            fake = FakeLocalEngine([{
                "summary": "Correct arithmetic",
                "edits": [{"path": "src/math_ops.py", "old": "return a - b", "new": "return a + b"}],
            }])
            brain.generative.engine = fake
            health = {item["name"]: item for item in brain.orchestrator.health_report()}
            self.assertEqual(
                health["generative_engineering"]["bound_operations"],
                ["generate_natural_language", "generate_patch", "repair_patch", "synthesize_self_development"],
            )
            result = brain.invoke(
                "generative_engineering", "generate_patch",
                task="Fix addition", source_files={"src/math_ops.py": "def add(a, b):\n    return a - b\n"},
                allowed_paths=["src/*.py"],
            )
            self.assertTrue(result.success, result.reason)
            self.assertEqual(result.output["status"], "proposal_ready")


if __name__ == "__main__":
    unittest.main()
