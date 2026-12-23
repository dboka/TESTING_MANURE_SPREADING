"""Check mixed one-hour and three-hour precipitation interval arithmetic."""

import unittest

import numpy as np
import pandas as pd

from update_precipitation import PERIODS, totals, hourly_forecast


class PrecipitationTotalsTest(unittest.TestCase):
    def test_hourly_slider_retains_exact_samples_and_excludes_three_hour_tail(self):
        origin = pd.Timestamp("2026-12-23T00:00:00Z")
        offsets = list(range(61)) + list(range(63, 181, 3))
        hours = pd.DatetimeIndex([origin + pd.Timedelta(hours=value) for value in offsets])
        values = np.ones((2, len(hours)))
        values[1, 3] = 2.4
        kept, tenths = hourly_forecast(hours, values)
        self.assertEqual(len(kept), 61)
        self.assertEqual(tenths.shape, (2, 61))
        self.assertEqual(tenths[1, 3], 24)
        self.assertEqual(kept[3], origin + pd.Timedelta(hours=3))

    def test_partial_three_hour_interval_is_prorated(self):
        origin = pd.Timestamp("2026-01-01T00:00:00Z")
        offsets = list(range(61)) + list(range(63, 181, 3))
        hours = pd.DatetimeIndex([origin + pd.Timedelta(hours=value) for value in offsets])
        values = np.ones((2, len(hours)))
        values[1, offsets.index(75)] = 2
        result = totals(hours, values, origin + pd.Timedelta(hours=2))
        self.assertEqual(result[0].tolist(), [period * 10 for period in PERIODS])
        self.assertEqual(result[1].tolist(), [240, 480, 740, 1230])

    def test_incomplete_coverage_is_rejected(self):
        origin = pd.Timestamp("2026-01-01T00:00:00Z")
        hours = pd.date_range(origin, periods=100, freq="h")
        with self.assertRaisesRegex(ValueError, "Incomplete 120 h"):
            totals(hours, np.ones((1, len(hours))), origin)


if __name__ == "__main__":
    unittest.main()
