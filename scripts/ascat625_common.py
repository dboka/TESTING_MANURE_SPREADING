"""Shared, product-identical H122/H129 ASCAT 6.25 km selection and statistics."""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
from netCDF4 import Dataset
from shapely import contains_xy
from shapely.geometry import shape
from shapely.ops import unary_union


ROOT = Path(__file__).resolve().parents[1]
LATVIA = unary_union([shape(feature["geometry"]) for feature in
    json.loads((ROOT / "data/municipalities.geojson").read_text(encoding="utf-8"))["features"]])
FIELDS = ("location_id", "latitude", "longitude", "time", "surface_soil_moisture",
          "processing_flag", "surface_flag", "snow_cover_probability",
          "frozen_soil_probability", "subsurface_scattering_probability",
          "surface_soil_moisture_sensitivity")
PRODUCTS = {"H122", "H129"}


def quality_mask(ssm: np.ndarray, processing: np.ndarray, surface: np.ndarray,
                 snow: np.ndarray, frozen: np.ndarray, subsurface: np.ndarray,
                 sensitivity: np.ndarray) -> np.ndarray:
    """Apply one conservative policy to both products, on decoded physical units.

    Missing probabilities are rejected. Surface flag bits 0/1/2 mean water,
    frozen soil and snow. Both H122 and H129 expose the same fields and units.
    """
    return (np.isfinite(ssm) & (ssm >= 0) & (ssm <= 100) &
            np.isfinite(processing) & (processing == 0) &
            np.isfinite(surface) & ((np.nan_to_num(surface, nan=255).astype(np.int32) & 7) == 0) &
            np.isfinite(snow) & (snow >= 0) & (snow < 50) &
            np.isfinite(frozen) & (frozen >= 0) & (frozen < 50) &
            np.isfinite(subsurface) & (subsurface >= 0) & (subsurface < 10) &
            np.isfinite(sensitivity) & (sensitivity >= 1))


def numeric(variable, indexes=None) -> np.ndarray:
    values = variable[:] if indexes is None else variable[indexes]
    return np.asarray(np.ma.asarray(values, dtype=np.float64).filled(np.nan))


def read_swath(path: Path, product: str) -> list[tuple]:
    if product not in PRODUCTS or f"-{product}_" not in path.name:
        raise ValueError(f"Unexpected ASCAT product: {path.name}")
    with Dataset(path) as source:
        if not set(FIELDS).issubset(source.variables):
            raise ValueError(f"Missing ASCAT variables: {path.name}")
        if (source["surface_soil_moisture"].units != "percent saturation" or
            abs(source["surface_soil_moisture"].scale_factor - .01) > 1e-10):
            raise ValueError("ASCAT moisture units or scale changed")
        latitude = numeric(source["latitude"])
        longitude = numeric(source["longitude"])
        bounds = ((latitude >= 55.4) & (latitude <= 58.3) &
                  (longitude >= 20.2) & (longitude <= 28.5))
        indexes = np.flatnonzero(bounds)
        if not len(indexes):
            return []
        indexes = indexes[contains_xy(LATVIA, longitude[indexes], latitude[indexes])]
        if not len(indexes):
            return []
        columns = {name: numeric(source[name], indexes) for name in FIELDS
                   if name not in ("latitude", "longitude")}
        valid = quality_mask(columns["surface_soil_moisture"],
                             columns["processing_flag"], columns["surface_flag"],
                             columns["snow_cover_probability"],
                             columns["frozen_soil_probability"],
                             columns["subsurface_scattering_probability"],
                             columns["surface_soil_moisture_sensitivity"])
        rows = []
        for i, index in enumerate(indexes):
            moisture = columns["surface_soil_moisture"][i]
            processing = columns["processing_flag"][i]
            surface = columns["surface_flag"][i]
            snow = columns["snow_cover_probability"][i]
            frozen = columns["frozen_soil_probability"][i]
            subsurface = columns["subsurface_scattering_probability"][i]
            sensitivity = columns["surface_soil_moisture_sensitivity"][i]
            reason = ((1 if not np.isfinite(moisture) or not 0 <= moisture <= 100 else 0) |
                      (2 if not np.isfinite(processing) or processing != 0 else 0) |
                      (4 if not np.isfinite(surface) or int(surface) & 1 else 0) |
                      (8 if np.isfinite(surface) and int(surface) & 2 else 0) |
                      (16 if np.isfinite(surface) and int(surface) & 4 else 0) |
                      (32 if not np.isfinite(snow) or not 0 <= snow < 50 else 0) |
                      (64 if not np.isfinite(frozen) or not 0 <= frozen < 50 else 0) |
                      (128 if not np.isfinite(subsurface) or not 0 <= subsurface < 10 else 0) |
                      (256 if not np.isfinite(sensitivity) or sensitivity < 1 else 0))
            rows.append((int(columns["location_id"][i]),
                         round(float(latitude[index]), 6), round(float(longitude[index]), 6),
                         int(round(columns["time"][i] * 86400)),
                         round(float(columns["surface_soil_moisture"][i]), 2)
                         if np.isfinite(moisture) and 0 <= moisture <= 100 else None,
                         int(processing) if np.isfinite(processing) else 255,
                         int(surface) if np.isfinite(surface) else 255,
                         bool(valid[i]), reason))
        return rows


def daily_means(rows: list[tuple]) -> dict[tuple[int, str], float]:
    """One UTC-day mean per native grid point, equal weight for each valid pass."""
    samples = defaultdict(dict)
    for row in rows:
        location, _lat, _lon, timestamp, value, _processing, _surface, valid = row[:8]
        if not valid or value is None:
            continue
        day = datetime.fromtimestamp(timestamp, timezone.utc).date().isoformat()
        samples[(location, day)][timestamp] = value  # deduplicate swath overlap
    return {key: float(np.mean(list(times.values()))) for key, times in samples.items()}


def calendar_index(day: str) -> int:
    """Map every year to leap-year month/day, retaining 29 February."""
    return (date(2000, int(day[5:7]), int(day[8:10])) - date(2000, 1, 1)).days


def climatology(daily: dict[tuple[int, str], float], locations: list[int]) -> np.ndarray:
    """366 × N × 7: mean, median, P10, P25, P75, P90, daily count.

    Each sample is a daily mean; the ±15-day window wraps at year boundaries.
    Only original 2007–2024 observations are accepted. Missing values are NaN.
    """
    buckets = defaultdict(list)
    for (location, day), value in daily.items():
        if 2007 <= int(day[:4]) <= 2024 and np.isfinite(value) and 0 <= value <= 100:
            buckets[location].append((calendar_index(day), value))
    output = np.full((366, len(locations), 7), np.nan, dtype=np.float32)
    for point, location in enumerate(locations):
        observed = buckets.get(location, [])
        if not observed:
            continue
        days = np.asarray([item[0] for item in observed], dtype=np.int16)
        values = np.asarray([item[1] for item in observed], dtype=np.float32)
        for target in range(366):
            distance = np.abs(days - target)
            window = values[np.minimum(distance, 366 - distance) <= 15]
            if not len(window):
                continue
            output[target, point, :6] = [float(np.mean(window)), float(np.median(window)),
                *np.percentile(window, [10, 25, 75, 90]).tolist()]
            output[target, point, 6] = len(window)
    return output


def encode_climatology(values: np.ndarray) -> bytes:
    """Little-endian uint16; percentiles in tenths of a percentage point."""
    encoded = np.full(values.shape, 65535, dtype="<u2")
    finite = np.isfinite(values)
    encoded[:, :, :6][finite[:, :, :6]] = np.rint(values[:, :, :6][finite[:, :, :6]] * 10).astype("<u2")
    encoded[:, :, 6][finite[:, :, 6]] = values[:, :, 6][finite[:, :, 6]].astype("<u2")
    return encoded.tobytes(order="C")
