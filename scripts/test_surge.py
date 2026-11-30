"""Residual, inverse barometer, blend, and a failed gauge."""

from __future__ import annotations

import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import fetchers
import model


UTC = timezone.utc


class ResidualTests(unittest.TestCase):
    def test_latest_hour_ignores_older_readings(self):
        end = datetime(2026, 11, 30, 18, 30, tzinfo=UTC)
        older = end - timedelta(hours=2)
        observed = {older: 14.0, end: 12.0, end - timedelta(minutes=30): 12.2}
        predicted = {older: 10.0, end: 10.0, end - timedelta(minutes=30): 10.0}
        summary = fetchers.latest_hour_residual(observed, predicted)
        self.assertEqual(summary["samples"], 2)
        self.assertAlmostEqual(summary["residual_ft"], 2.1)
        self.assertEqual(summary["time"], end)

    def test_no_overlap_has_no_residual(self):
        moment = datetime(2026, 11, 30, 18, 0, tzinfo=UTC)
        self.assertIsNone(fetchers.latest_hour_residual({moment: 1.0}, {}))

    def test_non_ib_removes_the_inverse_barometer(self):
        # 990.13 mb is 0.757 ft of inverse barometer at 0.0328 ft per mb.
        ib = model.inverse_barometer_ft(990.13, 1013.21, 0.0328)
        self.assertAlmostEqual(ib, 0.757, delta=0.001)
        self.assertAlmostEqual(1.842 - ib, 1.085, delta=0.001)

    def test_blend_is_linear_over_24_hours(self):
        start = datetime(2026, 11, 30, 18, 30, tzinfo=UTC)
        self.assertAlmostEqual(model.blend_surge(start, start, 1.08, 0.40, 24), 1.08)
        halfway = start + timedelta(hours=12)
        self.assertAlmostEqual(model.blend_surge(halfway, start, 1.08, 0.40, 24), 0.74)
        later = start + timedelta(hours=24)
        self.assertAlmostEqual(model.blend_surge(later, start, 1.08, 0.40, 24), 0.40)
        earlier = start - timedelta(hours=1)
        self.assertAlmostEqual(model.blend_surge(earlier, start, 1.08, 0.40, 24), 1.08)

    def test_missing_observation_uses_the_forecast(self):
        when = datetime(2026, 11, 30, 20, 0, tzinfo=UTC)
        self.assertEqual(model.blend_surge(when, None, None, 0.55, 24), 0.55)
        self.assertEqual(model.blend_surge(when, None, None, None, 24), 0.0)

    def test_second_station_is_used_when_the_first_has_no_hour(self):
        moment = datetime(2026, 11, 30, 18, 30, tzinfo=UTC)

        def fake(station, product, begin, end, datum=None, units="english", interval=None):
            if station == "9447130":
                return {}
            if product == "water_level":
                return {moment: 12.0, moment - timedelta(minutes=30): 12.4}
            if product == "predictions":
                return {moment: 10.0, moment - timedelta(minutes=30): 10.2}
            if product == "air_pressure":
                return {moment: 1000.0, moment - timedelta(minutes=30): 1000.0}
            return {}

        original = fetchers.fetch_coops_series
        fetchers.fetch_coops_series = fake
        try:
            summary = fetchers.fetch_live_residual(
                ["9447130", "9444900"],
                datetime(2026, 11, 30, 18, 40, tzinfo=UTC),
                3,
            )
        finally:
            fetchers.fetch_coops_series = original
        self.assertEqual(summary["station"], "9444900")
        self.assertAlmostEqual(summary["residual_ft"], 2.1)
        self.assertAlmostEqual(summary["pressure_mb"], 1000.0)

    def test_nov30_high_would_have_been_about_14_point_25(self):
        # Published model without surge: 13.1649 ft at 10:27 AM PST.
        # Seattle hour ending 18:30 UTC: residual 1.842 ft, gauge 990.13 mb.
        ib = model.inverse_barometer_ft(990.13)
        non_ib = 1.842 - ib
        high = datetime(2026, 11, 30, 18, 27, tzinfo=UTC)
        residual_time = datetime(2026, 11, 30, 18, 30, tzinfo=UTC)
        surge = model.blend_surge(high, residual_time, non_ib, 0.8, 24)
        self.assertAlmostEqual(13.1649 + surge, 14.25, delta=0.01)


if __name__ == "__main__":
    unittest.main()
