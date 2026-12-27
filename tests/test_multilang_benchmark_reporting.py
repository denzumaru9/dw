"""Durable progress reporting for the local multi-language model benchmark."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from scripts.dw_multilang_model_benchmark import write_checkpoint


class MultiLanguageBenchmarkReportingTests(unittest.TestCase):
    def test_checkpoint_is_written_as_valid_json_and_can_be_updated(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "report.json"
            first = {
                "schema": 2,
                "status": "RUNNING",
                "completed": False,
                "completed_tasks": 1,
                "tasks": [{"name": "python-word-count", "status": "PASS"}],
            }
            write_checkpoint(path, first)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), first)

            second = {
                **first,
                "completed_tasks": 2,
                "tasks": first["tasks"] + [
                    {"name": "javascript-even-sum", "status": "FAIL"}
                ],
            }
            write_checkpoint(path, second)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), second)
            self.assertEqual(list(path.parent.glob("report.json.*.tmp")), [])

    def test_checkpoint_creates_parent_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "nested" / "reports" / "report.json"
            write_checkpoint(path, {"status": "RUNNING", "tasks": []})
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["status"], "RUNNING")


if __name__ == "__main__":
    unittest.main()
