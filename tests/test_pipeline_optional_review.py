from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

from dw_engine.memory import EngineeringMemory
from dw_engine.pipeline import EngineeringPipeline


class OptionalReviewPipelineTests(unittest.TestCase):
    def test_deterministic_gates_can_accept_without_independent_reviewer(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "sample.py").write_text("VALUE = 1\n", encoding="utf-8")
            (root / "tests").mkdir()
            (root / "tests" / "test_sample.py").write_text("from sample import VALUE\n\ndef test_value():\n    assert VALUE == 1\n", encoding="utf-8")
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            subprocess.run(["git", "-C", str(root), "config", "user.email", "pipeline@example.invalid"], check=True)
            subprocess.run(["git", "-C", str(root), "config", "user.name", "Pipeline Test"], check=True)
            subprocess.run(["git", "-C", str(root), "add", "sample.py", "tests/test_sample.py"], check=True)
            subprocess.run(["git", "-C", str(root), "commit", "-qm", "baseline"], check=True)
            (root / "sample.py").write_text("VALUE = 2\n", encoding="utf-8")
            (root / "tests" / "test_sample.py").write_text("from sample import VALUE\n\ndef test_value():\n    assert VALUE == 2\n", encoding="utf-8")
            memory = EngineeringMemory(root / "memory.sqlite3")
            result = EngineeringPipeline(root, memory).assess_worktree(reviewer=None)
            self.assertEqual(result["state"], "accepted", result.get("reason"))
            self.assertEqual(result["reviewed_paths"], [])
            self.assertIn("deterministic validation", result["reason"])
            self.assertTrue(result["validation"]["passed"])
            self.assertTrue(result["quality"]["passed"])
            events = memory.events(20)
            accepted = [event for event in events if event["kind"] == "pipeline_accepted"]
            self.assertEqual(len(accepted), 1)
            self.assertFalse(accepted[0]["payload"]["review_performed"])


if __name__ == "__main__":
    unittest.main()
