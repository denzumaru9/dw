import unittest

from dw_engine.self_coding_acceptance import evaluate_self_coding_acceptance


class SelfCodingAcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.source = "dw_engine/runtime.py"
        self.integration_test = "tests/test_runtime_graph_integration.py"
        self.result = {"status": "completed"}
        self.evidence = [{
            "validation_passed": True,
            "quality_passed": True,
            "assurance_paths": [self.source, self.integration_test],
        }]

    def test_accepts_source_and_phase7_integration_test_with_bound_evidence(self):
        result = evaluate_self_coding_acceptance(
            result=self.result,
            changed_paths=[self.source, self.integration_test],
            persisted_evidence=self.evidence,
            evidence_digest_verified=True,
        )
        self.assertTrue(result["passed"])
        self.assertTrue(result["source_evidence_verified"])
        self.assertTrue(result["integration_test_evidence_verified"])

    def test_rejects_source_only_patch_even_when_quality_passes(self):
        result = evaluate_self_coding_acceptance(
            result=self.result,
            changed_paths=[self.source],
            persisted_evidence=[{
                "validation_passed": True,
                "quality_passed": True,
                "assurance_paths": [self.source],
            }],
            evidence_digest_verified=True,
        )
        self.assertFalse(result["passed"])
        self.assertEqual([], result["integration_test_paths"])

    def test_rejects_unrelated_unit_test_without_phase7_integration_coverage(self):
        result = evaluate_self_coding_acceptance(
            result=self.result,
            changed_paths=[self.source, "tests/test_domain_knowledge.py"],
            persisted_evidence=[{
                "validation_passed": True,
                "quality_passed": True,
                "assurance_paths": [self.source, "tests/test_domain_knowledge.py"],
            }],
            evidence_digest_verified=True,
        )
        self.assertFalse(result["passed"])

    def test_rejects_evidence_that_does_not_cover_integration_test(self):
        result = evaluate_self_coding_acceptance(
            result=self.result,
            changed_paths=[self.source, self.integration_test],
            persisted_evidence=[{
                "validation_passed": True,
                "quality_passed": True,
                "assurance_paths": [self.source],
            }],
            evidence_digest_verified=True,
        )
        self.assertFalse(result["passed"])
        self.assertFalse(result["integration_test_evidence_verified"])

    def test_rejects_unverified_quality_or_evidence_digest(self):
        bad_quality = [{
            "validation_passed": True,
            "quality_passed": False,
            "assurance_paths": [self.source, self.integration_test],
        }]
        result = evaluate_self_coding_acceptance(
            result=self.result,
            changed_paths=[self.source, self.integration_test],
            persisted_evidence=bad_quality,
            evidence_digest_verified=True,
        )
        self.assertFalse(result["passed"])
        result = evaluate_self_coding_acceptance(
            result=self.result,
            changed_paths=[self.source, self.integration_test],
            persisted_evidence=self.evidence,
            evidence_digest_verified=False,
        )
        self.assertFalse(result["passed"])

    def test_rejects_unsafe_paths_in_evidence(self):
        result = evaluate_self_coding_acceptance(
            result=self.result,
            changed_paths=[self.source, self.integration_test, "../secrets.txt"],
            persisted_evidence=[{
                "validation_passed": True,
                "quality_passed": True,
                "assurance_paths": [self.source, self.integration_test, "/tmp/private"],
            }],
            evidence_digest_verified=True,
        )
        self.assertFalse(result["passed"])
        self.assertIn("../secrets.txt", result["unsafe_paths"])
        self.assertNotIn("../secrets.txt", result["source_paths"])


if __name__ == "__main__":
    unittest.main()
