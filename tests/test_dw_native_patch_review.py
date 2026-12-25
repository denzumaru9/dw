"""Tests for composed review-only native patch reports."""
import hashlib
import unittest

from dw_engine.native_engine import NativeEngineeringDraft, prepare_native_engineering_draft
from dw_engine.native_patch import PatchProposalError
from dw_engine.native_patch_review import (
    prepare_native_patch_review,
    prepare_synthesis_patch_review,
)


class NativePatchReviewTests(unittest.TestCase):
    def test_composes_verified_diff_and_structural_impact(self):
        before = "def calculate(value):\n    return value + 1\n"
        after = "def calculate(value):\n    if value < 0:\n        raise ValueError('negative')\n    return value + 1\n"
        review = prepare_native_patch_review(
            "src/calculate.py", before, after,
            expected_base_sha256=hashlib.sha256(before.encode()).hexdigest(),
        )
        self.assertEqual(review.status, "ready_for_human_review")
        self.assertTrue(review.review_required)
        self.assertTrue(review.proposal.verified_in_memory)
        self.assertEqual(review.impact.risk_level, "medium")
        self.assertEqual(review.proposal.proposed_sha256, review.impact.proposed_sha256)

    def test_stale_base_is_rejected_before_review(self):
        before = "def f():\n    return 1\n"
        with self.assertRaisesRegex(PatchProposalError, "hash mismatch"):
            prepare_native_patch_review(
                "src/f.py", before + "# stale\n", before + "# proposed\n",
                expected_base_sha256=hashlib.sha256(before.encode()).hexdigest(),
            )

    def test_composed_review_does_not_apply_or_mutate_content(self):
        before = "def f():\n    return 1\n"
        after = "def f():\n    return 2\n"
        original_snapshot, proposed_snapshot = before, after
        prepare_native_patch_review(
            "src/f.py", before, after,
            expected_base_sha256=hashlib.sha256(before.encode()).hexdigest(),
        )
        self.assertEqual(before, original_snapshot)
        self.assertEqual(after, proposed_snapshot)

    def test_composition_rejects_non_python_targets(self):
        before = "a { color: red; }\n"
        with self.assertRaisesRegex(ValueError, "Python only"):
            prepare_native_patch_review(
                "assets/a.css", before, "a { color: blue; }\n",
                expected_base_sha256=hashlib.sha256(before.encode()).hexdigest(),
            )

    def test_native_synthesis_draft_flows_into_review_report(self):
        before = "# implementation pending\n"
        generated = "def add_numbers(a, b):\n    return a + b\n"
        draft = NativeEngineeringDraft(
            status="ready_for_review",
            task_spec={"target_paths": ["src/math_ops.py"]},
            plan_order=("knowledge", "synthesis", "review"),
            knowledge_context=None,
            target_path="src/math_ops.py",
            generated_source=generated,
            reason="bounded deterministic synthesis",
        )
        review = prepare_synthesis_patch_review(
            draft, before,
            expected_base_sha256=hashlib.sha256(before.encode()).hexdigest(),
        )
        self.assertEqual(review.status, "ready_for_human_review")
        self.assertEqual(review.proposal.target_path, draft.target_path)
        self.assertEqual(review.proposal.proposed_sha256,
                         hashlib.sha256(generated.encode()).hexdigest())

    def test_native_pipeline_output_connects_directly_to_patch_review(self):
        request = (
            "Implement a Python function named add_numbers that adds two numbers "
            "in src/math_ops.py"
        )
        draft = prepare_native_engineering_draft(request)
        self.assertEqual(draft.status, "ready_for_review")
        before = "# implementation pending\\n"
        review = prepare_synthesis_patch_review(
            draft, before,
            expected_base_sha256=hashlib.sha256(before.encode()).hexdigest(),
        )
        self.assertEqual(review.status, "ready_for_human_review")
        self.assertEqual(review.proposal.target_path, "src/math_ops.py")
        self.assertTrue(review.proposal.verified_in_memory)

    def test_non_ready_or_path_mismatched_draft_is_rejected(self):
        base = "# pending\n"
        digest = hashlib.sha256(base.encode()).hexdigest()
        blocked = NativeEngineeringDraft(
            "blocked", {"target_paths": ["src/f.py"]}, (), None,
            "src/f.py", None, "no write permission",
        )
        with self.assertRaisesRegex(ValueError, "only a ready"):
            prepare_synthesis_patch_review(blocked, base, expected_base_sha256=digest)
        mismatch = NativeEngineeringDraft(
            "ready_for_review", {"target_paths": ["src/other.py"]}, (), None,
            "src/f.py", "def f():\n    return 1\n", "test",
        )
        with self.assertRaisesRegex(ValueError, "does not match"):
            prepare_synthesis_patch_review(mismatch, base, expected_base_sha256=digest)


if __name__ == "__main__":
    unittest.main(verbosity=2)
