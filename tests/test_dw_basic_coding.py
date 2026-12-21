"""Basic coding exercise executed by DW's registered-task Runtime worker."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

# Direct script execution puts tests/ rather than the repository root on sys.path.
REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from dw_engine.worker import run_registered_task


CALCULATOR_SOURCE = """from decimal import Decimal, ROUND_HALF_UP


def calculate_total(prices, discount_percent=0):
    values = [Decimal(str(price)) for price in prices]
    if any(price < 0 for price in values):
        raise ValueError("prices must not be negative")

    discount = Decimal(str(discount_percent))
    if discount < 0 or discount > 100:
        raise ValueError("discount_percent must be between 0 and 100")

    subtotal = sum(values, Decimal("0"))
    total = subtotal * (Decimal("1") - discount / Decimal("100"))
    return total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
"""

CALCULATOR_TESTS = """import unittest
from decimal import Decimal
from calculator import calculate_total


class CalculateTotalTests(unittest.TestCase):
    def test_sums_prices_without_discount(self):
        self.assertEqual(calculate_total([10, 20, 5]), Decimal("35.00"))

    def test_applies_percentage_discount(self):
        self.assertEqual(calculate_total([100], 10), Decimal("90.00"))

    def test_empty_cart_is_zero(self):
        self.assertEqual(calculate_total([]), Decimal("0.00"))

    def test_rejects_negative_price(self):
        with self.assertRaises(ValueError):
            calculate_total([10, -1])

    def test_rejects_discount_above_100_percent(self):
        with self.assertRaises(ValueError):
            calculate_total([10], 101)


if __name__ == "__main__":
    unittest.main()
"""


class BasicCodingExerciseTests(unittest.TestCase):
    def test_dw_creates_calculator_and_tests_then_executes_them(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "README.md").write_text("Disposable DW coding exercise\\n", encoding="utf-8")
            (root / "tests").mkdir()
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            subprocess.run(["git", "-C", str(root), "config", "user.email", "dw-test@example.invalid"], check=True)
            subprocess.run(["git", "-C", str(root), "config", "user.name", "DW Test"], check=True)
            subprocess.run(["git", "-C", str(root), "add", "README.md"], check=True)

            manifest = root / "tasks.json"
            tasks = [
                {
                    "id": "create-calculator-module",
                    "path": "calculator.py",
                    "before": "",
                    "after": CALCULATOR_SOURCE,
                    "expected_occurrences": 1,
                    "summary": "Create a Decimal-based cart total calculator with discount validation.",
                },
                {
                    "id": "create-calculator-unit-tests",
                    "path": "tests/test_calculator.py",
                    "before": "",
                    "after": CALCULATOR_TESTS,
                    "expected_occurrences": 1,
                    "summary": "Create unit tests for calculator totals, discounts, empty carts, and invalid inputs.",
                },
            ]
            manifest.write_text(json.dumps({"tasks": tasks}), encoding="utf-8")

            first = run_registered_task(root, manifest, "create-calculator-module")
            second = run_registered_task(root, manifest, "create-calculator-unit-tests")
            self.assertEqual(first["status"], "applied")
            self.assertEqual(second["status"], "applied")

            result = subprocess.run(
                [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", "test_calculator.py", "-v"],
                cwd=root, capture_output=True, text=True, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("Ran 5 tests", result.stderr)
            self.assertTrue((root / "calculator.py").is_file())
            self.assertTrue((root / "tests" / "test_calculator.py").is_file())


if __name__ == "__main__":
    unittest.main()
