import unittest
from independent_reviewer import validate_review


class IndependentReviewerGateTests(unittest.TestCase):
    def valid(self):
        return {
            "verdict": "PASS",
            "criteria": [{
                "criterion": "Feature handles the requested workflow end to end",
                "status": "PASS",
                "evidence": "Implementation path in apps/core.ts and regression test asserts returned result.",
            }],
            "findings": [],
            "test_gaps": [],
        }

    def paths(self):
        return ["apps/core.ts", "tests/test_core.py"]

    def test_accepts_evidenced_pass(self):
        ok, _ = validate_review(self.valid(), changed_paths=self.paths())
        self.assertTrue(ok)

    def test_fails_closed_on_reviewer_fail(self):
        data = self.valid()
        data["verdict"] = "FAIL"
        self.assertFalse(validate_review(data, changed_paths=self.paths())[0])

    def test_requires_acceptance_criteria(self):
        data = self.valid()
        data["criteria"] = []
        self.assertFalse(validate_review(data, changed_paths=self.paths())[0])

    def test_requires_concrete_evidence(self):
        data = self.valid()
        data["criteria"][0]["evidence"] = "looks good"
        self.assertFalse(validate_review(data, changed_paths=self.paths())[0])

    def test_blocks_high_severity_and_test_gaps(self):
        data = self.valid()
        data["findings"] = [{"severity": "HIGH", "title": "Regression", "detail": "Breaks old flow."}]
        self.assertFalse(validate_review(data, changed_paths=self.paths())[0])
        data = self.valid()
        data["test_gaps"] = ["No regression test"]
        self.assertFalse(validate_review(data, changed_paths=self.paths())[0])

    def test_rejects_evidence_not_tied_to_changed_path(self):
        data = self.valid()
        data["criteria"][0]["evidence"] = "Tests in tests/other.py passed and feature works."
        self.assertFalse(validate_review(data, changed_paths=["apps/core.ts"])[0])

    def test_rejects_malformed_finding_and_test_gaps(self):
        data = self.valid()
        data["findings"] = [{"severity": "UNKNOWN", "title": "Issue", "detail": "Unclear"}]
        self.assertFalse(validate_review(data, changed_paths=["apps/core.ts"])[0])
        data = self.valid()
        data["test_gaps"] = "none"
        self.assertFalse(validate_review(data, changed_paths=["apps/core.ts"])[0])


if __name__ == "__main__":
    unittest.main()
