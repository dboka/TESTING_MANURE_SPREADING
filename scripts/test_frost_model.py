"""Regression cases for frost memory, melt priority and hourly replay."""

import json
from copy import deepcopy
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

import numpy as np

from frost_model import FREEZING, FROZEN, MELTING, PARTIAL, UNFROZEN, UNKNOWN, ThermalState, melt_hour
from update_thermal import DeepGrid, WeatherGrid, coverage, summarize, publish
from frost_observations import station_table, unpack_hourly
from frost_spatial import Kriging, drift


CONFIG = json.loads((Path(__file__).resolve().parents[1] / "data/thermal/config.json").read_bytes())
C = CONFIG
HOUR = timedelta(hours=1)
UTC = timezone.utc


class ThermalTest(unittest.TestCase):
    def test_slot_replay_matches_individual_cutoffs_and_archive_integrity(self):
        from thermal_snapshots import slots_between, archive_product, publication_slot
        import gzip
        from zoneinfo import ZoneInfo
        riga = ZoneInfo("Europe/Riga")
        slots = list(slots_between(datetime(2026, 12, 13, 0, 35, tzinfo=riga),
                                   datetime(2026, 12, 17, 12, 35, tzinfo=riga)))
        self.assertEqual(len(slots), 19)
        self.assertEqual(publication_slot(slots[-1].replace(minute=25)), slots[-1])
        spring = list(slots_between(datetime(2026, 3, 29, 0, 35, tzinfo=riga),
                                    datetime(2026, 3, 29, 18, 35, tzinfo=riga)))
        self.assertEqual([s.hour for s in spring], [0, 6, 12, 18])
        begin = datetime(2026, 8, 1, tzinfo=UTC)
        stop = begin + timedelta(days=9)
        config = deepcopy(C)
        config["warmup_hours"] = 24
        config["kriging"]["families"] = {}
        xy = np.array([[0, 0], [3000, 3000]])
        stations = {"A": xy[0], "B": xy[1]}
        geo = [1, 2], xy, "snapshot-test"
        deep = {"date": "2026-01-01", "stations": []}
        hours = {}
        for offset in range(9*24+1):
            at = begin + offset*HOUR
            air, snow, rain = (-4, 8, 0) if offset < 8*24 else (4, max(0, 8-(offset-8*24)/2), .1)
            hours[at.strftime("%Y.%m.%d %H:%M:%S")] = {(code, key): value
                for code, value in (("HTDRY", air), ("HSNOW", snow), ("HPRAB", rain)) for key in stations}
        cutoffs = [stop - n*HOUR + timedelta(minutes=35) for n in (18, 12, 6, 0)]
        collected = {}
        def capture(meta, metrics, reference):
            collected[reference] = meta, {k: v.copy() for k,v in metrics.items()}
        with TemporaryDirectory() as folder:
            output = Path(folder)
            summarize(hours, cutoffs[-1], output, config, "test", stations, geo, deep,
                      snapshot_stops=cutoffs, on_snapshot=capture)
            for cutoff in cutoffs:
                # Exclude every future record and verify each replay result independently.
                truncated = {k:v for k,v in hours.items() if k <= cutoff.strftime("%Y.%m.%d %H:%M:%S")}
                meta, metrics, cp = summarize(truncated, cutoff, output, config, "test", stations, geo, deep)
                self.assertEqual(meta["classes"], collected[cutoff][0]["classes"])
                for name, value in metrics.items():
                    np.testing.assert_allclose(value, collected[cutoff][1][name], rtol=0, atol=1e-6, equal_nan=True)
            # Use a valid local publication slot and a same-hour derived product.
            slot = datetime(2026, 8, 10, 0, 35, tzinfo=riga)
            meta["data_time_utc"] = slot.astimezone(UTC).replace(minute=0).isoformat()
            publish(output, meta, metrics, cp, slot-timedelta(minutes=10))
            compressed = (output / "metrics.bin.gz").read_bytes()
            index, written = archive_product(output / "history", meta, compressed, slot, reconstructed=True)
            key = next(iter(index["entries"]))
            self.assertTrue(index["entries"][key]["reconstructed"])
            index, written = archive_product(output / "history", meta, compressed, slot)
            self.assertFalse(index["entries"][key]["reconstructed"])
            _, written = archive_product(output / "history", meta, compressed, slot, reconstructed=True)
            self.assertEqual(written, [])
            with self.assertRaises(ValueError):
                archive_product(output / "bad", {**meta, "data_time_utc": "2099-01-01T00:00:00Z"}, compressed, slot)
            with self.assertRaises(ValueError):
                archive_product(output / "bad", meta, gzip.compress(b"wrong"), slot)

    def test_daily_archive_targets_have_fixed_riga_noon(self):
        from build_thermal_history import targets
        from datetime import date
        entries = targets(date(2026, 11, 1), date(2026, 12, 2))
        self.assertEqual(len(entries), 32)
        self.assertEqual(entries[0]["key"], "2026-11-01")
        self.assertEqual(entries[-1]["key"], "2026-12-02")
        self.assertTrue(all(entry["daily_model"] for entry in entries))
        self.assertTrue(all(datetime.fromisoformat(entry["at"]).hour == 12 for entry in entries))
        self.assertTrue(all(datetime.fromisoformat(entry["at"]).astimezone(UTC).hour == 10 for entry in entries))
        with self.assertRaises(ValueError):
            targets(date(2026, 12, 2), date(2026, 11, 1))

    def setUp(self):
        self.model = ThermalState(1, C)

    def simulate(self, phases, initialized=True):
        phases = list(phases)
        weather = []
        melt = []
        prev = np.array([np.nan])
        def advance(a, s, p, g=np.nan):
            nonlocal prev
            values = tuple(np.array([val], dtype=np.float32) for val in (a, s, p, g))
            boundary, transmission, _ = self.model.advance(
                values, (np.array([np.nan]), np.zeros(1), np.nan), np.array([0]))
            weather.append(values)
            melt.append(melt_hour(*values[:2], prev, values[2], C))
            prev = values[1]
            return boundary, transmission
        if initialized:
            for _ in range(C["warmup_hours"]):
                advance(5, 0, 0)
        for hours, a, s, p in phases:
            for _ in range(hours):
                boundary, transmission = advance(a, s, p)
        series = np.transpose(np.stack(weather[-73:]), (1, 0, 2))
        category, state, metrics = self.model.classify(boundary, series, np.stack(melt[-24:]), initialized)
        return category.item(), state.item(), {key: value.item() for key, value in metrics.items()}, transmission.item()

    def test_six_categories_and_short_warm_pulse(self):
        missing = np.nan
        for phases, expected, state, frost, thaw in [
            ([(73, 4, 0, 0)], UNFROZEN, UNFROZEN, 0, 0),
            ([(6, -2, 0, 0)], FREEZING, FREEZING, 10.8, 0),
            ([(24, -4, 0, 0), (2, 2, 0, 0)], FROZEN, FROZEN, 80.4, 3.6),
            ([(24, -4, 0, 0), (8, 3, 0, 0)], PARTIAL, PARTIAL, 24.0, 22.4),
            ([(24, -4, 0, 0), (8, 3, 0, 0), (4, -4, 0, 0)],
             FREEZING, FREEZING, 39.2, 7.2),
            ([(48, -5, 10, 0), (24, 3, 6, 0.2)], MELTING, UNFROZEN, 0, 0),
            ([(73, 4, 0, 0), (1, 4, missing, 0)], UNKNOWN, UNKNOWN, 0, 0),
        ]:
            with self.subTest(expected=expected, phases=phases):
                self.model = ThermalState(1, C)
                category, independent, metrics, *_ = self.simulate(phases)
                self.assertEqual((category, independent), (expected, state))
                self.assertAlmostEqual(metrics["frost"], frost, places=2)
                self.assertAlmostEqual(metrics["thaw"], thaw, places=2)

    def test_compaction_fresh_snow_and_missing_rain(self):
        for cooling, warm, expected in [
            ((48, -5, 10, 0), (24, .4, 8, 0), FROZEN),
            ((48, -5, 10, 0), (24, 3, 9, 0), UNFROZEN),
            ((48, -5, 10, 0), (24, 3, 13, 1), PARTIAL),
            ((48, -5, 10, 0), (24, 3, 6, np.nan), UNFROZEN),
        ]:
            self.model = ThermalState(1, C)
            self.assertEqual(self.simulate([cooling, warm])[0], expected)

    def test_snow_insulation_and_deep_protection(self):
        result = self.simulate([(72, -4, 12, 0)])
        self.assertAlmostEqual(result[3], np.exp(-1))
        weather = tuple(np.array([v]) for v in (4, 0, 0, np.nan))
        initial = self.model.checkpoint()
        self.model.advance(weather, (np.array([-2.]), np.array([.5]), .35), np.array([np.inf]))
        self.assertGreater(self.model.frost[0], initial[0, 0] - C["thaw_rate"] * 3.8)

    def test_geographic_station_coordinates_restore_eastern_hourly_inputs(self):
        class Cursor:
            def execute(self, query, **params):
                self.params = params

            def __iter__(self):
                began = datetime(2019, 4, 11)
                ended = datetime(3999, 12, 31)
                yield "RIREZEKN", None, None, 27.357136, 56.47986194, began, ended
                yield "RIDAGDA", None, None, 27.56, 56.107222, began, ended
                yield "PIEDRUJA", 716396.29, 188658.26, 27.45192194, 55.79498694, began, ended
                yield "INVALID", None, None, 56.4, 273.0, began, ended

        start = datetime(2026, 12, 16, 12, tzinfo=UTC)
        stations, versions = station_table(Cursor(), start, start + HOUR)
        ids = {key.split("/")[0]: values for key, values in stations.items()}
        self.assertNotIn("INVALID", ids)
        np.testing.assert_allclose(ids["RIREZEKN"], (706734, 264556), atol=25)
        np.testing.assert_allclose(ids["RIDAGDA"], (721360, 223725), atol=25)
        self.assertEqual(ids["PIEDRUJA"], (716396.29, 188658.26))
        for code, value in (("HTDRY", .4), ("HSNOW", 11), ("HPRAB", 0)):
            source = dict(EG_GH_ID="RIREZEKN", EG_EL_ABBREVIATION=code, TIME="12:00", VAL16=value)
            record, = unpack_hourly(source, 2026, 12, start, start + HOUR, versions, C)
            self.assertEqual(record, ("2026.12.16 13:00:00", (code, "RIREZEKN/20190411000000"), value))

    def test_clidata_start_hour_mapping_and_flags(self):
        start = datetime(2026, 10, 25, 0, tzinfo=UTC)
        versions = {"ST": [("ST/version", start, start + timedelta(days=4))]}
        def row(code, value, flag="", time="02:00"):
            return dict(EG_GH_ID="ST", EG_EL_ABBREVIATION=code, TIME=time, VAL25=value, FI25=flag)
        values = [record for source in (row("HSNOW", 0), row("HTDRY", -2, "?"),
                                       row("HPRAB", -1), row("HPRAB", 0, "T"),
                                       row("HMTHAV", -4), row("HTDRY", -9, time="02:30"))
                  for record in unpack_hourly(source, 2026, 10, start, start + 3 * HOUR, versions, C)]
        self.assertEqual(values, [("2026.10.25 03:00:00", ("HSNOW", "ST/version"), 0),
                                  ("2026.10.25 03:00:00", ("HPRAB", "ST/version"), 0),
                                  ("2026.10.25 03:00:00", ("HMTHAV", "ST/version"), -4)])

    def test_grass_temperature_only_when_uncovered(self):
        deep = np.array([np.nan]), np.array([0.]), np.nan
        for snow in (0, 12):
            with self.subTest(snow=snow):
                weather = tuple(np.array([value]) for value in (0, snow, 0, -4))
                boundary, _, grass_weight = self.model.advance(weather, deep, np.array([0]))
                self.assertAlmostEqual(boundary.item(), -2.6 if snow == 0 else 0)
                self.assertAlmostEqual(grass_weight.item(), .65 if snow == 0 else 0)

    def test_checkpoint_matches_fresh_replay_after_data_revision(self):
        begin = datetime(2026, 8, 1, tzinfo=UTC)
        last = begin + timedelta(days=70)
        xy = np.array([[0, 0], [3000, 3000]])
        stations = {key: pos for key, pos in zip(("A", "B"), xy)}
        geometry = [1, 2], xy, "test-layout"
        deep = {"date": "2026-01-01", "stations": []}
        archive = {}
        config = deepcopy(C)
        config["kriging"]["families"] = {}
        for hour in range(70 * 24 + 1):
            stamp = (begin + hour * HOUR).strftime("%Y.%m.%d %H:%M:%S")
            a, snow = (3, 0) if hour < 68 * 24 else (-4, 6)
            archive[stamp] = {(code, key): value for code, value in
                              (("HTDRY", a), ("HSNOW", snow), ("HPRAB", 0)) for key in stations}
        with TemporaryDirectory() as output, TemporaryDirectory() as empty:
            target = Path(output)
            stop = last - 8 * HOUR
            # Correct an already processed hour in the rolling revision window.
            initial = {s: values for s, values in archive.items() if s <= stop.strftime("%Y.%m.%d %H:%M:%S")}
            meta, metrics, cp = summarize(initial, stop, target, config, "config", stations, geometry, deep)
            publish(target, meta, metrics, cp, stop)
            archive[(stop - HOUR).strftime("%Y.%m.%d %H:%M:%S")]["HTDRY", "A"] = -7
            advanced = summarize(archive, last, target, config, "config", stations, geometry, deep)
            fresh = summarize(archive, last, Path(empty), config, "config", stations, geometry, deep)
            self.assertEqual(advanced[0]["classes"], fresh[0]["classes"])
            for key, values in fresh[1].items():
                np.testing.assert_array_equal(advanced[1][key], values, err_msg=key)

    def test_eastern_station_coverage_extends_only_when_needed(self):
        for code in ("HSNOW", "HPRAB"):
            with self.subTest(code=code):
                limits = C["inputs"][code]
                distance = np.array([[30., 60., 84.], [53., 83., 86.], [53., 86., 92.]])
                inside, extended = coverage(distance, limits)
                np.testing.assert_array_equal(inside, [[1, 1, 0], [1, 1, 0], [1, 0, 0]])
                np.testing.assert_array_equal(extended, [0, 1, 1])

    def test_interpolation_assignment_and_grass_display_on_snow(self):
        config = deepcopy(C)
        config["kriging"]["min_stations"] = 2
        xy = np.array([[0, 0], [3000, 3000]])
        mock_kriging = Mock()
        mock_kriging.geometry.return_value = np.column_stack((xy, np.ones((2, 3))))
        mock_kriging.predict.return_value = np.array([4.5, 5.5])
        mock_kriging.incomplete = {family: np.zeros(2, dtype=bool) for family in ("temperature", "precipitation")}
        grid = WeatherGrid(xy, dict(zip(("A", "B"), xy)), config, mock_kriging)
        samples = {"A": 1.0, "B": 4.0}
        for code in ("HTDRY", "HPRAB"):
            estimate, _, _, method, _ = grid.interpolate(code, samples)
            np.testing.assert_array_equal(method, [2, 2])
            np.testing.assert_array_equal(estimate, [4.5, 5.5])
        self.assertEqual(mock_kriging.predict.call_count, 2)
        for code in ("HSNOW", "HMTHAV"):
            self.assertTrue((grid.interpolate(code, samples)[3] == 1).all())
        self.assertEqual(mock_kriging.predict.call_count, 2)
        mock_kriging.predict.return_value = None
        self.assertTrue(np.isnan(grid.interpolate("HPRAB", samples)[0]).all())
        observations = {("HSNOW", "A"): 3., ("HSNOW", "B"): 3.,
                        ("HMTHAV", "A"): 2., ("HMTHAV", "B"): 5.}
        self.assertTrue(np.isnan(grid.hour(observations)[3][0]).all())
        grass, nearest, distance = grid.grass_display(observations)
        self.assertTrue(np.isfinite(grass[0]).all())
        np.testing.assert_array_equal(nearest, [2, 5])
        np.testing.assert_array_equal(distance, [0, 0])

    def test_universal_kriging_reproduces_reference_polynomial_drift(self):
        rng = np.random.default_rng(42)
        source = rng.uniform([350000, 180000, 0, 5, 5], [760000, 430000, 260, 40, 40], size=(18, 5))
        cell = source.mean(axis=0, keepdims=True)
        reference = Kriging.__new__(Kriging)
        reference.c = C
        reference.grid = {"temperature": drift(cell[:, :4])}
        beta = np.array([3, -1, 2, 0.5, 0.1, 0.3, 0.4, -1.])
        measurements = drift(source[:, :4]) @ beta
        distance = np.linalg.norm(cell[:, None, :2] - source[None, :, :2], axis=2) / 1000
        actual = reference.predict("temperature", np.arange(len(source)), source, measurements, distance)
        np.testing.assert_allclose(actual, reference.grid["temperature"] @ beta, atol=1e-10)

    def test_stale_depth_does_not_keep_correcting_forever(self):
        coords = np.array([[0, 0]])
        import update_frost
        observations = {"date": "2026-11-30", "stations": [
            {"id": ident, "x_lks92": i * 1000, "y_lks92": 0, "history": [["2026-11-30", -1.]],
             "quality": {"fi": "R" if i == 5 else "", "fii": ""}}
            for i, ident in enumerate(sorted(update_frost.REAL_IDS))]}
        deep = DeepGrid(coords, observations, C)
        result, metadata = deep.hour(datetime(2026, 12, 1, tzinfo=UTC))
        self.assertEqual(metadata[1], 5)
        self.assertAlmostEqual(result[0].item(), -1, places=6)
        self.assertGreater(result[1].item(), 0)
        stale, _ = deep.hour(datetime(2026, 12, 4, tzinfo=UTC))
        self.assertTrue(np.isnan(stale[0].item()))
        self.assertEqual(stale[1].item(), 0)

    def test_v4_cap_and_historical_soil_quality(self):
        self.assertEqual((C['version'], C['thaw_rate'], C['frost_cap_degree_hours']), (4, 3, 436))
        self.model = ThermalState(1, C)
        _, state, metrics, _ = self.simulate([(200, -8, 0, 0)])
        self.assertEqual(state, FROZEN)
        self.assertEqual(metrics['frost'], 436)
        import update_frost
        payload = {'date': '2026-12-01', 'stations': [
            {'id': ident, 'x_lks92': i*1000, 'y_lks92': 0,
             'history': [['2026-11-29', -1.]],
             'history_quality': {'2026-11-29': {'fi': 'R' if i == 5 else '', 'fii': ''}}}
            for i, ident in enumerate(sorted(update_frost.REAL_IDS))]}
        deep = DeepGrid(np.array([[0, 0]]), payload, C)
        _, metadata = deep.hour(datetime(2026, 11, 30, tzinfo=UTC))
        self.assertEqual(metadata[1], 5, 'Historical rejected flags must exclude the station')


if __name__ == "__main__":
    unittest.main()
