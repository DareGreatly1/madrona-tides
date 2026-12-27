"""Coefficient checks against the owner's written examples."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import model


class FormulaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = model.load_config()

    def test_december_pressure_matches_the_writeup(self):
        # "a pressure of 977.31 ... will raise the ACTUAL tide level by 14.13 inches"
        inches = model.pressure_adjustment_inches(977.31, self.cfg)
        self.assertAlmostEqual(inches, 14.13, delta=0.01)

    def test_high_pressure_lowers_the_estimate(self):
        inches = model.pressure_adjustment_inches(1023.21, self.cfg)
        self.assertAlmostEqual(inches, -3.937, places=3)

    def test_due_west_wind_counts_in_full(self):
        westerly, inches = model.wind_adjustment_inches(48, 270, self.cfg)
        self.assertAlmostEqual(westerly, 48, places=5)
        self.assertAlmostEqual(inches, 19.2, places=5)

    def test_sse_wind_adds_nothing(self):
        westerly, inches = model.wind_adjustment_inches(30, 157.5, self.cfg)
        self.assertAlmostEqual(westerly, 0.0, places=5)
        self.assertEqual(inches, 0.0)

    def test_compass_round_trip(self):
        self.assertEqual(model.degrees_from_compass("W"), 270.0)
        self.assertEqual(model.degrees_from_compass("wnw"), 292.5)
        self.assertEqual(model.compass(model.degrees_from_compass("SSE")), "SSE")
        self.assertIsNone(model.degrees_from_compass("west"))
        self.assertIsNone(model.degrees_from_compass(""))

    def test_southwest_wind_is_partially_westerly(self):
        westerly, inches = model.wind_adjustment_inches(20, 225, self.cfg)
        self.assertAlmostEqual(westerly, 14.1421, places=3)
        self.assertAlmostEqual(inches, 5.6569, places=3)

    def test_november_river_term(self):
        above, inches = model.river_adjustment_inches(33.93, self.cfg)
        self.assertAlmostEqual(above, 13.93, places=2)
        self.assertAlmostEqual(inches, 16.716, places=3)

    def test_river_at_or_below_baseline_adds_nothing(self):
        above, inches = model.river_adjustment_inches(20, self.cfg)
        self.assertEqual((above, inches), (0.0, 0.0))
        above, inches = model.river_adjustment_inches(11.2, self.cfg)
        self.assertEqual(inches, 0.0)

    def test_piling_scale(self):
        self.assertAlmostEqual(self.cfg["pilings"]["feet_at_lowest_step"], 10.4)
        self.assertAlmostEqual(model.steps_showing(10.4, self.cfg), 10)
        self.assertAlmostEqual(model.steps_showing(11.4, self.cfg), 9)
        self.assertAlmostEqual(model.steps_showing(15.4, self.cfg), 5)
        self.assertAlmostEqual(model.height_from_steps(5, self.cfg), 15.4)
        self.assertAlmostEqual(model.height_from_steps(9, self.cfg), 11.4)
        self.assertAlmostEqual(model.steps_showing(10, self.cfg), 10.4)
        self.assertAlmostEqual(model.steps_showing(15, self.cfg), 5.4)
        self.assertAlmostEqual(self.cfg["flood"]["likely_flood_ft"], 14.0)
        self.assertAlmostEqual(self.cfg["flood"]["photographed_flood_ft"], 15.0)

    def test_berm_crest_is_configurable(self):
        self.assertAlmostEqual(model.berm_crest_ft(self.cfg), 15.55)

    def test_inches_below_berm_uses_the_predicted_high(self):
        # 15.55 ft crest minus the 14.58 ft Dec 26 estimate is about 12 in.
        inches = model.inches_below_berm(14.58, self.cfg)
        self.assertAlmostEqual(inches, 11.64, places=2)
        self.assertEqual(model.berm_phrase(inches), "12 in below berm")
        self.assertEqual(model.berm_phrase(model.inches_below_berm(15.55, self.cfg)), "0 in below berm (at berm)")
        self.assertEqual(model.berm_phrase(model.inches_below_berm(15.80, self.cfg)), "3 in above berm")
        result = model.apply_formula(11.50, 997.63, 48, 270, 33.93, self.cfg)
        self.assertAlmostEqual(result["inches_below_berm"], (15.55 - result["predicted_actual_ft"]) * 12.0)

    def test_november_owner_inputs_land_on_the_observed_height(self):
        result = model.apply_formula(11.50, 997.63, 48, 270, 33.93, self.cfg)
        self.assertAlmostEqual(result["predicted_actual_ft"], 15.00, delta=0.02)
        self.assertTrue(result["likely_flood"])

    def test_december_owner_inputs_are_short_of_15_feet(self):
        result = model.apply_formula(12.90, 977.31, 30, 157.5, 24.97, self.cfg)
        # Pressure and river explain about 1.68 ft; the photographed water was 15.0.
        self.assertAlmostEqual(result["predicted_actual_ft"], 14.58, delta=0.03)
        self.assertAlmostEqual(result["wind_adjust_in"], 0.0, places=5)
        self.assertTrue(result["likely_flood"])


if __name__ == "__main__":
    unittest.main()
