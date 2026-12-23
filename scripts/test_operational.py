"""Exercise slot timing, conservative risk, immutable storage and retry behavior."""

import gzip
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

import operational as op
from slot_gate import should_run


RIGA = ZoneInfo("Europe/Riga")


class OperationalTest(unittest.TestCase):
    def test_backup_slot_gate_recovers_delayed_missing_or_failed_slots(self):
        now = datetime(2026, 12, 16, 12, 50, tzinfo=RIGA).astimezone(timezone.utc)
        self.assertTrue(should_run(now, "schedule", {})[0])
        status = {"slot_local": "2026-12-16T12:35+02:00",
                  "validated_at_utc": "2026-12-16T10:40:00Z",
                  "datasets": {name: {"ok": True, "fresh": True} for name in
                               ("snow", "precipitation", "hsaf_h28", "ifs", "thermal")}}
        self.assertFalse(should_run(now, "schedule", status)[0])
        status["datasets"]["ifs"]["ok"] = False
        self.assertTrue(should_run(now, "schedule", status)[0])
        off_season = datetime(2026, 7, 16, 11, 50, tzinfo=RIGA).astimezone(timezone.utc)
        self.assertTrue(should_run(off_season, "schedule", {})[0])
        self.assertTrue(should_run(off_season, "workflow_dispatch", {})[0])

    def test_workstation_requests_publication_with_retry(self):
        from types import SimpleNamespace
        import publish_thermal_local as publisher
        with patch.object(publisher, "git", return_value=b"password=test-token\n"), \
             patch.object(publisher, "datetime") as clock, \
             patch.object(publisher.requests, "post") as post, \
             patch.object(publisher.time, "sleep"):
            clock.now.return_value = datetime(2026, 12, 17, 8, 40, tzinfo=RIGA)
            post.side_effect = [SimpleNamespace(status_code=503), SimpleNamespace(status_code=204)]
            publisher.dispatch_publication()
            self.assertEqual(post.call_count, 2)
            self.assertEqual(post.call_args.kwargs["json"], {"ref": "main"})

    def test_four_riga_slots_across_daylight_saving_changes(self):
        spring = datetime(2026, 3, 29, 0, 35, tzinfo=RIGA)
        autumn = datetime(2026, 10, 25, 0, 35, tzinfo=RIGA)
        self.assertEqual((op.next_slot(spring).astimezone(timezone.utc) -
                          spring.astimezone(timezone.utc)).total_seconds(), 5 * 3600)
        self.assertEqual((op.next_slot(autumn).astimezone(timezone.utc) -
                          autumn.astimezone(timezone.utc)).total_seconds(), 7 * 3600)
        self.assertEqual(op.slot_for(datetime(2026, 12, 16, 5, 0, tzinfo=timezone.utc)).hour, 6)
        self.assertEqual(op.next_slot(datetime(2026, 12, 16, 18, 35, tzinfo=RIGA)).hour, 0)

    def test_missing_observations_never_become_clear(self):
        now = datetime(2026, 12, 16, 7, 0, tzinfo=timezone.utc)
        products = {
            "snow": {"hours": ["2026-12-16T07:00:00Z"],
                     "source_updated_at_utc": "2026-12-16T06:00:00Z",
                     "points": [[0, 0, [-1]], [0, 0, [0]], [0, 0, [30]]]},
            "frost": {"cell_ids": [1, 2, 3], "values_milli": [1000, -1000, 1000],
                      "data_time_utc": "2026-12-16T06:00:00Z", "stale_after_hours": 72},
            "config": {"warning_threshold_cm": 2, "stale_after_hours": 24},
            "geometry": {"cells": [[1, 0], [2, 1], [3, 2]]},
        }
        bins, hour, counts = op.risk_bins(products, now)
        self.assertEqual(list(bins), [4, 1, 1])
        self.assertEqual(hour, "2026-12-16T07:00:00Z")
        self.assertEqual(counts["insufficient"], 1)
        products["frost"]["data_time_utc"] = "2026-12-12T06:00:00Z"
        bins, _, _ = op.risk_bins(products, now)
        self.assertEqual(list(bins), [4, 4, 1])

    def test_snow_and_frost_can_be_clear_without_moisture(self):
        now = datetime(2026, 12, 16, 7, 0, tzinfo=timezone.utc)
        products = {
            "snow": {"hours": ["2026-12-16T07:00:00Z"],
                     "source_updated_at_utc": "2026-12-16T06:00:00Z", "points": [[0, 0, [0]]]},
            "frost": {"cell_ids": [1], "values_milli": [1000],
                      "data_time_utc": "2026-12-16T06:00:00Z", "stale_after_hours": 72},
            "config": {"warning_threshold_cm": 2, "stale_after_hours": 24},
            "geometry": {"cells": [[1, 0]]},
        }
        bins, _, counts = op.risk_bins(products, now)
        self.assertEqual(list(bins), [3])
        self.assertEqual(counts["clear"], 1)
        products["snow"]["points"][0][2] = [-1]
        bins, _, _ = op.risk_bins(products, now)
        self.assertEqual(list(bins), [4])
        products["snow"]["points"][0][2] = [0]
        products["frost"]["cell_ids"] = []
        bins, _, _ = op.risk_bins(products, now)
        self.assertEqual(list(bins), [4], "Missing soil cell must not be interpreted as clear")

    def test_thermal_categories_with_moisture_excluded(self):
        import base64
        now = datetime(2026, 12, 16, 7, 0, tzinfo=timezone.utc)
        products = {
            "snow": {"hours": ["2026-12-16T07:00:00Z"],
                     "source_updated_at_utc": "2026-12-16T06:00:00Z", "points": [[0, 0, [0]]]},
            "frost": {"cell_ids": [], "values_milli": [],
                      "data_time_utc": "2026-12-16T06:00:00Z", "stale_after_hours": 72},
            "thermal": {"data_time_utc": "2026-12-16T06:00:00Z", "stale_after_hours": 9,
                        "classes": base64.b64encode(bytes([1, 2, 3, 4, 5, 6] * 2)).decode()},
            "config": {"warning_threshold_cm": 2, "stale_after_hours": 24},
            "geometry": {"cells": [[i, 0] for i in range(6)]},
        }
        bins, _, counts = op.risk_bins(products, now)
        self.assertEqual(list(bins), [3, 2, 1, 2, 4, 4])
        self.assertEqual(counts, {"clear": 1, "warning": 2, "restriction": 1, "insufficient": 2})
        products["thermal"]["data_time_utc"] = "2026-12-15T00:00:00Z"
        bins, _, _ = op.risk_bins(products, now)
        self.assertEqual(list(bins), [4] * 6)

    def test_object_deduplication_and_gzip_integrity(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(op, "OPERATIONAL", Path(folder)):
            first = op.store_object("snow", b'{"valid":true}')
            second = op.store_object("snow", b'{"valid":true}')
            self.assertEqual(first, second)
            self.assertEqual(len(list(Path(folder).rglob("*.gz"))), 1)
            self.assertEqual(gzip.decompress((Path(folder) / first["path"]).read_bytes()), b'{"valid":true}')

    def test_slot_manifest_is_not_rewritten_on_retry(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in ("snow", "precipitation", "ifs", "frost", "hsaf_h28"):
                path = root / f"{name}.json"
                path.write_text(json.dumps({"name": name}), encoding="utf-8")
            for name, relative in (("stations", "frost/stations.json"),
                                   ("config", "snow/config.json"), ("grid", "ifs/grid.json")):
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps({"name": name}), encoding="utf-8")
            (root / "hsaf").mkdir()
            (root / "hsaf/current.bin").write_bytes(b"abc")
            sources = {name: ("unused.py", root / f"{name}.json") for name in
                       ("snow", "precipitation", "ifs", "frost", "hsaf_h28")}
            products = {"snow": {"point_layout_hash": "test"}, "hsaf_h28": {"overpasses": []},
                        "stations": {"stations": []}, "frost": {},
                        "config": {"warning_threshold_cm": 2}}
            slot = datetime(2026, 12, 16, 6, 35, tzinfo=RIGA)
            now = slot.astimezone(timezone.utc)
            with patch.object(op, "DATA", root), patch.object(op, "SOURCES", sources), \
                 patch.object(op, "OPERATIONAL", root / "operational"), \
                 patch.object(op, "risk_bins", return_value=(b"\x04", "2026-12-16T04:00:00Z", {"insufficient": 1})):
                first, created = op.capture(slot, now, products, {}, {})
                self.assertTrue(created)
                self.assertEqual(first["risk_method_version"], 2)
                self.assertIn("moisture excluded", first["risk_method"])
                second, created = op.capture(slot, now, products, {}, {})
                self.assertFalse(created)
                self.assertEqual(first, second)
                index = json.loads((root / "operational/index.json").read_text(encoding="utf-8"))
                self.assertEqual(len(index["snapshots"]), 1)


if __name__ == "__main__":
    unittest.main()
