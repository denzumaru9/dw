"""The fixture that Kotlin's BrainTextRelations test consumes must match Python."""
import pathlib
import unittest

from dw_engine.problem_analysis import ProblemRequirement, analyze_problem_text

ROOT = pathlib.Path(__file__).resolve().parents[1]
TITLES = (("design", "Design"), ("build", "Build API"), ("test", "Test"), ("release", "Release"),
          ("offline-mode", "Offline mode"), ("cloud", "Cloud sync"))


class TextRelationFixtureTests(unittest.TestCase):
    def test_fixture_matches_python_reference(self):
        requirements = [ProblemRequirement(i, t) for i, t in TITLES]
        lines = (ROOT / "android/app/src/test/resources/text_relations.tsv").read_text(encoding="utf-8").splitlines()
        for line in lines:
            statement, expected = line.split("\t")
            found = analyze_problem_text(requirements, [statement]).extracted_relations
            self.assertEqual(expected, ";".join(f"{k}:{a}:{b}" for k, a, b in found), statement)


if __name__ == "__main__":
    unittest.main()
