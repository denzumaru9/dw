"""Acceptance tests for the fresh v4 natural-language holdout suite."""
from __future__ import annotations

import json
import unittest
from pathlib import Path

from dw_engine.problem_analysis import ProblemRequirement, analyze_problem_text

ROOT = Path(__file__).resolve().parents[1]
SUITE = ROOT / "benchmarks" / "dw_native_qwen_heldout_v4.json"


class NativeHeldoutV4Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = json.loads(SUITE.read_text(encoding="utf-8"))

    def test_native_understands_explicit_unseen_paraphrases_and_preserves_ambiguity(self):
        self.assertEqual(self.payload["suite_id"], "dw-native-qwen-heldout-v4")
        self.assertEqual(len(self.payload["tasks"]), 7)
        passed = []
        for case in self.payload["tasks"]:
            requirements = [
                ProblemRequirement(
                    id=item["id"], title=item["title"],
                    depends_on=tuple(item.get("depends_on", [])),
                    conflicts_with=tuple(item.get("conflicts_with", [])),
                )
                for item in case["requirements"]
            ]
            result = analyze_problem_text(requirements, case["statements"])
            expected = case["expected"]
            observed = {
                "ready": result.analysis.ready,
                "ordered_task_ids": list(result.analysis.ordered_task_ids),
                "conflict_count": len(result.analysis.conflicts),
                "unparsed_statements": list(result.unparsed_statements),
            }
            self.assertEqual(observed, expected, case["id"])
            passed.append(case["id"])
        self.assertEqual(len(passed), 7)

    def test_expected_relations_are_not_present_in_native_requirement_inputs(self):
        for case in self.payload["tasks"]:
            for requirement in case["requirements"]:
                self.assertNotIn("depends_on", requirement)
                self.assertNotIn("conflicts_with", requirement)


if __name__ == "__main__":
    unittest.main()
