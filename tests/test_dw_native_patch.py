"""Safety and applicability tests for review-only DW native patch proposals."""
import hashlib
import unittest

from dw_engine.native_patch import (
    PatchProposalError,
    apply_unified_diff_in_memory,
    create_patch_proposal,
)


class PatchProposalTests(unittest.TestCase):
    def setUp(self):
        self.path = "src/solver.py"
        self.before = "def add(a, b):\n    return a + b\n"
        self.after = "def add(a, b):\n    if a is None or b is None:\n        raise ValueError('numbers required')\n    return a + b\n"
        self.base_hash = hashlib.sha256(self.before.encode("utf-8")).hexdigest()

    def test_generates_single_file_patch_and_verifies_exact_application(self):
        proposal = create_patch_proposal(
            self.path, self.before, self.after,
            expected_base_sha256=self.base_hash,
        )
        self.assertEqual(proposal.status, "ready_for_review")
        self.assertEqual(proposal.target_path, self.path)
        self.assertTrue(proposal.verified_in_memory)
        self.assertEqual(
            apply_unified_diff_in_memory(self.path, self.before, proposal.unified_diff),
            self.after,
        )
        self.assertIn("--- a/src/solver.py", proposal.unified_diff)
        self.assertIn("+++ b/src/solver.py", proposal.unified_diff)

    def test_stale_base_hash_is_rejected(self):
        with self.assertRaisesRegex(PatchProposalError, "hash mismatch"):
            create_patch_proposal(
                self.path, self.before + "# changed\n", self.after,
                expected_base_sha256=self.base_hash,
            )

    def test_path_traversal_absolute_and_windows_paths_are_rejected(self):
        for path in ("../secrets.py", "/tmp/solver.py", "C:\\private\\solver.py", "src/../secret.py", "src//solver.py"):
            with self.subTest(path=path), self.assertRaises(PatchProposalError):
                create_patch_proposal(
                    path, self.before, self.after,
                    expected_base_sha256=self.base_hash,
                )

    def test_python_syntax_is_checked_without_execution(self):
        with self.assertRaisesRegex(PatchProposalError, "invalid syntax"):
            create_patch_proposal(
                self.path, self.before, "def broken(:\n  pass\n",
                expected_base_sha256=self.base_hash,
            )

    def test_noop_proposals_are_rejected(self):
        with self.assertRaisesRegex(PatchProposalError, "no-op"):
            create_patch_proposal(
                self.path, self.before, self.before,
                expected_base_sha256=self.base_hash,
            )

    def test_patch_context_mismatch_is_rejected(self):
        proposal = create_patch_proposal(
            self.path, self.before, self.after,
            expected_base_sha256=self.base_hash,
        )
        with self.assertRaisesRegex(PatchProposalError, "context"):
            apply_unified_diff_in_memory(
                self.path, "def add(a, b):\n    return a - b\n",
                proposal.unified_diff,
            )

    def test_proposal_does_not_mutate_caller_content(self):
        before = self.before
        after = self.after
        create_patch_proposal(
            self.path, before, after, expected_base_sha256=self.base_hash,
        )
        self.assertEqual(before, "def add(a, b):\n    return a + b\n")
        self.assertEqual(after, self.after)

    def test_non_python_patch_is_verified_without_claiming_language_validation(self):
        original = "body { color: red; }\n"
        updated = "body { color: blue; }\n"
        proposal = create_patch_proposal(
            "assets/site.css", original, updated,
            expected_base_sha256=hashlib.sha256(original.encode()).hexdigest(),
        )
        self.assertTrue(proposal.verified_in_memory)
        self.assertEqual(
            apply_unified_diff_in_memory("assets/site.css", original, proposal.unified_diff),
            updated,
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
