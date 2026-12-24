import unittest

from dw_engine.algorithm_verification import verify_algorithm


class AlgorithmVerificationTests(unittest.TestCase):
    def test_differential_sort_and_properties_pass(self):
        cases = (([3, 1, 2],), ([],), ([2, 2, -1],))
        result = verify_algorithm(
            lambda values: sorted(values),
            lambda values: sorted(values),
            cases,
            properties=(
                ("sorted", lambda args, out: out == sorted(out)),
                ("permutation", lambda args, out: sorted(out) == sorted(args[0])),
            ),
        )
        self.assertEqual("PASS", result["status"])
        self.assertEqual(3, result["checked_cases"])

    def test_detects_wrong_result(self):
        result = verify_algorithm(lambda value: value + 1, lambda value: value, ((3,),))
        self.assertEqual("FAIL", result["status"])
        self.assertEqual("DIFFERENTIAL_MISMATCH", result["failures"][0]["kind"])

    def test_detects_candidate_input_mutation(self):
        def candidate(values):
            values.sort()
            return values
        result = verify_algorithm(candidate, lambda values: sorted(values), (([2, 1],),))
        self.assertEqual("CANDIDATE_MUTATED_INPUT", result["failures"][0]["kind"])

    def test_candidate_exception_is_recorded(self):
        def candidate(_value):
            raise ValueError("bad input")
        result = verify_algorithm(candidate, lambda value: value, ((1,),))
        self.assertEqual("CANDIDATE_EXCEPTION", result["failures"][0]["kind"])
        self.assertEqual(0, result["checked_cases"])

    def test_property_failure_is_recorded(self):
        result = verify_algorithm(
            lambda value: value,
            lambda value: value,
            ((2,),),
            properties=(("must be odd", lambda _args, output: output % 2 == 1),),
        )
        self.assertEqual("PROPERTY_FAILED", result["failures"][0]["kind"])

    def test_case_budget_reports_incomplete_not_pass(self):
        result = verify_algorithm(lambda x: x, lambda x: x, tuple((i,) for i in range(5)), max_cases=2)
        self.assertEqual(2, result["checked_cases"])
        self.assertEqual(3, result["truncated_cases"])
        self.assertEqual("INCOMPLETE", result["status"])

    def test_failure_count_is_not_limited_by_detail_budget(self):
        result = verify_algorithm(
            lambda x: x + 1, lambda x: x, tuple((i,) for i in range(4)), max_failures=2
        )
        self.assertEqual(4, result["failure_count"])
        self.assertTrue(result["failures_truncated"])
        self.assertEqual(2, len(result["failures"]))

    def test_rejects_malformed_cases_and_limits(self):
        with self.assertRaises(TypeError):
            verify_algorithm(lambda x: x, lambda x: x, [1])
        with self.assertRaises(ValueError):
            verify_algorithm(lambda x: x, lambda x: x, ((1,),), max_cases=0)


if __name__ == "__main__":
    unittest.main()
