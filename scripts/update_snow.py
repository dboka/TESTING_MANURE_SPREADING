"""Download LVĢMC snow depth and build compact static data for KIRI cells.

Run from the project root: python scripts/update_snow.py
For an already downloaded CSV: python scripts/update_snow.py --input data/source/lvgmc_snow_depth_latest.csv
"""

from __future__ import annotations

import argparse
import hashlib
import json
import tempfile
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

import numpy as np
import pandas as pd
import requests
from pyproj import Transformer
from scipy.spatial import cKDTree
from shapely.geometry import shape

from snow_history import archive_version


ROOT = Path(__file__).resolve().parents[1]
SOURCE_URL = ("https://data.gov.lv/dati/dataset/76c7e3fe-2a07-4164-a391-9bca8e039992/"
              "resource/a81e718a-e2c9-4932-b1fa-52b066589bcd/download/sd.csv")
SOURCE_PATH = ROOT / "data" / "source" / "lvgmc_snow_depth_latest.csv"
OUTPUT = ROOT / "data" / "snow"


def write_json(path: Path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    temporary.replace(path)


def download_csv() -> tuple[Path | None, str | None]:
    previous = OUTPUT / "forecast.json"
    last_modified = json.loads(previous.read_text(encoding="utf-8")).get("source_last_modified") if previous.exists() else None
    headers = {"If-Modified-Since": last_modified} if last_modified else {}
    response = requests.get(SOURCE_URL, headers=headers, timeout=90)
    if response.status_code == 304:
        return None, last_modified
    response.raise_for_status()
    if not response.content.startswith(b"\xef\xbb\xbfLat,Lon,Value,Param,Datetime"):
        raise ValueError("LVĢMC CSV header is unexpected; existing data was kept")
    SOURCE_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = SOURCE_PATH.with_suffix(".csv.download")
    temporary.write_bytes(response.content)
    return temporary, response.headers.get("Last-Modified")


def load_hourly_csv(path: Path):
    frame = pd.read_csv(path, encoding="utf-8-sig", dtype={"Param": "string"})
    required = {"Lat", "Lon", "Value", "Param", "Datetime"}
    if not required.issubset(frame.columns) or set(frame.Param.dropna()) != {"sd"}:
        raise ValueError("Unexpected snow depth CSV fields or parameter")
    frame["Value"] = pd.to_numeric(frame.Value, errors="coerce")
    if frame[["Lat", "Lon", "Param", "Datetime"]].isna().any().any() or \
       not np.isfinite(frame[["Lat", "Lon"]].to_numpy(dtype=float)).all() or \
       not np.isfinite(frame.Value.dropna().to_numpy(dtype=float)).all() or \
       (frame.Value.dropna() < -1).any() or frame.Value.isna().mean() > 0.01:
        raise ValueError("Missing or invalid forecast values")
    if not frame.Lat.between(-90, 90).all() or not frame.Lon.between(-180, 180).all():
        raise ValueError("Forecast coordinates are outside valid latitude/longitude ranges")
    frame["Datetime"] = pd.to_datetime(frame.Datetime, utc=True, errors="raise")
    if frame.duplicated(["Lat", "Lon", "Datetime"]).any():
        raise ValueError("Duplicate point/hour records")
    history_frame = frame
    hours = sorted(frame.Datetime.unique())
    if not hours:
        raise ValueError("Empty forecast")
    # Keep only the initial contiguous hourly part; never treat 3-hour samples
    # later in the nine-day forecast as hourly coverage.
    hourly = [hours[0]]
    for candidate in hours[1:]:
        if candidate - hourly[-1] != pd.Timedelta(hours=1):
            break
        hourly.append(candidate)
    if len(hourly) < 12:
        raise ValueError("Too few consecutive hourly forecast values")
    frame = frame[frame.Datetime.isin(hourly)].copy()
    # LVĢMC occasionally emits a small negative depth near zero. Preserve it
    # in the raw history, but render the physically meaningful 0 cm on the map.
    frame.loc[frame.Value < 0, "Value"] = 0
    matrix = frame.pivot(index=["Lat", "Lon"], columns="Datetime", values="Value").reindex(columns=hourly)
    point_coords = np.asarray(matrix.index.tolist(), dtype=float)
    values = matrix.to_numpy(dtype=float)
    if np.isnan(values).mean() > 0.01 or np.isnan(values).mean(axis=0).max() > 0.01:
        raise ValueError("Too many missing hourly snow forecast values")
    values_tenths = np.where(np.isnan(values), -1, np.rint(values * 10)).astype(np.int16)
    if np.nanmax(np.abs(values * 10 - np.rint(values * 10))) > 1e-6:
        raise ValueError("Snow depths are not representable in 0.1 cm units")
    if len(point_coords) < 1000:
        raise ValueError("Forecast point coverage is unexpectedly small")
    return history_frame, point_coords, values_tenths, hourly


def build_cell_mapping(point_coords: np.ndarray, point_layout_hash: str, target: Path):
    project = Transformer.from_crs(4326, 3059, always_xy=True)
    mercator = Transformer.from_crs(4326, 3857, always_xy=True)
    px, py = project.transform(point_coords[:, 1], point_coords[:, 0])
    tree = cKDTree(np.column_stack([px, py]))
    nearest_point_distances = tree.query(np.column_stack([px, py]), k=2)[0][:, 1]
    cell_distances = []
    cell_count = 0
    render_cells = []
    for source in sorted((ROOT / "data" / "grid_static").glob("*.geojson")):
        data = json.loads(source.read_text(encoding="utf-8"))
        ids = []
        centroids = []
        for feature in data["features"]:
            ids.append(str(feature["properties"]["grid_id"]))
            center = shape(feature["geometry"]).centroid
            centroids.append((center.x, center.y))
        lon, lat = np.asarray(centroids).T
        x, y = project.transform(lon, lat)
        distances, point_indexes = tree.query(np.column_stack([x, y]))
        mapping = {cell_id: [int(index), round(float(distance))]
                   for cell_id, index, distance in zip(ids, point_indexes, distances)}
        write_json(target / "cell_points" / f"{source.stem}.json", {
            "point_layout_hash": point_layout_hash, "cells": mapping,
        })
        for feature, cell_id, point_index in zip(data["features"], ids, point_indexes):
            ring = feature["geometry"]["coordinates"][0]
            # All KIRI 1 km cells are quadrilaterals; the fifth coordinate
            # closes the ring and need not be repeated in the compact file.
            if feature["geometry"]["type"] != "Polygon" or len(ring) != 5:
                raise ValueError(f"Unexpected grid geometry in {source}: {cell_id}")
            projected = [mercator.transform(lon, lat) for lon, lat in ring[:4]]
            flat = [round(value) for pair in projected for value in pair]
            render_cells.append([int(cell_id), int(point_index), *flat])
        cell_distances.extend(distances.tolist())
        cell_count += len(ids)
    write_json(target / "cell_geometry.json", {
        "crs": "EPSG:3857", "point_layout_hash": point_layout_hash, "cells": render_cells,
    })
    return {
        "cell_count": cell_count,
        "forecast_point_spacing_m_median": round(float(np.median(nearest_point_distances))),
        "cell_to_point_distance_m_median": round(float(np.median(cell_distances))),
        "cell_to_point_distance_m_p95": round(float(np.quantile(cell_distances, 0.95))),
        "cell_to_point_distance_m_max": round(float(np.max(cell_distances))),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, help="Use a local CSV rather than download")
    args = parser.parse_args()
    downloaded = not args.input
    if args.input:
        source = args.input
        previous = OUTPUT / "forecast.json"
        last_modified = (
            json.loads(previous.read_text(encoding="utf-8")).get("source_last_modified")
            if source.resolve() == SOURCE_PATH.resolve() and previous.exists() else None
        )
    else:
        source, last_modified = download_csv()
        if source is None:
            print("Snow source unchanged", flush=True)
            return
    try:
        history_frame, point_coords, values, hours = load_hourly_csv(source)
        source_sha256 = hashlib.sha256(source.read_bytes()).hexdigest()
        previous_path = OUTPUT / "forecast.json"
        previous = json.loads(previous_path.read_text(encoding="utf-8")) if previous_path.exists() else {}
        downloaded_at = datetime.fromtimestamp(source.stat().st_mtime, timezone.utc).isoformat(
            timespec="seconds"
        ).replace("+00:00", "Z")
        version, archived = archive_version(
            history_frame, source_sha256, last_modified, downloaded_at, OUTPUT / "history"
        )
        if source_sha256 == previous.get("source_sha256"):
            print("Forecast unchanged; history and published map retained", flush=True)
            return

        point_layout_hash = hashlib.sha256(point_coords.tobytes()).hexdigest()[:16]
        layout_root = f"layouts/{point_layout_hash}"
        layout_dir = OUTPUT / layout_root
        layout_complete = (layout_dir / "cell_geometry.json").exists() and \
            (layout_dir / "audit.json").exists() and \
            len(list((layout_dir / "cell_points").glob("*.json"))) == 43
        with tempfile.TemporaryDirectory(prefix=".snow_build_", dir=OUTPUT) as temporary_dir:
            staging = Path(temporary_dir)
            if OUTPUT.resolve() not in staging.resolve().parents:
                raise ValueError("Build directory is outside the snow data folder")
            if layout_complete:
                mapping_audit = json.loads((layout_dir / "audit.json").read_text(encoding="utf-8"))
            else:
                mapping_audit = build_cell_mapping(point_coords, point_layout_hash, staging)
                write_json(staging / "audit.json", mapping_audit)
            write_json(staging / "forecast.json", {
                "source": SOURCE_URL,
                "source_sha256": source_sha256,
                "source_last_modified": last_modified,
                "version_time_utc": version["version_time_utc"],
                "downloaded_at_utc": downloaded_at,
                "source_updated_at_utc": version["version_time_utc"],
                "first_hour_utc": hours[0].isoformat().replace("+00:00", "Z"),
                "last_hour_utc": hours[-1].isoformat().replace("+00:00", "Z"),
                "hours": [hour.isoformat().replace("+00:00", "Z") for hour in hours],
                "unit": "0.1 cm",
                "point_layout_hash": point_layout_hash,
                "layout_root": layout_root,
                "points": [[round(float(lat), 3), round(float(lon), 3), row.tolist()]
                           for (lat, lon), row in zip(point_coords, values)],
                "audit": mapping_audit,
            })
            if not layout_complete:
                destination = layout_dir / "cell_points"
                destination.mkdir(parents=True, exist_ok=True)
                for mapping in (staging / "cell_points").glob("*.json"):
                    mapping.replace(destination / mapping.name)
                (staging / "cell_geometry.json").replace(layout_dir / "cell_geometry.json")
                (staging / "audit.json").replace(layout_dir / "audit.json")
            if downloaded:
                source.replace(SOURCE_PATH)
            (staging / "forecast.json").replace(previous_path)
        config = OUTPUT / "config.json"
        if not config.exists():
            write_json(config, {"warning_threshold_cm": 2, "stale_after_hours": 24})
        print("archived", archived, "points", len(point_coords), "hourly_hours", len(hours),
              "first", hours[0], "last", hours[-1], flush=True)
        print(mapping_audit, flush=True)
    finally:
        if downloaded:
            source.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
