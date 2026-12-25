"""Tests for hash-bound but explicitly unverified regression evidence."""
import hashlib
import unittest

from dw_engine.native_patch_review import prepare_native_patch_review
from dw_engine.native_patch_validation import (
    RegressionEvidenceError,
    RegressionTestEvidence,
    validate_regression_evidence,
    validate_patch_review_regression_evidence,
)


COMMIT = "a" * 40
BASE = "b" * 64
PATCH = "c" * 64


def record(test_id="unit:test_case", outcome="passed", **overrides):
    values = {
        "test_id": test_id,
        "command": "python -m unittest tests.test_module",
        "outcome": outcome,
        "source_commit_sha": COMMIT,
        "base_sha256": BASE,
        "proposed_sha256": PATCH,
        "run_url": "https://github.com/denzumaru9/dw/actions/runs/123456",
    }
    values.update(overrides)
    return RegressionTestEvidence(**values)


class RegressionEvidenceTests(unittest.TestCase):
    def validate(self, records):
        return validate_regression_evidence(
            records,
            expected_source_commit_sha=COMMIT,
            expected_base_sha256=BASE,
            expected_proposed_sha256=PATCH,
        )

    def test_empty_evidence_remains_pending(self):
        report = self.validate(())
        self.assertEqual(report.status, "pending_validation")
        self.assertEqual(report.trust_level, "none")
        self.assertEqual(report.total, 0)

    def test_all_passed_claims_remain_explicitly_unverified(self):
        report = self.validate((record("unit:a"), record("unit:b")))
        self.assertEqual(report.status, "provided_unverified")
        self.assertEqual(report.trust_level, "provided_unverified")
        self.assertEqual((report.total, report.passed, report.failed, report.skipped),
                         (2, 2, 0, 0))
        self.assertTrue(any("not been authenticated" in item for item in report.limitations))

    def test_failed_or_skipped_test_blocks_validation(self):
        report = self.validate((record("unit:a"), record("integration:b", "failed"),
                                record("slow:c", "skipped")))
        self.assertEqual(report.status, "validation_blocked")
        self.assertEqual((report.passed, report.failed, report.skipped), (1, 1, 1))

    def test_stale_commit_or_patch_hash_is_rejected(self):
        for overrides, message in (
            ({"source_commit_sha": "d" * 40}, "different source commit"),
            ({"base_sha256": "e" * 64}, "different patch base"),
            ({"proposed_sha256": "f" * 64}, "different proposed patch"),
        ):
            with self.subTest(message=message), self.assertRaisesRegex(
                RegressionEvidenceError, message
            ):
                self.validate((record(**overrides),))

    def test_duplicate_test_ids_are_rejected(self):
        with self.assertRaisesRegex(RegressionEvidenceError, "duplicate"):
            self.validate((record("unit:same"), record("unit:same")))

    def test_incomplete_and_unknown_outcomes_are_rejected(self):
        for overrides, message in (
            ({"command": ""}, "command"),
            ({"test_id": " "}, "test_id"),
            ({"outcome": "success"}, "outcome"),
        ):
            with self.subTest(message=message), self.assertRaisesRegex(
                RegressionEvidenceError, message
            ):
                self.validate((record(**overrides),))

    def test_invalid_run_url_is_rejected(self):
        with self.assertRaisesRegex(RegressionEvidenceError, "GitHub Actions"):
            self.validate((record(run_url="https://example.com/run/1"),))

    def test_review_wrapper_binds_records_to_exact_patch_hashes(self):
        before = "def value():\\n    return 1\\n"
        after = "def value():\\n    return 2\\n"
        review = prepare_native_patch_review(
            "src/value.py", before, after,
            expected_base_sha256=hashlib.sha256(before.encode()).hexdigest(),
        )
        report = validate_patch_review_regression_evidence(
            review,
            (record(
                base_sha256=review.proposal.base_sha256,
                proposed_sha256=review.proposal.proposed_sha256,
            ),),
            source_commit_sha=COMMIT,
        )
        self.assertEqual(report.base_sha256, review.proposal.base_sha256)
        self.assertEqual(report.proposed_sha256, review.proposal.proposed_sha256)
        self.assertEqual(report.status, "provided_unverified")

    def test_review_wrapper_rejects_wrong_review_type(self):
        with self.assertRaisesRegex(RegressionEvidenceError, "NativePatchReview"):
            validate_patch_review_regression_evidence(
                object(), (), source_commit_sha=COMMIT,
            )

    def test_mapping_or_arbitrary_claim_cannot_be_treated_as_evidence(self):
        with self.assertRaisesRegex(RegressionEvidenceError, "RegressionTestEvidence"):
            self.validate(({"test_id": "claimed-pass"},))


if __name__ == "__main__":
    unittest.main(verbosity=2)
