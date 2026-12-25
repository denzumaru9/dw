"""Tests for the expanded bilingual natural-language-to-IR grammar."""
import unittest
from dw_engine.native_engine import infer_python_ir, synthesize_python_function


class NativeNaturalLanguageIRTests(unittest.TestCase):
    def compile_and_call(self, request, args):
        ir = infer_python_ir(request)
        self.assertIsNotNone(ir, request)
        source = synthesize_python_function(ir)
        namespace = {}
        exec(compile(source, "<dw-native-test>", "exec"), {"__builtins__": {
            "max": max, "min": min, "abs": abs, "sum": sum, "len": len,
        }}, namespace)
        return namespace[ir["name"]](*args)

    def test_max_and_min_of_two_numbers_in_indonesian_and_english(self):
        self.assertEqual(self.compile_and_call(
            "Implement a Python function named max_of_two that returns the maximum of two numbers in src/math.py", (3, 9)
        ), 9)
        self.assertEqual(self.compile_and_call(
            "Buat fungsi bernama min_of_two untuk mengembalikan nilai terkecil dari dua angka pada src/math.py", (3, 9)
        ), 3)

    def test_absolute_value_and_list_operations(self):
        self.assertEqual(self.compile_and_call(
            "Implement a Python function named absolute_value that returns the absolute value of a number in src/math.py", (-7,)
        ), 7)
        self.assertEqual(self.compile_and_call(
            "Implement a Python function named sum_values that returns the sum of a list in src/math.py", ([1, 2, 3],)
        ), 6)
        self.assertEqual(self.compile_and_call(
            "Implement a Python function named count_items that returns the length of a list in src/math.py", ([1, 2, 3],)
        ), 3)

    def test_odd_number_predicate(self):
        self.assertTrue(self.compile_and_call(
            "Implement a Python function named is_odd that checks whether an integer is odd in src/math.py", (7,)
        ))
        self.assertFalse(self.compile_and_call(
            "Implement a Python function named is_odd that checks whether an integer is odd in src/math.py", (8,)
        ))


if __name__ == "__main__":
    unittest.main()
