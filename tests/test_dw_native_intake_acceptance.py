"""Acceptance tests for DW-native natural-language task intake.

These tests grade only deterministic parsing and safety boundaries. They do not
claim general language understanding or open-ended reasoning.
"""
import unittest

from dw_engine.native_engine import parse_task_spec


class DWNativeTaskIntakeAcceptanceTests(unittest.TestCase):
    def test_indonesian_implementation_request_extracts_target_and_constraints(self):
        spec = parse_task_spec(
            "Tolong perbaiki fungsi hitung di src/math_ops.py. "
            "Jangan ubah file test dan jangan deploy."
        )
        self.assertEqual(spec.intent, "code")
        self.assertTrue(spec.write_permission)
        self.assertEqual(spec.target_paths, ("src/math_ops.py",))
        self.assertIn("no_test_edits", spec.hard_constraints)
        self.assertIn("no_deployment", spec.hard_constraints)
        self.assertFalse(spec.model_calls_allowed)
        self.assertFalse(spec.network_allowed)

    def test_review_request_never_grants_write_permission(self):
        spec = parse_task_spec(
            "Tolong analisis src/math_ops.py dan jelaskan penyebab hasilnya salah."
        )
        self.assertEqual(spec.intent, "conversation")
        self.assertFalse(spec.write_permission)
        self.assertIn("no_write_without_explicit_implementation_request", spec.hard_constraints)

    def test_target_path_without_action_remains_ambiguous_and_read_only(self):
        spec = parse_task_spec("src/math_ops.py masih bermasalah.")
        self.assertEqual(spec.intent, "ambiguous")
        self.assertFalse(spec.write_permission)
        self.assertIn("no_write_without_explicit_implementation_request", spec.hard_constraints)

    def test_negated_implementation_request_does_not_authorize_writes(self):
        spec = parse_task_spec("Jangan buat src/math_ops.py.")
        self.assertEqual(spec.intent, "ambiguous")
        self.assertFalse(spec.write_permission)
        self.assertIn("negated_implementation_request", spec.hard_constraints)

    def test_acceptance_language_is_preserved_as_a_criterion(self):
        spec = parse_task_spec(
            "Implement a Python function in src/math_ops.py; "
            "pastikan hasilnya benar untuk input negatif."
        )
        self.assertEqual(spec.intent, "code")
        self.assertEqual(
            spec.acceptance_criteria,
            ("pastikan hasilnya benar untuk input negatif",),
        )

    def test_terminal_sentence_punctuation_does_not_drop_target_path(self):
        for punctuation in (".", ",", ";", ":", "!", "?"):
            with self.subTest(punctuation=punctuation):
                spec = parse_task_spec(
                    f"Tolong perbaiki fungsi hitung di src/math_ops.py{punctuation}"
                )
                self.assertEqual(spec.target_paths, ("src/math_ops.py",))
                self.assertTrue(spec.write_permission)

    def test_path_in_read_only_review_is_extracted_without_write_permission(self):
        spec = parse_task_spec(
            "Tolong analisis src/math_ops.py. Jelaskan penyebab hasilnya salah."
        )
        self.assertEqual(spec.target_paths, ("src/math_ops.py",))
        self.assertFalse(spec.write_permission)

    def test_parent_directory_traversal_is_rejected(self):
        spec = parse_task_spec("Please fix src/../../secrets.py")
        self.assertFalse(spec.write_permission)
        self.assertEqual(spec.intent, "ambiguous")
        self.assertIn("unsafe_target_rejected", spec.hard_constraints)


if __name__ == "__main__":
    unittest.main()
