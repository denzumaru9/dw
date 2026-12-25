"""Held-out challenge tests for DW-native natural-language relation extraction.

These cases are intentionally phrased outside the v2 allowlist. The native
parser must not fabricate relations; its misses are recorded as coverage gaps
for the paired local-model benchmark.
"""
from __future__ import annotations

import json
import unittest
from pathlib import Path

from dw_engine.problem_analysis import ProblemRequirement, analyze_problem_text

ROOT = Path(__file__).resolve().parents[1]
SUITE = ROOT / "benchmarks" / "dw_native_qwen_heldout_v3.json"


class NativeHeldoutChallengeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = json.loads(SUITE.read_text(encoding="utf-8"))

    def test_suite_is_distinct_and_contains_unseen_paraphrases(self):
        self.assertEqual(self.payload["suite_id"], "dw-native-qwen-heldout-v3")
        self.assertEqual(len(self.payload["tasks"]), 8)
        self.assertTrue(all(item["kind"] == "text_problem" for item in self.payload["tasks"]))

    def test_native_parser_fails_closed_on_unseen_relations(self):
        unsupported = []
        for case in self.payload["tasks"]:
            requirements = [
                ProblemRequirement(
                    id=item["id"],
                    title=item["title"],
                    depends_on=tuple(item.get("depends_on", [])),
                    conflicts_with=tuple(item.get("conflicts_with", [])),
                )
                for item in case["requirements"]
            ]
            result = analyze_problem_text(requirements, case["statements"])
            if result.unparsed_statements:
                unsupported.append(case["id"])
                self.assertEqual(result.unparsed_statements, tuple(case["statements"]))
                self.assertEqual(result.extracted_relations, ())
            else:
                self.assertEqual(
                    list(result.analysis.ordered_task_ids),
                    case["expected"]["ordered_task_ids"],
                )
        # Seven semantic relations are intentionally outside v2's templates.
        self.assertEqual(len(unsupported), 7)

    def test_expected_holdout_relations_are_not_smuggled_into_native_inputs(self):
        for case in self.payload["tasks"]:
            with self.subTest(task_id=case["id"]):
                declared = {
                    (kind, left, right)
                    for kind, left, right in case.get("native_relations", [])
                }
                self.assertEqual(declared, set())
                self.assertNotIn("depends_on", case["requirements"][0])
                self.assertNotIn("conflicts_with", case["requirements"][0])


if __name__ == "__main__":
    unittest.main()
