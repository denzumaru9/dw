"""Acceptance tests for conservative DW-native natural-language problem analysis."""

import unittest

from dw_engine.planning import PlanningError
from dw_engine.problem_analysis import ProblemRequirement, analyze_problem_text


class DWNativeTextProblemAnalysisTests(unittest.TestCase):
    def requirements(self):
        return [
            ProblemRequirement(id="build", title="Build"),
            ProblemRequirement(id="test", title="Test"),
            ProblemRequirement(id="deploy", title="Deploy"),
            ProblemRequirement(id="offline", title="Offline mode"),
            ProblemRequirement(id="cloud", title="Cloud-only mode"),
        ]

    def test_extracts_indonesian_and_english_dependencies(self):
        result = analyze_problem_text(
            self.requirements(),
            ["test bergantung pada build", "deploy depends on test"],
        )
        order = result.analysis.ordered_task_ids
        self.assertLess(order.index("build"), order.index("test"))
        self.assertLess(order.index("test"), order.index("deploy"))
        self.assertEqual(len(result.parsed_statements), 2)
        self.assertEqual(result.unparsed_statements, ())
        self.assertEqual(
            set(result.extracted_relations),
            {("depends", "deploy", "test"), ("depends", "test", "build")},
        )

    def test_before_relation_is_reversed_into_prerequisite_edge(self):
        result = analyze_problem_text(
            self.requirements(),
            ["build must happen before test"],
        )
        self.assertIn(("depends", "test", "build"), result.extracted_relations)
        self.assertLess(
            result.analysis.ordered_task_ids.index("build"),
            result.analysis.ordered_task_ids.index("test"),
        )

    def test_explicit_text_conflict_blocks_readiness(self):
        result = analyze_problem_text(
            self.requirements(),
            ["offline bertentangan dengan cloud"],
        )
        self.assertFalse(result.analysis.ready)
        self.assertEqual(len(result.analysis.conflicts), 1)
        self.assertEqual(result.analysis.conflicts[0].left, "cloud")
        self.assertEqual(result.analysis.conflicts[0].right, "offline")

    def test_unknown_task_reference_is_not_guessed(self):
        result = analyze_problem_text(
            self.requirements(),
            ["deploy depends on unknown_task"],
        )
        self.assertEqual(result.extracted_relations, ())
        self.assertEqual(result.unparsed_statements, ("deploy depends on unknown_task",))
        self.assertTrue(result.analysis.ready)

    def test_implicit_statement_is_preserved_as_unparsed(self):
        statement = "build and test are important"
        result = analyze_problem_text(self.requirements(), [statement])
        self.assertEqual(result.parsed_statements, ())
        self.assertEqual(result.unparsed_statements, (statement,))

    def test_statement_with_multiple_relations_is_not_partially_guessed(self):
        statement = "build must happen before test and deploy depends on test"
        result = analyze_problem_text(self.requirements(), [statement])
        self.assertEqual(result.extracted_relations, ())
        self.assertEqual(result.unparsed_statements, (statement,))

    def test_text_extracted_cycle_fails_closed(self):
        with self.assertRaises(PlanningError):
            analyze_problem_text(
                self.requirements(),
                ["build depends on test", "test depends on build"],
            )

    def test_invalid_empty_statement_is_rejected(self):
        with self.assertRaises(ValueError):
            analyze_problem_text(self.requirements(), ["  "])


if __name__ == "__main__":
    unittest.main()
