import tempfile
import unittest
from pathlib import Path

from dw_engine.mechanical_calculations import calculate_mechanical
from dw_engine.market_analysis import analyze_historical_prices
from dw_engine.runtime import Runtime, RuntimeConfig


class CapabilityExpansionRuntimeTests(unittest.TestCase):
    def test_mechanical_si_calculation_and_validation(self):
        result = calculate_mechanical("force", mass_kg=12, acceleration_m_s2=9.81)
        self.assertAlmostEqual(result["value"], 117.72)
        self.assertEqual(result["unit"], "N")
        with self.assertRaises(ValueError):
            calculate_mechanical("stress", force_n=10, area_m2=0)

    def test_historical_price_statistics_are_read_only(self):
        result = analyze_historical_prices(
            [{"close": 10}, {"close": 11}, {"close": 12}],
            window=2,
        )
        self.assertEqual(result["observations"], 3)
        self.assertAlmostEqual(result["simple_moving_average"], 11.5)
        self.assertFalse(result["trading"])
        self.assertFalse(result["investment_advice"])
        with self.assertRaises(ValueError):
            analyze_historical_prices([{"close": 0}, {"close": 1}], window=2)

    def test_both_capabilities_are_bound_through_unified_brain(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runtime = Runtime(RuntimeConfig(root, root / ".dw" / "memory.sqlite"))
            mechanical = runtime.brain.invoke(
                "mechanical_engineering", "calculate_mechanical",
                calculation="kinetic_energy", mass_kg=2, velocity_m_s=3,
            )
            self.assertTrue(mechanical.success, mechanical.reason)
            self.assertAlmostEqual(mechanical.output["value"], 9.0)
            market = runtime.brain.invoke(
                "historical_market_analysis", "analyze_historical_prices",
                rows=[{"close": 10}, {"close": 12}, {"close": 11}],
                window=2,
            )
            self.assertTrue(market.success, market.reason)
            self.assertEqual(market.output["observations"], 3)
            self.assertIn("mechanical_engineering", {x["name"] for x in runtime.brain.capabilities})
            self.assertIn("historical_market_analysis", {x["name"] for x in runtime.brain.capabilities})


if __name__ == "__main__":
    unittest.main()
