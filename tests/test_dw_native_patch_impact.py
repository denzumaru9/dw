"""Tests for review-only native Python patch impact analysis."""
import hashlib
import unittest

from dw_engine.native_patch import PatchProposalError
from dw_engine.native_patch_impact import analyze_python_patch_impact


class PatchImpactTests(unittest.TestCase):
    def setUp(self):
        self.path = "src/solver.py"
        self.before = "import math\n\ndef solve(value):\n    return math.sqrt(value)\n"
        self.base_hash = hashlib.sha256(self.before.encode("utf-8")).hexdigest()

    def analyze(self, after):
        return analyze_python_patch_impact(
            self.path, self.before, after, expected_base_sha256=self.base_hash,
        )

    def test_detects_modified_symbol_and_import_addition(self):
        report = self.analyze(
            "import math\nimport statistics\n\ndef solve(value):\n"
            "    return statistics.mean([math.sqrt(value)])\n"
        )
        self.assertEqual(report.status, "analyzed")
        self.assertEqual(report.risk_level, "medium")
        self.assertIn(("solve", "function", "modified"),
                      [(x.name, x.kind, x.change) for x in report.symbols])
        self.assertEqual(report.imports_added, ("statistics",))

    def test_removed_public_symbol_is_high_risk(self):
        report = self.analyze("import math\n")
        self.assertEqual(report.risk_level, "high")
        self.assertIn("top_level_symbol_removed", report.risk_reasons)

    def test_added_module_level_executable_statement_is_high_risk(self):
        report = self.analyze(self.before + "\nprint('loaded')\n")
        self.assertEqual(report.risk_level, "high")
        self.assertIn("additional_module_level_executable_statements", report.risk_reasons)

    def test_docstring_only_change_is_low_risk(self):
        report = self.analyze(
            '"""Updated module documentation."""\n\nimport math\n\n'
            "def solve(value):\n    return math.sqrt(value)\n"
        )
        self.assertEqual(report.risk_level, "low")
        self.assertEqual(report.symbols, ())

    def test_stale_hash_is_rejected(self):
        with self.assertRaisesRegex(PatchProposalError, "hash mismatch"):
            analyze_python_patch_impact(
                self.path, self.before + "# newer\n", self.before + "# changed\n",
                expected_base_sha256=self.base_hash,
            )

    def test_invalid_python_is_rejected(self):
        with self.assertRaisesRegex(PatchProposalError, "syntax"):
            self.analyze("def broken(:\n    pass\n")

    def test_non_python_and_unsafe_paths_are_rejected(self):
        with self.assertRaises(PatchProposalError):
            analyze_python_patch_impact(
                "../solver.py", self.before, self.before + "# changed\n",
                expected_base_sha256=self.base_hash,
            )
        with self.assertRaises(PatchProposalError):
            analyze_python_patch_impact(
                "src/solver.js", self.before, self.before + "# changed\n",
                expected_base_sha256=self.base_hash,
            )

    def test_analysis_does_not_mutate_inputs_or_execute_source(self):
        after = self.before + "\nraise RuntimeError('must not execute')\n"
        before_snapshot, after_snapshot = self.before, after
        report = self.analyze(after)
        self.assertEqual(self.before, before_snapshot)
        self.assertEqual(after, after_snapshot)
        self.assertEqual(report.risk_level, "high")


if __name__ == "__main__":
    unittest.main(verbosity=2)
