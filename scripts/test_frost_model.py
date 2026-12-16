"""Regression cases for frost memory, melt priority and hourly replay."""

import json
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from frost_model import FREEZING, FROZEN, MELTING, PARTIAL, UNFROZEN, UNKNOWN, ThermalState, melt_hour
from update_thermal import DeepGrid, summarize, publish
from frost_observations import unpack_hourly
from frost_spatial import Kriging, drift


CONFIG = json.loads((Path(__file__).resolve().parents[1] / "data/thermal/config.json").read_bytes())
C = CONFIG
HOUR = timedelta(hours=1)
UTC = timezone.utc


class ThermalTest(unittest.TestCase):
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
            ([(24, -4, 0, 0), (2, 2, 0, 0)], FROZEN, FROZEN, 88.86, 3.6),
            ([(24, -4, 0, 0), (8, 3, 0, 0)], PARTIAL, PARTIAL, 76.64, 22.4),
            ([(24, -4, 0, 0), (8, 3, 0, 0), (4, -4, 0, 0)],
             FROZEN, FROZEN, 91.84, 7.2),
            ([(48, -5, 10, 0), (24, 3, 6, 0.2)], MELTING, PARTIAL, 69.4380, 38.8702),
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
            ((48, -5, 10, 0), (24, 3, 9, 0), PARTIAL),
            ((48, -5, 10, 0), (24, 3, 13, 1), PARTIAL),
            ((48, -5, 10, 0), (24, 3, 6, np.nan), PARTIAL),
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
            meta, metrics, cp = summarize(initial, stop, target, C, "config", stations, geometry, deep)
            publish(target, meta, metrics, cp, stop)
            archive[(stop - HOUR).strftime("%Y.%m.%d %H:%M:%S")]["HTDRY", "A"] = -7
            advanced = summarize(archive, last, target, C, "config", stations, geometry, deep)
            fresh = summarize(archive, last, Path(empty), C, "config", stations, geometry, deep)
            self.assertEqual(advanced[0]["classes"], fresh[0]["classes"])
            for key, values in fresh[1].items():
                np.testing.assert_array_equal(advanced[1][key], values, err_msg=key)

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


if __name__ == "__main__":
    unittest.main()
