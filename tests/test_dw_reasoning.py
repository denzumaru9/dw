"""Regression tests for evidence-classified DW root-cause repair guidance."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dw_engine.reasoning import diagnose_validation_failure, engineering_reasoning_protocol, retry_repair_guidance, structure_validation_feedback


class ReasoningDiagnosisTests(unittest.TestCase):
    def test_summary_contract_is_classified_as_mechanical_not_owner_ambiguity(self):
        result = diagnose_validation_failure("summary length is 9; expected 20-300 characters")
        self.assertEqual(result["code"], "SUMMARY_CONTRACT")
        self.assertIn("metadata", result["repair"])

    def test_patch_mismatch_requires_fresh_exact_source(self):
        result = diagnose_validation_failure("The previous patch did not match the repository. Exact current source: def status(): return 1")
        self.assertEqual(result["code"], "PATCH_CONTEXT_MISMATCH")
        self.assertIn("exact current file", result["repair"])

    def test_assertion_failure_targets_production_invariant(self):
        result = diagnose_validation_failure("AssertionError: expected 5, actual 4")
        self.assertEqual(result["code"], "TEST_ASSERTION")
        self.assertIn("production behavior", result["repair"])

    def test_authorization_failure_never_suggests_bypass(self):
        result = diagnose_validation_failure("Permission denied: approval required for security policy change")
        self.assertEqual(result["code"], "AUTHORIZATION")
        self.assertIn("never weaken", result["repair"])

    def test_feedback_redacts_credentials_and_keeps_diagnostic(self):
        result = structure_validation_feedback("API_KEY=supersecretvalue\nAssertionError: expected 5, actual 4")
        self.assertNotIn("supersecretvalue", result)
        self.assertIn("AssertionError", result)

    def test_structured_feedback_preserves_leading_error_and_trailing_source(self):
        feedback = (
            "AssertionError: expected 5, actual 4\\n"
            + ("unrelated context\\n" * 2000)
            + "dw_engine/conversation.py:214: normalize persisted state failed"
        )
        structured = structure_validation_feedback(feedback, limit=2000)
        self.assertIn("AssertionError: expected 5, actual 4", structured)
        self.assertIn("dw_engine/conversation.py:214", structured)
        self.assertLessEqual(len(structured), 2000)

    def test_retry_guidance_contains_classified_evidence_and_root_cause(self):
        guidance = retry_repair_guidance("AssertionError: expected 5, actual 4")
        self.assertIn("VALIDATOR FAILURE CLASS: TEST_ASSERTION", guidance)
        self.assertIn("AssertionError: expected 5, actual 4", guidance)
        self.assertIn("production behavior", guidance)
        self.assertLessEqual(len(guidance), 2400)

    def test_retry_guidance_redacts_credentials_and_bounds_untrusted_feedback(self):
        guidance = retry_repair_guidance("API_KEY=supersecretvalue\n" + ("noise " * 5000), limit=900)
        self.assertNotIn("supersecretvalue", guidance)
        self.assertLessEqual(len(guidance), 900)
        self.assertIn("REQUIRED ROOT-CAUSE REPAIR", guidance)

    def test_protocol_rejects_generic_question_after_mechanical_failure(self):
        prompt = engineering_reasoning_protocol(
            "Implement status behavior",
            "summary length is 9; expected 20-300 characters",
        )
        self.assertIn("SUMMARY_CONTRACT", prompt)
        self.assertIn("Do not ask the owner to solve mechanical formatting", prompt)
        self.assertIn("Never turn exhausted retries alone into a generic owner question", prompt)


if __name__ == "__main__":
    unittest.main(verbosity=2)
