"""Bounded input contracts for DW-native structured and text analysis."""
import unittest

from dw_engine.problem_analysis import (
    ProblemRequirement, analyze_problem, analyze_problem_text,
)


class ProblemAnalysisBoundsTests(unittest.TestCase):
    def test_rejects_non_requirement_items(self):
        with self.assertRaises(ValueError):
            analyze_problem([{"id": "a", "title": "A"}])

    def test_rejects_more_than_two_hundred_statements(self):
        requirements = [ProblemRequirement("build", "Build")]
        with self.assertRaises(ValueError):
            analyze_problem_text(requirements, ["ambiguous"] * 201)

    def test_rejects_oversized_statement(self):
        requirements = [ProblemRequirement("build", "Build")]
        with self.assertRaises(ValueError):
            analyze_problem_text(requirements, ["x" * 2001])

    def test_keeps_ambiguous_bounded_statement_unparsed(self):
        requirements = [
            ProblemRequirement("build", "Build"),
            ProblemRequirement("test", "Test"),
        ]
        result = analyze_problem_text(requirements, ["The build and test may be related."])
        self.assertEqual(result.parsed_statements, ())
        self.assertEqual(result.unparsed_statements, ("The build and test may be related.",))


if __name__ == "__main__":
    unittest.main(verbosity=2)
