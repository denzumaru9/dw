import unittest

from dw_engine.native_engine import BenchmarkSuite
from dw_engine.native_learning import (
    LearningEvaluationError,
    create_learning_candidates,
    evaluate_capability_runs,
    compare_capability_bundles,
)


def make_suite():
    return BenchmarkSuite.from_dict({
        "suite_id": "iec8-test",
        "tasks": [
            {"id": "task-a", "category": "code"},
            {"id": "task-b", "category": "debug"},
        ],
    })


def make_run(suite, run_id="run-1", track="dw_native", passed=True):
    return {
        "suite_id": suite.suite_id,
        "suite_sha256": suite.suite_sha256,
        "track": track,
        "status": "completed",
        "run_id": run_id,
        "commit_sha": "a" * 40,
        "config": {"runner": "unit-test"},
        "environment": {"python": "3.12"},
        "network_access": False,
        "model_calls": False if track == "dw_native" else True,
        **({"config": {"model_id": "qwen-test"}} if track == "qwen_only" else {}),
        "results": [
            {"task_id": "task-a", "passed": passed, "evidence": "artifact://a"},
            {"task_id": "task-b", "passed": not passed, "evidence": "artifact://b"},
        ],
    }


class NativeLearningTests(unittest.TestCase):
    def test_candidates_are_proposals_and_never_promoted(self):
        suite = make_suite()
        candidates = create_learning_candidates(suite, make_run(suite))
        self.assertEqual(len(candidates), 2)
        self.assertTrue(all(item.status == "proposal_only" for item in candidates))
        self.assertTrue(all(item.promotion_allowed is False for item in candidates))
        self.assertTrue(all(item.trust_level == "unverified_benchmark_observation" for item in candidates))

    def test_failed_or_incomplete_runs_are_rejected(self):
        suite = make_suite()
        run = make_run(suite)
        run["status"] = "cancelled"
        with self.assertRaises(LearningEvaluationError):
            create_learning_candidates(suite, run)
        run = make_run(suite)
        run["suite_sha256"] = "0" * 64
        with self.assertRaises(LearningEvaluationError):
            create_learning_candidates(suite, run)

    def test_missing_identity_and_evidence_are_rejected(self):
        suite = make_suite()
        run = make_run(suite)
        del run["run_id"]
        with self.assertRaises(LearningEvaluationError):
            create_learning_candidates(suite, run)
        run = make_run(suite)
        run["results"][0]["evidence"] = ""
        with self.assertRaises(LearningEvaluationError):
            create_learning_candidates(suite, run)

    def test_capability_report_keeps_track_and_category_scores_separate(self):
        suite = make_suite()
        report = evaluate_capability_runs(suite, [
            make_run(suite, "run-1", passed=True),
            make_run(suite, "run-2", passed=False),
        ], expected_track="dw_native")
        self.assertEqual(report.track, "dw_native")
        self.assertEqual(report.run_count, 2)
        self.assertEqual(report.task_count, 4)
        self.assertEqual(report.pass_rate, 0.5)
        self.assertEqual(report.generalization_claim, "not_established")
        self.assertEqual(report.status, "measured_development_suite")

    def test_duplicate_runs_and_mixed_tracks_are_rejected(self):
        suite = make_suite()
        with self.assertRaises(LearningEvaluationError):
            evaluate_capability_runs(suite, [make_run(suite), make_run(suite)])
        qwen = make_run(suite, "qwen-1", track="qwen_only")
        with self.assertRaises(LearningEvaluationError):
            evaluate_capability_runs(suite, [make_run(suite), qwen])

    def test_paired_dw_qwen_comparison_uses_existing_bundles_only(self):
        suite = make_suite()
        native = make_run(suite, "native-run", track="dw_native", passed=True)
        qwen = make_run(suite, "qwen-run", track="qwen_only", passed=False)
        report = compare_capability_bundles(suite, native, qwen)
        self.assertEqual(report.left_track, "dw_native")
        self.assertEqual(report.right_track, "qwen_only")
        self.assertEqual(report.left_passed, 1)
        self.assertEqual(report.right_passed, 1)
        self.assertEqual(report.paired["left_wins"], 1)
        self.assertEqual(report.paired["right_wins"], 1)
        self.assertEqual(report.generalization_claim, "not_established")

    def test_paired_comparison_rejects_same_track_and_duplicate_run(self):
        suite = make_suite()
        native = make_run(suite, "same-run", track="dw_native")
        qwen = make_run(suite, "qwen-run", track="qwen_only")
        with self.assertRaises(LearningEvaluationError):
            compare_capability_bundles(suite, native, qwen, left_track="dw_native", right_track="dw_native")
        qwen["run_id"] = "same-run"
        with self.assertRaises(LearningEvaluationError):
            compare_capability_bundles(suite, native, qwen)

    def test_empty_and_wrong_expected_track_are_rejected(self):
        suite = make_suite()
        with self.assertRaises(LearningEvaluationError):
            evaluate_capability_runs(suite, [])
        with self.assertRaises(LearningEvaluationError):
            evaluate_capability_runs(suite, [make_run(suite)], expected_track="qwen_only")


if __name__ == "__main__":
    unittest.main()
