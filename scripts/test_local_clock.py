"""Verify local clock snapshots without accessing CLIDATA."""
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from update_local_hourly import clock_slots, archive_clock

RIGA = ZoneInfo("Europe/Riga")


class LocalClockTest(unittest.TestCase):
    def test_four_exact_hours_across_summer_time(self):
        for day in [(2026, 3, 29), (2026, 10, 25)]:
            start = datetime(*day, 0, 0, tzinfo=RIGA).astimezone(timezone.utc)
            stop = datetime(*day, 23, 59, tzinfo=RIGA).astimezone(timezone.utc)
            result = list(clock_slots(start, stop))
            self.assertEqual([at.astimezone(RIGA).hour for at in result], [0, 6, 12, 18])
            self.assertTrue(all(at.minute == 0 for at in result))

    def test_snapshot_requires_the_actual_hour_and_preserves_existing_state(self):
        at = datetime(2026, 12, 23, 4, tzinfo=timezone.utc)
        metadata = {"data_time_utc": "2026-12-23T04:00:00Z", "metrics_sha256": "test"}
        index = {"entries": {}}
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary)
            archive_clock(output, metadata, b"first", at, index)
            entry = next(iter(index["entries"].values()))
            self.assertEqual(entry["slot_local"], "2026-12-23T06:00:00+02:00")
            archive_clock(output, metadata, b"second", at, index)
            self.assertEqual((output / entry["path"] / "metrics.bin.gz").read_bytes(), b"first")
            self.assertEqual(json.loads((output / "index.json").read_bytes())["entries"], index["entries"])
            with self.assertRaisesRegex(ValueError, "exact hour"):
                archive_clock(output, {**metadata, "data_time_utc": "2026-12-23T03:00:00Z"}, b"", at, index)


if __name__ == "__main__":
    unittest.main()
