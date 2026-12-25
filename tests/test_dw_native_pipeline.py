"""Acceptance tests for the read-only native engineering pipeline."""
import hashlib
import unittest

from dw_engine.native_patch_validation import RegressionTestEvidence
from dw_engine.native_pipeline import prepare_native_engineering_pipeline


class NativeEngineeringPipelineTests(unittest.TestCase):
    def setUp(self):
        self.before = "# implementation pending\n"
        self.base_sha = hashlib.sha256(self.before.encode()).hexdigest()
        self.commit = "a" * 40
        self.request = (
            "Implement a Python function named add_numbers that adds two numbers "
            "in src/math_ops.py"
        )

    def test_composes_understanding_synthesis_patch_and_pending_validation(self):
        report = prepare_native_engineering_pipeline(
            self.request, self.before, expected_source_commit_sha=self.commit,
            expected_base_sha256=self.base_sha,
        )
        self.assertEqual(report.status, "pending_validation")
        self.assertEqual(dict(report.stages)["instruction_understanding"], "completed")
        self.assertEqual(dict(report.stages)["code_synthesis"], "completed")
        self.assertEqual(dict(report.stages)["debugging"], "no_failure_evidence")
        self.assertEqual(dict(report.stages)["patch_review"], "ready_for_human_review")
        self.assertEqual(dict(report.stages)["evaluation"], "awaiting_authenticated_execution_and_evidence")
        self.assertEqual(dict(report.stages)["regression_validation"], "pending_validation")
        self.assertEqual(
            report.patch_review.proposal.proposed_sha256,
            hashlib.sha256(report.draft.generated_source.encode()).hexdigest(),
        )
        self.assertEqual(report.regression_evidence.total, 0)

    def test_hash_bound_pass_claims_remain_unverified(self):
        report = prepare_native_engineering_pipeline(
            self.request, self.before, expected_source_commit_sha=self.commit,
            expected_base_sha256=self.base_sha,
            regression_evidence=(RegressionTestEvidence(
                "syntax", "python -m py_compile src/math_ops.py", "passed",
                self.commit, self.base_sha,
                hashlib.sha256("def add_numbers(a, b):\n    return a + b\n".encode()).hexdigest(),
            ),),
        )
        self.assertEqual(report.status, "pending_validation")
        self.assertEqual(report.regression_evidence.status, "provided_unverified")
        self.assertEqual(report.regression_evidence.trust_level, "provided_unverified")

    def test_failed_or_skipped_evidence_blocks_validation(self):
        proposed = hashlib.sha256(
            "def add_numbers(a, b):\n    return a + b\n".encode()
        ).hexdigest()
        report = prepare_native_engineering_pipeline(
            self.request, self.before, expected_source_commit_sha=self.commit,
            expected_base_sha256=self.base_sha,
            regression_evidence=(RegressionTestEvidence(
                "unit", "python -m unittest", "failed", self.commit,
                self.base_sha, proposed,
            ),),
        )
        self.assertEqual(report.status, "validation_blocked")

    def test_unsupported_request_stops_before_patch_review(self):
        report = prepare_native_engineering_pipeline(
            "Explain what Python is in src/math_ops.py", self.before,
            expected_source_commit_sha=self.commit, expected_base_sha256=self.base_sha,
        )
        self.assertEqual(report.status, "blocked")
        self.assertIsNone(report.patch_review)
        self.assertEqual(dict(report.stages)["patch_review"], "not_reached")

    def test_stale_source_snapshot_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            prepare_native_engineering_pipeline(
                self.request, self.before + "# stale\n",
                expected_source_commit_sha=self.commit,
                expected_base_sha256=self.base_sha,
            )

    def test_report_serializes_stages_and_limitations(self):
        report = prepare_native_engineering_pipeline(
            self.request, self.before, expected_source_commit_sha=self.commit,
            expected_base_sha256=self.base_sha,
        )
        payload = report.to_dict()
        self.assertEqual(payload["stages"]["patch_review"], "ready_for_human_review")
        self.assertTrue(payload["limitations"])
        self.assertFalse(payload["patch_review"]["review_required"] is False)


    def test_verified_learning_context_is_carried_into_the_review_draft(self):
        context = '{"kind":"pipeline_repair_result","validation_passed":true,"quality_passed":true}'
        report = prepare_native_engineering_pipeline(
            self.request, self.before,
            expected_source_commit_sha=self.commit,
            expected_base_sha256=self.base_sha,
            verified_learning_context=context,
        )
        self.assertIn(context, report.draft.knowledge_context.text)
        self.assertEqual(
            report.draft.knowledge_context.provenance_status,
            "verified_journal_learning_plus_aggregate_knowledge",
        )
        self.assertIn("hash-chain checked", report.draft.knowledge_context.text)



    def test_debugging_stage_classifies_evidence_without_claiming_root_cause(self):
        evidence = "pytest failed: AssertionError: expected 3 but got 2"
        report = prepare_native_engineering_pipeline(
            self.request, self.before,
            expected_source_commit_sha=self.commit,
            expected_base_sha256=self.base_sha,
            debugging_evidence=evidence,
        )
        self.assertEqual(report.debugging_case.failure_code, "TEST_ASSERTION")
        self.assertEqual(report.debugging_case.evidence, evidence)
        self.assertFalse(report.debugging_case.root_cause_confirmed)
        self.assertEqual(dict(report.stages)["debugging"], "classified_unconfirmed")
        self.assertEqual(report.to_dict()["debugging_case"]["failure_code"], "TEST_ASSERTION")



if __name__ == "__main__":
    unittest.main(verbosity=2)
