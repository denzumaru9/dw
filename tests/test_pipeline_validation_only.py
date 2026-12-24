import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from dw_engine.memory import EngineeringMemory
from dw_engine.pipeline import EngineeringPipeline


class ValidationOnlyPipelineTests(unittest.TestCase):
    def test_worktree_can_pass_without_review_callback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "target"
            root.mkdir()
            (root / "src").mkdir()
            source = root / "src" / "module.py"
            source.write_text("VALUE = 1\n", encoding="utf-8")
            for args in (
                ["git", "init", "-q"],
                ["git", "config", "user.email", "pipeline@example.invalid"],
                ["git", "config", "user.name", "Pipeline Test"],
                ["git", "add", "."],
                ["git", "commit", "-qm", "baseline"],
            ):
                subprocess.run(args, cwd=root, check=True)
            source.write_text("VALUE = 2\n", encoding="utf-8")
            memory = EngineeringMemory(Path(tmp) / "memory.sqlite3")
            pipeline = EngineeringPipeline(root, memory)
            with patch("dw_engine.pipeline.run_validation", return_value={"passed": True, "checks": []}), \
                 patch("dw_engine.pipeline.run_quality_gate", return_value={"passed": True, "findings": []}):
                result = pipeline.assess_worktree()
            self.assertEqual("accepted", result["state"])
            self.assertFalse(result["review_required"])
            self.assertEqual([], result["reviewed_paths"])
            self.assertTrue(result["diff_sha256"])


if __name__ == "__main__":
    unittest.main()
