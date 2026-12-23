"""Publish compact LVĢMC precipitation totals on the KIRI grid."""

from __future__ import annotations

import argparse
import hashlib
import json
import tempfile
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from update_snow import ROOT, build_cell_mapping, write_json


SOURCE_URL = ("https://data.gov.lv/dati/dataset/76c7e3fe-2a07-4164-a391-9bca8e039992/"
              "resource/26130597-5c83-4e9c-a75a-ef448ea1e9fe/download/tp.csv")
OUTPUT = ROOT / "data" / "precipitation" / "forecast.json"
PERIODS = (24, 48, 72, 120)


def nanosecond_times(hours):
    # pandas 3 may store DatetimeIndex values in microseconds. Convert
    # explicitly before interval arithmetic, which uses nanoseconds.
    return hours.to_numpy(dtype="datetime64[ns]").astype(np.int64)


def load_forecast(path: Path):
    frame = pd.read_csv(path, encoding="utf-8-sig", dtype={"Param": "string"})
    if set(frame.columns) != {"Lat", "Lon", "Value", "Param", "Datetime"} or set(frame.Param.dropna()) != {"tp"}:
        raise ValueError("Unexpected precipitation CSV columns or parameter")
    frame["Value"] = pd.to_numeric(frame.Value, errors="coerce")
    if frame[["Lat", "Lon", "Value", "Param", "Datetime"]].isna().any().any():
        raise ValueError("Missing precipitation records")
    if not np.isfinite(frame[["Lat", "Lon", "Value"]].to_numpy(dtype=float)).all() or \
       (frame.Value < 0).any() or not frame.Lat.between(-90, 90).all() or \
       not frame.Lon.between(-180, 180).all():
        raise ValueError("Invalid precipitation values or coordinates")
    frame["Datetime"] = pd.to_datetime(frame.Datetime, utc=True, errors="raise")
    if frame.duplicated(["Lat", "Lon", "Datetime"]).any():
        raise ValueError("Duplicate precipitation point/time")
    hours = pd.DatetimeIndex(sorted(frame.Datetime.unique()))
    gaps = np.diff(nanosecond_times(hours)) / 3_600_000_000_000
    if len(hours) < 80 or not set(gaps).issubset({1, 3}) or \
       np.any(gaps[:55] != 1) or np.any(np.diff(gaps) < 0):
        raise ValueError("Unexpected hourly / three-hour forecast steps")
    matrix = frame.pivot(index=["Lat", "Lon"], columns="Datetime", values="Value").reindex(columns=hours)
    coords = np.asarray(matrix.index.tolist(), dtype=np.float64)
    values = matrix.to_numpy(dtype=np.float64)
    if len(coords) < 1000 or np.isnan(values).any():
        raise ValueError("Incomplete precipitation grid or time series")
    return coords, hours, values


def totals(hours, values, start):
    # Each valid time closes the preceding interval. After the hourly section
    # the source samples every three hours; extrapolating its 1 h amount over
    # that interval is an estimate, never presented as an exact observation.
    interval_ends = nanosecond_times(hours)
    durations = np.r_[1, np.diff(interval_ends) / 3_600_000_000_000]
    if not set(durations).issubset({1, 3}):
        raise ValueError("Unsupported precipitation interval")
    interval_starts = interval_ends - (durations * 3_600_000_000_000).astype(np.int64)
    start_ns = pd.Timestamp(start).value
    results = []
    for period in PERIODS:
        end_ns = start_ns + period * 3_600_000_000_000
        overlap = np.maximum(0, np.minimum(interval_ends, end_ns) - np.maximum(interval_starts, start_ns)) / 3_600_000_000_000
        if overlap.sum() < period - 1e-8:
            raise ValueError(f"Incomplete {period} h precipitation coverage")
        result = values @ overlap
        results.append(np.rint(result * 10).astype(np.int32))
    return np.column_stack(results)


def hourly_forecast(hours, values):
    """Retain real contiguous hourly samples; never invent hours in the 3 h tail."""
    gaps = np.diff(nanosecond_times(hours)) / 3_600_000_000_000
    discontinuities = np.flatnonzero(gaps != 1)
    count = int(discontinuities[0] + 1) if len(discontinuities) else len(hours)
    if count < 12:
        raise ValueError("Too few consecutive hourly precipitation samples")
    return hours[:count], np.rint(values[:, :count] * 10).astype(np.int32)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path)
    parser.add_argument("--now", help="UTC evaluation time for reproducible builds")
    args = parser.parse_args()
    previous = json.loads(OUTPUT.read_text(encoding="utf-8")) if OUTPUT.exists() else {}
    if args.input:
        source = args.input
        last_modified = None
    else:
        has_hourly = bool(previous.get("hours") and previous.get("hourly_points"))
        headers = {"If-Modified-Since": previous["source_last_modified"]} if previous.get("source_last_modified") and has_hourly else {}
        response = requests.get(SOURCE_URL, headers=headers, timeout=90)
        if response.status_code == 304:
            print("Precipitation source unchanged")
            return
        response.raise_for_status()
        if not response.content.startswith(b"\xef\xbb\xbfLat,Lon,Value,Param,Datetime"):
            raise ValueError("Unexpected LVĢMC precipitation CSV header")
        last_modified = response.headers.get("Last-Modified")
        source = ROOT / "data" / "source" / "lvgmc_precipitation_latest.csv.download"
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_bytes(response.content)
    try:
        sha = hashlib.sha256(source.read_bytes()).hexdigest()
        if sha == previous.get("source_sha256") and previous.get("hours") and previous.get("hourly_points"):
            print("Precipitation source hash unchanged")
            return
        coords, hours, values = load_forecast(source)
        now = pd.Timestamp(args.now) if args.now else pd.Timestamp.now(tz="UTC")
        if now.tzinfo is None:
            raise ValueError("--now must include UTC offset")
        start = now.tz_convert("UTC").ceil("h")
        if start < hours[0] or start + pd.Timedelta(hours=max(PERIODS)) > hours[-1]:
            raise ValueError("Forecast does not cover the next 120 complete hours")
        amounts = totals(hours, values, start)
        hourly_hours, hourly_values = hourly_forecast(hours, values)
        layout_hash = hashlib.sha256(coords.tobytes()).hexdigest()[:16]
        layout = ROOT / "data" / "snow" / "layouts" / layout_hash
        if not (layout / "cell_geometry.json").exists():
            with tempfile.TemporaryDirectory(prefix=".precip_layout_", dir=layout.parent) as temp:
                staged = Path(temp)
                audit = build_cell_mapping(coords, layout_hash, staged)
                write_json(staged / "audit.json", audit)
                layout.mkdir(exist_ok=True)
                for item in staged.iterdir():
                    item.replace(layout / item.name)
        if last_modified:
            issued = parsedate_to_datetime(last_modified).astimezone(timezone.utc)
        else:
            issued = datetime.fromtimestamp(source.stat().st_mtime, timezone.utc)
        updated = datetime.now(timezone.utc)
        iso = lambda value: value.isoformat(timespec="seconds").replace("+00:00", "Z")
        payload = {
            "parameter": "tp", "unit": "0.1 mm", "source": SOURCE_URL,
            "source_sha256": sha, "source_last_modified": last_modified,
            "issued_at_utc": iso(issued), "updated_at_utc": iso(updated),
            "start_utc": iso(start.to_pydatetime()),
            "periods_hours": list(PERIODS), "point_layout_hash": layout_hash,
            "geometry_path": f"data/snow/layouts/{layout_hash}/cell_geometry.json",
            "point_count": len(coords),
            "points": amounts.tolist(),
            "hours": [iso(hour.to_pydatetime()) for hour in hourly_hours],
            "hourly_points": hourly_values.tolist(),
            "hourly_value_description": "Precipitation amount for the hour ending at the valid time, in 0.1 mm",
            "method": "Hourly amount multiplied by interval overlap; three-hour samples are estimates",
            "three_hour_estimate_from_utc": iso(hours[np.flatnonzero(np.diff(nanosecond_times(hours)) / 3_600_000_000_000 == 3)[0] + 1].to_pydatetime()),
        }
        write_json(OUTPUT, payload)
        print(f"Precipitation updated: {len(coords)} points, {start}, source {issued}")
    finally:
        if not args.input:
            source.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
