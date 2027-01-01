import unittest

from dw_engine.intent import classify_task_intent


class SemanticRequestUnderstandingTests(unittest.TestCase):
    def test_classifies_explicit_implementation_without_granting_authority(self):
        result = classify_task_intent("Tolong implementasikan validasi pada scripts/check.py")
        self.assertEqual(result["intent"], "code")
        self.assertEqual(result["entities"][0], {"type": "path", "value": "scripts/check.py"})
        self.assertFalse(result["needs_clarification"])
        self.assertIn("confidence", result)

    def test_classifies_research_and_repository_analysis_separately(self):
        research = classify_task_intent("Tolong riset sumber terbaru tentang Python")
        repository = classify_task_intent("Audit repository untuk masalah dependency")
        self.assertEqual(research["intent"], "research")
        self.assertEqual(repository["intent"], "repository_analysis")
        self.assertIn({"type": "domain", "value": "repository"}, repository["entities"])

    def test_extracts_references_and_constraints(self):
        result = classify_task_intent("Tolong perbaiki ini, tetapi jangan mengubah konfigurasi dan gunakan file sebelumnya")
        self.assertEqual(result["intent"], "code")
        self.assertTrue(result["references"])
        self.assertIn("jangan", [item.casefold() for item in result["constraints"]])

    def test_marks_unresolved_request_as_ambiguous(self):
        result = classify_task_intent("scripts/check.py")
        self.assertEqual(result["intent"], "ambiguous")
        self.assertTrue(result["needs_clarification"])

    def test_empty_request_is_ambiguous(self):
        result = classify_task_intent("   ")
        self.assertEqual(result["intent"], "ambiguous")
        self.assertTrue(result["needs_clarification"])
        self.assertEqual(result["confidence"], 0.0)

    def test_user_correction_is_classified_as_clarification(self):
        result = classify_task_intent("Maksud saya, jelaskan fungsi modul ini")
        self.assertEqual(result["intent"], "clarification")


if __name__ == "__main__":
    unittest.main()
