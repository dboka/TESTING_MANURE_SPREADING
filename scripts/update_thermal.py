"""Advance the KIRI thermal-state grid from hourly CLIDATA observations."""

from __future__ import annotations

import argparse
import base64
import gzip
import hashlib
import json
import os
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from frost_spatial import Kriging
from frost_observations import CODES, CSV_TIME, read_climate
from frost_model import ThermalState, UNKNOWN, melt_hour
from update_frost import ROOT, RIGA, REAL_IDS, grid_geometry

OUTPUT = ROOT / "data/thermal"
ONE_HOUR = timedelta(hours=1)
UTC = timezone.utc
MISSING = -2147483648


def iso(t):
    return t.isoformat(timespec="seconds").replace("+00:00", "Z")


class WeatherGrid:
    def __init__(self, targets, stations, config, kriging=None):
        self.stations = tuple(sorted(stations))
        self.config = config
        self.targets = len(targets)
        coordinates = np.array([stations[ident] for ident in self.stations])
        if len(coordinates) < 2:
            raise ValueError("Too few stations in LVÄ†ā€˛Ä€Ā¢MC station table")
        self.distances = (np.linalg.norm(targets[:, None, :] - coordinates, axis=2) / 1000).astype(np.float32)
        self.index = {ident: i for i, ident in enumerate(self.stations)}
        self.weights = lru_cache(maxsize=12)(self.compute_weights)
        self.kriging = kriging
        self.uk_geometry = lru_cache(maxsize=12)(self.kriging_geometry)
        if kriging:
            self.reference = kriging.geometry(self.stations)
            reference_valid = np.isfinite(self.reference[:, :2]).all(axis=1)
            offset_km = np.linalg.norm(coordinates - self.reference[:, :2], axis=1) / 1000
            self.reference_eligible = (reference_valid & (offset_km <= config["kriging"]["station_match_km"]) &
                np.array([i.split("/")[0] not in config["kriging"]["excluded_stations"] for i in self.stations]))
            self.reference_distances = (np.linalg.norm(targets[:, None, :] - self.reference[:, :2], axis=2)
                                        / 1000).astype(np.float32)

    def kriging_geometry(self, code, available):
        family = self.config["kriging"]["families"][code]
        drift_column = 3 if family == "temperature" else 4
        indices = np.array(available)
        eligible = self.reference_eligible[indices] & np.isfinite(self.reference[indices, 2:][:, [0, drift_column - 2]]).all(axis=1)
        used = indices[eligible]
        return family, eligible, used, self.reference_distances[:, used]

    def compute_weights(self, code, available):
        c = self.config
        limits = c["inputs"][code]
        distance = self.distances[:, available]
        nearest = np.argsort(distance, axis=1, kind="stable")[:, :c["max_neighbors"]]
        distances = np.take_along_axis(distance, nearest, axis=1)
        inside, extended = coverage(distances, limits)
        count = inside.sum(axis=1)
        weights = np.where(inside, np.maximum(distances, c["distance_floor_km"]) ** -c["idw_power"], 0)
        weights /= np.where(count > 0, weights.sum(axis=1), 1)[:, None]
        return nearest, weights, distances[:, 0].copy(), count.astype(np.uint8), extended

    def interpolate(self, code, measurements):
        if not measurements:
            size = self.targets
            return (np.full(size, np.nan, np.float32), np.full(size, np.inf, np.float32),
                    np.zeros(size, np.uint8), np.zeros(size, np.uint8), np.zeros(size, dtype=bool))
        ids = sorted(measurements)
        available = tuple(self.index[i] for i in ids)
        values = np.asarray([measurements[i] for i in ids], dtype=np.float64)
        if code in self.config["kriging"]["families"]:
            return self.interpolate_kriging(code, available, values)
        nearest, weights, distances, count, extended = self.weights(code, available)
        interpolated = (weights * values[nearest]).sum(axis=1).astype(np.float32)
        interpolated[count < self.config["inputs"][code]["min_stations"]] = np.nan
        method = np.where(np.isfinite(interpolated), 1, 0).astype(np.uint8)
        return interpolated, distances, count, method, extended & np.isfinite(interpolated)

    def interpolate_kriging(self, code, available, values):
        limits = self.config["inputs"][code]
        result = np.full(self.targets, np.nan, np.float32)
        distances = np.full(self.targets, np.inf, np.float32)
        count = np.zeros(self.targets, np.uint8)
        extended = np.zeros(self.targets, dtype=bool)
        if self.kriging:
            family, eligible, used, distance_matrix = self.uk_geometry(code, available)
            if len(used):
                distances = distance_matrix.min(axis=1)
                inside, extended = coverage(distance_matrix, limits)
                count = inside.sum(axis=1).astype(np.uint8)
                if len(used) >= self.config["kriging"]["min_stations"]:
                    prediction = self.kriging.predict(family, used, self.reference, values[eligible], distance_matrix)
                    if prediction is not None:
                        supported = (count >= limits["min_stations"]) & ~self.kriging.incomplete[family]
                        result[supported] = prediction[supported]
        method = np.where(np.isfinite(result), 2, 0).astype(np.uint8)
        return result, distances, count, method, extended & np.isfinite(result)

    def grass_display(self, observations):
        stations = {ident: value for (code, ident), value in observations.items() if code == "HMTHAV"}
        field = self.interpolate("HMTHAV", stations)
        if not stations:
            return field, field[0], field[0]
        ids = sorted(stations)
        distance = self.distances[:, [self.index[ident] for ident in ids]]
        closest = distance.argmin(axis=1)
        nearest_value = np.asarray([stations[ident] for ident in ids], dtype=np.float32)[closest]
        return field, nearest_value, distance[np.arange(self.targets), closest]

    def hour(self, observations):
        grouped = {code: {} for code in CODES}
        for (code, ident), value in observations.items():
            grouped[code][ident] = value
        limit = self.config["grass_max_snow_cm"]
        grouped["HMTHAV"] = {ident: value for ident, value in grouped["HMTHAV"].items()
                             if grouped["HSNOW"].get(ident, np.inf) <= limit}
        return tuple(self.interpolate(code, grouped[code]) for code in CODES)


def coverage(distances, limits):
    inside = distances <= limits["radius_km"]
    if "extended_radius_km" not in limits:
        return inside, np.zeros(len(distances), dtype=bool)
    extended = inside.sum(axis=1) < limits["min_stations"]
    return np.where(extended[:, None], distances <= limits["extended_radius_km"], inside), extended


class DeepGrid:
    def __init__(self, targets, payload, config):
        self.targets = len(targets)
        self.config = config
        self.empty = (np.full(self.targets, np.nan, np.float32), np.zeros(self.targets, np.float32), np.nan)
        self.stations = {s["id"]: s for s in payload["stations"] if s["id"] in REAL_IDS}
        self.days = defaultdict(dict)
        for ident, station in self.stations.items():
            for day, value in station.get("history", []):
                if day <= payload["date"] and config["deep_bounds_c"][0] <= value <= config["deep_bounds_c"][1]:
                    quality = station.get("history_quality", {}).get(day,
                        (station.get("quality") or {}) if day == payload["date"] else {})
                    flags = quality.get("fi", "") + quality.get("fii", "")
                    if not any(flag in flags for flag in config["deep_rejected_flags"]):
                        self.days[date.fromisoformat(day)][ident] = (value, flags)
        self.eligible = sorted(day for day, obs in self.days.items() if len(obs) >= config["deep_min_stations"])
        self.grid = targets
        self.surface = lru_cache(maxsize=3)(self.compute_surface)
        self.geometry = lru_cache(maxsize=8)(self.compute_geometry)

    def compute_geometry(self, ids):
        xy = np.array([(self.stations[i]["x_lks92"], self.stations[i]["y_lks92"]) for i in ids])
        dist = np.linalg.norm(self.grid[:, None, :] - xy, axis=2) / 1000
        station_dist = np.linalg.norm(xy[:, None, :] - xy, axis=2) / 1000
        c = self.config
        weights = np.maximum(dist, c["distance_floor_km"]) ** -c["deep_idw_power"]
        weights /= weights.sum(axis=1, keepdims=True)
        cross = np.maximum(station_dist, c["distance_floor_km"]) ** -c["deep_idw_power"]
        np.fill_diagonal(cross, 0)
        cross /= cross.sum(axis=1, keepdims=True)
        return weights.astype(np.float32), dist.min(axis=1).astype(np.float32), cross

    def compute_surface(self, day):
        c = self.config
        observations = self.days[day]
        ids = tuple(sorted(observations))
        weights, distance, cross = self.geometry(ids)
        values = np.asarray([observations[i][0] for i in ids], dtype=np.float32)
        rmse = float(np.sqrt(np.mean((cross @ values - values) ** 2)))
        reliability = np.array([c["deep_derived_factor"] if any(f in observations[i][1]
                               for f in c["deep_derived_flags"]) else 1 for i in ids], np.float32)
        # Reconstruct the existing daily IDW surface from the same station series.
        surface = (weights * values).sum(axis=1)
        confidence = (c["deep_quality_factor"] * (len(ids) / c["deep_station_count"]) *
                      np.exp(-distance / c["deep_distance_km"]) * (weights * reliability).sum(axis=1) /
                      (1 + rmse / c["deep_rmse_scale_c"]))
        return surface, confidence, distance, rmse

    def hour(self, stamp):
        c = self.config
        local_day = stamp.astimezone(RIGA).date()
        day = next((d for d in reversed(self.eligible) if d < local_day), None)
        if day is None:
            return self.empty, (None, 0, None, None, self.empty[0])
        end = datetime.combine(day + timedelta(days=1), time.min, RIGA).astimezone(UTC)
        age = (stamp - end) / ONE_HOUR
        if age >= c["deep_age_hours"]:
            return self.empty, (iso(end), len(self.days[day]), None, age, self.empty[0])
        surface, confidence, distance, rmse = self.surface(day)
        weight = confidence * (1 - age / c["deep_age_hours"])
        return (surface, weight, max(rmse, c["deep_uncertainty_floor_c"])), (
            iso(end), len(self.days[day]), rmse, age, distance)


def initial_hour(last, config):
    candidate = last.replace(month=config["initial_month"], day=config["initial_day"], hour=0)
    return max(last - timedelta(days=config["archive_max_days"]),
               min(candidate, last - timedelta(hours=config["warmup_hours"] + max(config["windows_hours"]))))


def read_checkpoint(output, signature, size, last):
    path = output / "checkpoint.npz"
    if path.exists():
        with np.load(path, allow_pickle=False) as saved:
            if saved["signature"].item() == signature:
                stamp = datetime.fromisoformat(saved["hour"].item())
                memory = saved["memory"]
                if stamp < last and memory.shape == (3, size) and np.isfinite(memory).all():
                    return stamp, memory
    return None, None


def assessment(state, boundary, weather_window, melt_window, warmed_up, deep, deep_meta,
               weather_grid, weather, fields, observations, grass_weight, transmission,
               last, config, layout, ids, input_hour_count):
    air, snow, precipitation, model_grass = fields
    category, independent, metrics = state.classify(
        boundary, tuple(np.stack(tuple(series)) for series in weather_window), np.stack(tuple(melt_window)), warmed_up)
    soil, soil_weight, soil_error = deep
    deep_at, deep_count, rmse, age, deep_distance = deep_meta
    grass_weather, nearest_grass, nearest_grass_distance = weather_grid.grass_display(observations)
    metrics.update(air=air, snow=snow, precipitation=precipitation, soil=soil, grass=grass_weather[0],
                   grass_nearest=nearest_grass, grass_nearest_km=nearest_grass_distance,
                   grass_model=np.where(grass_weight > 0, model_grass, np.nan), grass_weight=grass_weight,
                   boundary=boundary, insulation=1 - transmission, soil_weight=soil_weight,
                   gradient=boundary - soil, soil_distance=deep_distance)
    for (_, distance, count, method, extended), name in zip((*weather[:3], grass_weather), ("air", "snow", "rain", "grass")):
        metrics[f"{name}_distance"] = np.where(count > 0, distance, np.nan)
        metrics[f"{name}_stations"] = count
        metrics[f"{name}_method"] = method
        if name in ("snow", "rain"):
            metrics[f"{name}_extended"] = extended
    classes = base64.b64encode(np.stack((category, independent)).tobytes()).decode("ascii")
    metadata = {
        "version": config["version"], "layout": layout, "cell_count": len(ids),
        "data_time_utc": iso(last), "stale_after_hours": config["stale_hours"],
        "classes": classes, "counts": np.bincount(category, minlength=UNKNOWN + 1)[1:].tolist(),
        "soil_time_utc": deep_at, "soil_stations": deep_count, "soil_loo_rmse_c": rmse,
        "soil_age_hours": age, "soil_margin_c": soil_error if np.isfinite(soil_error) else None,
        "input_hour_count": input_hour_count,
        "stations_by_parameter": {code: len({s for k, s in observations if k == code}) for code in CODES},
    }
    return metadata, metrics


def summarize(hours, stop, output, config, config_hash, stations, geo, deep_payload, kriging=None,
              *, snapshot_stops=(), on_snapshot=None):
    ids, targets, layout = geo
    # Bump version in config whenever model equations or checkpoint conventions change.
    signature = f"{layout}:{config_hash}"
    latest_allowed = stop.strftime(CSV_TIME)
    newest = max((s for s, values in hours.items()
                  if s <= latest_allowed and any(code == "HTDRY" for code, _ in values)), default=None)
    if newest is None:
        raise ValueError("No usable LVÄ†ā€˛Ä€Ā¢MC hourly air temperatures")
    last = datetime.strptime(newest, CSV_TIME).replace(tzinfo=UTC)
    if (stop - last) / ONE_HOUR >= config["stale_hours"]:
        raise ValueError(f"LVÄ†ā€˛Ä€Ā¢MC observations stale, latest hour {iso(last)}")
    natural_start = initial_hour(last, config)
    checkpoint, memory = read_checkpoint(output, signature, len(ids), last)
    if checkpoint and checkpoint < last - timedelta(days=config["archive_max_days"]):
        checkpoint, memory = None, None
    start = checkpoint + ONE_HOUR if checkpoint else natural_start
    lag = max(max(config["windows_hours"]), max(config["snow_changes_hours"]))
    requested = defaultdict(list)
    for reference in snapshot_stops:
        newest_at = max((label for label, values in hours.items()
            if label <= reference.strftime(CSV_TIME) and any(code == "HTDRY" for code, _ in values)), default=None)
        if newest_at is None:
            raise ValueError(f"No observations for snapshot {iso(reference)}")
        at = datetime.strptime(newest_at, CSV_TIME).replace(tzinfo=UTC)
        if not 0 <= (reference-at)/ONE_HOUR < config["stale_hours"]:
            raise ValueError(f"Stale observations for snapshot {iso(reference)}")
        requested[at].append(reference)
    tail_start = min([last, *requested]) - lag * ONE_HOUR
    stamp = min(start, tail_start - ONE_HOUR)
    seal = last - config["revision_hours"] * ONE_HOUR
    sealed = None
    state = ThermalState(len(ids), config, memory)
    weather_grid = WeatherGrid(targets, stations, config, kriging)
    deep_grid = DeepGrid(targets, deep_payload, config)
    from collections import deque
    weather_window = [deque(maxlen=lag + 1) for _ in CODES]
    melt_window = deque(maxlen=config["windows_hours"][1])
    previous_snow = np.full(len(ids), np.nan, np.float32)
    while stamp <= last:
        label = stamp.strftime(CSV_TIME)
        observations = hours.get(label, {})
        weather = weather_grid.hour(observations)
        fields = tuple(field for field, *_ in weather)
        air, snow, precipitation, model_grass = fields
        if stamp >= start:
            deep, deep_meta = deep_grid.hour(stamp)
            boundary, transmission, grass_weight = state.advance(fields, deep, weather[3][1])
            if stamp == seal:
                sealed = state.checkpoint()
        if stamp >= tail_start:
            for series, values in zip(weather_window, fields):
                series.append(values)
            if stamp > tail_start:
                melt_window.append(melt_hour(air, snow, previous_snow, precipitation, config))
        if stamp in requested:
            warmed = checkpoint is not None or (stamp-natural_start+ONE_HOUR)/ONE_HOUR >= config["warmup_hours"]
            snapshot_meta, snapshot_metrics = assessment(state, boundary, weather_window, melt_window,
                warmed, deep, deep_meta, weather_grid, weather, fields, observations,
                grass_weight, transmission, stamp, config, layout, ids,
                sum(label <= stamp.strftime(CSV_TIME) for label in hours))
            for reference in requested[stamp]:
                on_snapshot(snapshot_meta.copy(), snapshot_metrics, reference)
        previous_snow = snow
        stamp += ONE_HOUR

    warmed_up = checkpoint is not None or (last - natural_start + ONE_HOUR) / ONE_HOUR >= config["warmup_hours"]
    metadata, metrics = assessment(state, boundary, weather_window, melt_window, warmed_up,
        deep, deep_meta, weather_grid, weather, fields, observations, grass_weight,
        transmission, last, config, layout, ids, len(hours))
    return metadata, metrics, (seal, sealed, signature)


def publish(output, metadata, metrics, checkpoint, now):
    output.mkdir(parents=True, exist_ok=True)
    seal, memory, signature = checkpoint
    units = {name: 100 for name in metrics}
    units.update({name: 1000 for name in metrics if name.startswith("air_trend_")})
    data = np.full((len(metrics), metadata["cell_count"]), MISSING, dtype="<i4")
    for row, (name, values) in zip(data, metrics.items()):
        valid = np.isfinite(values)
        row[valid] = np.rint(values[valid].astype(np.float64) * units[name])
    compressed = gzip.compress(data.tobytes(), compresslevel=6, mtime=0)
    digest = hashlib.sha256(compressed).hexdigest()
    metadata.update(metrics=units, metrics_sha256=digest, generated_at_utc=iso(now))
    with TemporaryDirectory(dir=output) as temp:
        staging = Path(temp)
        (staging / "metrics.bin.gz").write_bytes(compressed)
        if memory is not None:
            np.savez_compressed(staging / "checkpoint.npz", hour=iso(seal), signature=signature, memory=memory)
            (staging / "checkpoint.npz").replace(output / "checkpoint.npz")
        (staging / "metrics.bin.gz").replace(output / "metrics.bin.gz")
        (staging / "latest.json").write_text(json.dumps(metadata, ensure_ascii=False, separators=(",", ":")),
                                             encoding="utf-8")
        (staging / "latest.json").replace(output / "latest.json")


def calculate(output, soil_dir, now):
    stop = now.replace(minute=0, second=0, microsecond=0)
    config_bytes = (OUTPUT / "config.json").read_bytes()
    config = json.loads(config_bytes)
    geo = grid_geometry()
    directory = Path(os.getenv("KIRI_FROST_COVARIATES",
                               Path.home() / "Desktop/interpolacija_Qgis/Kodi/interpolacija")).resolve()
    kriging = Kriging(directory, geo[0], geo[1], config)
    config_hash = hashlib.sha256(config_bytes + kriging.signature.encode()).hexdigest()
    checkpoint, _ = read_checkpoint(output, f"{geo[2]}:{config_hash}", len(geo[0]), stop)
    first = initial_hour(stop, config) - ONE_HOUR
    if checkpoint and checkpoint > stop - timedelta(days=config["archive_max_days"]):
        first = min(checkpoint, stop - (config["revision_hours"] + config["stale_hours"] + 1) * ONE_HOUR)
    hours, stations = read_climate(first, stop, config)
    deep = json.loads((soil_dir / "stations.json").read_text(encoding="utf-8"))
    metadata, metrics, state = summarize(hours, stop, output, config, config_hash, stations, geo, deep, kriging)
    publish(output, metadata, metrics, state, now)
    print(f"Thermal state {metadata['data_time_utc']}, class counts {metadata['counts']}", flush=True)
    return metadata


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as-of", type=datetime.fromisoformat)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--soil-dir", type=Path, default=ROOT / "data/frost")
    args = parser.parse_args()
    now = args.as_of or datetime.now(UTC)
    if now.tzinfo is None:
        parser.error("--as-of must include a time zone")
    calculate(args.output, args.soil_dir, now.astimezone(UTC))


if __name__ == "__main__":
    main()
