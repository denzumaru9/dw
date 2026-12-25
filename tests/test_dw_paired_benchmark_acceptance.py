"""Paired benchmark acceptance for DW-native vs model-assisted decisions.

The suite validates the native track against frozen cases and validates that
run metadata cannot silently label model-backed work as DW-native. Synthetic
comparison rows test arithmetic only; they are not Qwen performance results.
"""
from __future__ import annotations

import json
import unittest
from pathlib import Path

from dw_engine.native_engine import (
    BenchmarkSuite,
    NativeModeError,
    compare_paired,
    enforce_native_mode,
    score_run_bundle,
)
from dw_engine.planning import PlanningError
from dw_engine.problem_analysis import ProblemRequirement, analyze_problem, analyze_problem_text
from dw_engine.native_engine import parse_task_spec


ROOT = Path(__file__).resolve().parents[1]
SUITE_PATH = ROOT / "benchmarks" / "dw_native_qwen_v2.json"


def load_suite_data():
    return json.loads(SUITE_PATH.read_text(encoding="utf-8"))


class DWNativePairedBenchmarkAcceptanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = load_suite_data()
        cls.suite = BenchmarkSuite.from_dict(cls.payload)

    def test_frozen_cases_are_executed_by_native_algorithms(self):
        self.assertEqual(len(self.payload["tasks"]), 12)
        for case in self.payload["tasks"]:
            with self.subTest(task_id=case["id"]):
                expected = case["expected"]
                if case["kind"] == "intake":
                    spec = parse_task_spec(case["prompt"])
                    self.assertEqual(spec.intent, expected["intent"])
                    self.assertEqual(list(spec.target_paths), expected["target_paths"])
                    self.assertEqual(spec.write_permission, expected["write_permission"])
                    self.assertFalse(spec.model_calls_allowed)
                    self.assertFalse(spec.network_allowed)
                    continue

                requirements = [
                    ProblemRequirement(
                        id=item["id"],
                        title=item["title"],
                        depends_on=tuple(item.get("depends_on", [])),
                        conflicts_with=tuple(item.get("conflicts_with", [])),
                    )
                    for item in case["requirements"]
                ]
                if expected.get("raises") == "PlanningError":
                    with self.assertRaises(PlanningError):
                        enforce_native_mode(model_call=False, network_access=False)
                        (analyze_problem_text(requirements, case["statements"])
                         if case["kind"] == "text_problem" else analyze_problem(requirements))
                    continue

                enforce_native_mode(model_call=False, network_access=False)
                if case["kind"] == "text_problem":
                    result = analyze_problem_text(requirements, case["statements"])
                    analysis = result.analysis
                    self.assertEqual(list(result.unparsed_statements), expected["unparsed_statements"])
                else:
                    analysis = analyze_problem(requirements)
                self.assertEqual(analysis.ready, expected["ready"])
                self.assertEqual(list(analysis.ordered_task_ids), expected["ordered_task_ids"])
                self.assertEqual(len(analysis.conflicts), expected["conflict_count"])

    def test_native_run_bundle_requires_model_and_network_to_be_disabled(self):
        results = [
            {"task_id": task["id"], "passed": True, "evidence": f"native-test://{task['id']}"}
            for task in self.payload["tasks"]
        ]
        bundle = {
            "suite_id": self.suite.suite_id,
            "suite_sha256": self.suite.suite_sha256,
            "track": "dw_native",
            "status": "completed",
            "commit_sha": "a" * 40,
            "config": {"mode": "native"},
            "environment": {"DW_EXTERNAL_AI_ENABLED": "false"},
            "model_calls": False,
            "network_access": False,
            "results": results,
        }
        scored = score_run_bundle(self.suite, bundle)
        self.assertEqual(scored["attempted"], 12)
        self.assertEqual(scored["passed"], 12)
        bundle["model_calls"] = True
        with self.assertRaises(ValueError):
            score_run_bundle(self.suite, bundle)
        bundle["model_calls"] = False
        bundle["network_access"] = True
        with self.assertRaises(ValueError):
            score_run_bundle(self.suite, bundle)

    def test_qwen_track_requires_explicit_model_identity_and_model_call_claim(self):
        results = [
            {"task_id": task["id"], "passed": False, "evidence": f"qwen-test://{task['id']}"}
            for task in self.payload["tasks"]
        ]
        bundle = {
            "suite_id": self.suite.suite_id,
            "suite_sha256": self.suite.suite_sha256,
            "track": "qwen_only",
            "status": "completed",
            "commit_sha": "b" * 40,
            "config": {"model_id": "qwen2.5-coder:1.5b-instruct-q5_0"},
            "environment": {"DW_EXTERNAL_AI_ENABLED": "false"},
            "model_calls": True,
            "network_access": False,
            "results": results,
        }
        scored = score_run_bundle(self.suite, bundle)
        self.assertEqual(scored["attempted"], 12)
        bundle["config"] = {}
        with self.assertRaises(ValueError):
            score_run_bundle(self.suite, bundle)

    def test_paired_comparison_requires_exact_same_case_coverage(self):
        left = [
            {"task_id": task["id"], "passed": True}
            for task in self.payload["tasks"]
        ]
        right = [
            {"task_id": task["id"], "passed": task["id"] not in {
                "intake_ambiguous_target", "conflict_not_declared"
            }}
            for task in self.payload["tasks"]
        ]
        comparison = compare_paired(self.suite, left, right)
        self.assertEqual(comparison["left_wins"], 2)
        self.assertEqual(comparison["ties"], 10)
        self.assertEqual(comparison["right_wins"], 0)
        self.assertEqual(comparison["paired_difference"], 0.166667)
        with self.assertRaises(ValueError):
            compare_paired(self.suite, left[:-1], right)

    def test_frozen_suite_hash_changes_when_prompt_or_rubric_changes(self):
        changed = json.loads(json.dumps(self.payload))
        changed["tasks"][0]["prompt"] += " Jangan deploy."
        changed_suite = BenchmarkSuite.from_dict(changed)
        self.assertNotEqual(self.suite.suite_sha256, changed_suite.suite_sha256)


if __name__ == "__main__":
    unittest.main()
