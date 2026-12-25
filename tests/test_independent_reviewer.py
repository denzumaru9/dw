import unittest
from independent_reviewer import validate_review


class IndependentReviewerGateTests(unittest.TestCase):
    def valid(self):
        return {
            "verdict": "PASS",
            "criteria": [{
                "criterion": "Feature handles the requested workflow end to end",
                "status": "PASS",
                "evidence": "Implementation path in src/core.ts and regression test asserts returned result.",
            }],
            "findings": [],
            "test_gaps": [],
        }

    def paths(self):
        return ["src/core.ts", "tests/test_core.py"]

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
        self.assertFalse(validate_review(data, changed_paths=["src/core.ts"])[0])

    def test_rejects_malformed_finding_and_test_gaps(self):
        data = self.valid()
        data["findings"] = [{"severity": "UNKNOWN", "title": "Issue", "detail": "Unclear"}]
        self.assertFalse(validate_review(data, changed_paths=["src/core.ts"])[0])
        data = self.valid()
        data["test_gaps"] = "none"
        self.assertFalse(validate_review(data, changed_paths=["src/core.ts"])[0])



    def test_requires_complete_changed_path_coverage_when_requested(self):
        data = self.valid()
        data["reviewed_paths"] = ["src/core.ts"]
        ok, message = validate_review(data, changed_paths=self.paths(), require_reviewed_paths=True)
        self.assertFalse(ok)
        self.assertIn("coverage", message)

    def test_accepts_exact_changed_path_coverage_when_requested(self):
        data = self.valid()
        data["reviewed_paths"] = self.paths()
        ok, _ = validate_review(data, changed_paths=self.paths(), require_reviewed_paths=True)
        self.assertTrue(ok)

if __name__ == "__main__":
    unittest.main()
