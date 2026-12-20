import unittest

from recovery_agent import classify_failure


class RecoveryAgentClassificationTests(unittest.TestCase):
    def test_local_patch_rejection_does_not_recommend_cloud_fallback(self):
        evidence = {
            "worker": (
                "Coder provider=local model=qwen2.5-coder:1.5b\n"
                "ERROR: Patch generation failed after 3 generation round(s); "
                "Last failure: Patch ditolak validator: tidak ada perubahan implementasi production yang nyata."
            ),
            "validation": "",
            "reviewer": "",
        }
        result = classify_failure(
            evidence,
            {"ENCEP_EXTERNAL_AI_ENABLED": "false"},
            coder_provider="local",
        )
        self.assertEqual("local_patch_rejected", result["failure_category"])
        self.assertTrue(result["retryable"])
        self.assertFalse(result["provider_fallback_allowed"])
        self.assertIn("local coder", result["recommended_next_step"].lower())
        self.assertNotIn("different provider", result["recommended_next_step"].lower())
        self.assertTrue(any("Patch ditolak validator" in line for line in result["evidence"]))

    def test_local_runtime_failure_is_not_misclassified_as_patch_failure(self):
        result = classify_failure(
            {"worker": "Connection refused at http://127.0.0.1:11434", "validation": "", "reviewer": ""},
            {"ENCEP_EXTERNAL_AI_ENABLED": "false"},
            coder_provider="local",
        )
        self.assertEqual("local_runtime_unavailable", result["failure_category"])
        self.assertFalse(result["provider_fallback_allowed"])
        self.assertIn("local inference runtime", result["root_cause"].lower())

    def test_validation_failure_uses_actual_error_lines(self):
        result = classify_failure(
            {"worker": "", "validation": "FAILED tests/test_api.py::test_owner\nAssertionError: expected 200", "reviewer": ""},
            {"ENCEP_EXTERNAL_AI_ENABLED": "false"},
            coder_provider="local",
        )
        self.assertEqual("workspace_validation_failed", result["failure_category"])
        self.assertTrue(any("AssertionError" in line for line in result["evidence"]))

    def test_external_fallback_permission_requires_explicit_enablement(self):
        evidence = {"worker": "Patch ditolak validator", "validation": "", "reviewer": ""}
        disabled = classify_failure(evidence, {"ENCEP_EXTERNAL_AI_ENABLED": "false"}, "local")
        enabled = classify_failure(evidence, {"ENCEP_EXTERNAL_AI_ENABLED": "true"}, "local")
        self.assertFalse(disabled["provider_fallback_allowed"])
        self.assertTrue(enabled["provider_fallback_allowed"])

    def test_unknown_failure_does_not_invent_provider_outage(self):
        result = classify_failure(
            {"worker": "Worker stopped unexpectedly", "validation": "", "reviewer": ""},
            {"ENCEP_EXTERNAL_AI_ENABLED": "false"},
            coder_provider="local",
        )
        self.assertEqual("unclassified", result["failure_category"])
        self.assertFalse(result["retryable"])
        self.assertFalse(result["provider_fallback_allowed"])
        self.assertIn("do not infer a provider outage", result["root_cause"].lower())


if __name__ == "__main__":
    unittest.main()
