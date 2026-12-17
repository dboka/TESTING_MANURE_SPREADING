"""Statistical and compact archive contracts, including calendar boundaries."""
import gzip
import tempfile
import unittest
from datetime import date
from pathlib import Path

import numpy as np
from ssm_archive import calendar_day, export_months, export_overpasses, pools, statistics


class SSMTests(unittest.TestCase):
    def test_selected_footprints_preserve_gaps_and_empty_products(self):
        days = ["2026-12-02", "2026-12-03", "2026-12-04", "2026-12-05"]
        values = np.array([[200, 0, 255, 255], [100, 255, 80, 255]], dtype="u1")
        sources = [{"date": day, "Id": day, "Name": "source-"+day} for day in days]
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            entries = export_overpasses(out, values, days, sources)
            self.assertEqual([p["date"] for p in entries], days[1:])
            self.assertEqual([p["cell_count"] for p in entries], [1, 1, 0])
            self.assertEqual(list(gzip.decompress((out / entries[0]["path"]).read_bytes())), [0, 255])
            self.assertEqual(list(gzip.decompress((out / entries[1]["path"]).read_bytes())), [255, 80])
            # A later operational year retains the already archived December passes.
            self.assertEqual(export_overpasses(out, values[:, :1], ["2027-01-01"], [], entries), entries)

    def test_linear_quantiles_match_numpy_with_missing_samples(self):
        rng = np.random.default_rng(42)
        values = rng.integers(0, 256, (200, 17), dtype="u1")
        years = np.repeat(np.arange(2016, 2026), 20)
        q, _, _ = statistics(values, years)
        expected = np.rint(np.nanpercentile(np.where(values <= 200, values, np.nan), [10, 25, 50, 75, 90], axis=0)).astype("u1")
        np.testing.assert_array_equal(q, expected)

    def test_calendar_leap_and_year_wrap(self):
        self.assertEqual(calendar_day(date(2024, 3, 1)), calendar_day(date(2025, 3, 1)))
        self.assertEqual(calendar_day(date(2024, 2, 29)), 59)
        p = pools(["2016-12-31", "2025-01-01", "2016-06-15"])
        self.assertEqual(p[0].tolist(), [0, 1])
        self.assertEqual(p[365].tolist(), [0, 1])

    def test_masks_zero_and_year_coverage(self):
        years = np.repeat(np.arange(2016, 2026), 4)
        data = np.tile(np.array([[0, 241, 100]], dtype="u1"), (40, 1))
        data[:24, 2] = 255
        q, n, ny = statistics(data, years)
        self.assertEqual(q[:, 0].tolist(), [0] * 5)
        self.assertEqual(n.tolist(), [40, 0, 16])
        self.assertEqual(ny.tolist(), [10, 0, 4])
        self.assertTrue((q[:, 1:] == 255).all())

    def test_quantiles_and_month_binary_order(self):
        q, n, ny = statistics(np.arange(100, dtype="u1").reshape(50, 2), np.repeat(np.arange(2016, 2026), 5))
        self.assertTrue(np.all(q[0] <= q[1]))
        self.assertTrue(np.all(q[1] <= q[2]))
        with tempfile.TemporaryDirectory() as tmp:
            a = np.array([[0, 200, 255], [3, 241, 17]], dtype="u1")
            entries = export_months(Path(tmp), a, ["2026-01-30", "2026-01-31", "2026-02-01"], [1, 0], "test")
            self.assertEqual(len(entries), 2)
            self.assertEqual(list(gzip.decompress((Path(tmp) / entries[0]["path"]).read_bytes())), [3, 241, 0, 200])
            self.assertEqual(list(gzip.decompress((Path(tmp) / entries[1]["path"]).read_bytes())), [17, 255])


if __name__ == "__main__":
    unittest.main()
