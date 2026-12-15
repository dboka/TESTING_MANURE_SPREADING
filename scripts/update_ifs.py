"""Publish the latest real ECMWF IFS 0.1 degree, 0–7 cm soil-water forecast."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import eccodes
import numpy as np
from ecmwf.opendata import Client
from pyproj import Transformer
from shapely.geometry import box, shape
from shapely.ops import transform, unary_union
from shapely.prepared import prep

from update_snow import ROOT, write_json


OUTPUT = ROOT / "data" / "ifs"
GRID = OUTPUT / "grid.json"
FORECAST = OUTPUT / "forecast.json"
STEPS = list(range(0, 73, 3))
ORIGIN_X, ORIGIN_Y = 823.72, 932.06  # Existing KIRI 1 km lattice in EPSG:3059.


def utc(value: datetime) -> str:
    return value.replace(tzinfo=timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def build_grid() -> dict:
    """Keep every square with positive intersection with Latvia, including edge squares."""
    to_lks = Transformer.from_crs(4326, 3059, always_xy=True).transform
    to_web = Transformer.from_crs(3059, 3857, always_xy=True).transform
    to_geo = Transformer.from_crs(3059, 4326, always_xy=True).transform
    country = json.loads((ROOT / "data" / "municipalities.geojson").read_text(encoding="utf-8"))
    boundary = unary_union([transform(to_lks, shape(f["geometry"])) for f in country["features"]])
    prepared = prep(boundary)
    original = {}
    for source in sorted((ROOT / "data" / "grid_static").glob("*.geojson")):
        features = json.loads(source.read_text(encoding="utf-8"))["features"]
        for feature in features:
            lon, lat = feature["geometry"]["coordinates"][0][0]
            x, y = to_lks(lon, lat)
            key = (round((x - ORIGIN_X) / 1000), round((y - ORIGIN_Y) / 1000))
            if key in original:
                raise ValueError(f"Duplicate KIRI square {key}")
            original[key] = int(feature["properties"]["grid_id"])
    minx, miny, maxx, maxy = boundary.bounds
    points, point_lookup, cells = [], {}, []
    known, edge = set(), 0
    for i in range(math.floor((minx - ORIGIN_X) / 1000) - 1,
                   math.ceil((maxx - ORIGIN_X) / 1000) + 1):
        for j in range(math.floor((miny - ORIGIN_Y) / 1000) - 1,
                       math.ceil((maxy - ORIGIN_Y) / 1000) + 1):
            x, y = ORIGIN_X + i * 1000, ORIGIN_Y + j * 1000
            square = box(x, y, x + 1000, y + 1000)
            if not prepared.intersects(square):
                continue
            clipped = boundary.intersection(square)
            if clipped.area <= 0:
                continue
            polygons = [clipped] if clipped.geom_type == "Polygon" else [
                part for part in getattr(clipped, "geoms", []) if part.geom_type == "Polygon"]
            if not polygons:
                continue
            lon, lat = to_geo(clipped.centroid.x, clipped.centroid.y)
            # ECMWF global 0.1 degree grid begins at 180 E / 90 N.
            key = (round(((lon - 180) % 360) * 10) % 3600, round((90 - lat) * 10))
            if key not in point_lookup:
                point_lookup[key] = len(points)
                points.append(list(key))
            identifier = original.get((i, j))
            if identifier is None:
                edge += 1
                identifier = -edge
            else:
                known.add((i, j))
            rings = []
            for polygon in polygons:
                if polygon.area <= 0:
                    continue
                merc = transform(to_web, polygon)
                rings.append([round(v) for xy in list(merc.exterior.coords)[:-1] for v in xy])
                # Holes are rare, but preserve them so the overlay never paints outside Latvia.
                rings.extend([[round(v) for xy in list(hole.coords)[:-1] for v in xy]
                              for hole in merc.interiors])
            if rings:
                cells.append([identifier, point_lookup[key], rings])
    if known != set(original):
        raise ValueError(f"Existing KIRI grid coverage mismatch: {len(set(original) - known)} cells")
    if len(cells) < 65000 or edge < 100:
        raise ValueError("Latvian border cells were not included")
    signature = hashlib.sha256(json.dumps([points, cells], separators=(",", ":")).encode()).hexdigest()[:16]
    return {"version": 1, "crs": "EPSG:3857", "source_resolution_degrees": 0.1,
            "kiri_grid_m": 1000, "grid_hash": signature, "points": points, "cells": cells,
            "cell_count": len(cells), "existing_cell_count": len(known), "border_only_cell_count": edge,
            "note": "Squares are clipped to the Latvian boundary; extra border squares have negative IDs."}


def publish_grid() -> dict:
    if GRID.exists():
        return json.loads(GRID.read_text(encoding="utf-8"))
    grid = build_grid()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    write_json(GRID, grid)
    return grid


def decode(path: Path, grid: dict, cycle: datetime) -> list[list[int]]:
    points = np.asarray(grid["points"], dtype=np.int64)
    offsets = points[:, 1] * 3600 + points[:, 0]
    series = {}
    with path.open("rb") as stream:
        while (handle := eccodes.codes_grib_new_from_file(stream)) is not None:
            try:
                if (eccodes.codes_get(handle, "shortName") != "vsw" or
                    eccodes.codes_get(handle, "level") != 1 or
                    eccodes.codes_get(handle, "Ni") != 3600 or eccodes.codes_get(handle, "Nj") != 1801 or
                    eccodes.codes_get(handle, "latitudeOfFirstGridPointInDegrees") != 90 or
                    eccodes.codes_get(handle, "longitudeOfFirstGridPointInDegrees") != 180 or
                    eccodes.codes_get(handle, "jScansPositively") != 0 or
                    eccodes.codes_get(handle, "dataDate") != int(cycle.strftime("%Y%m%d")) or
                    eccodes.codes_get(handle, "dataTime") != int(cycle.strftime("%H")) * 100):
                    raise ValueError("Unexpected IFS GRIB field or grid")
                step = int(eccodes.codes_get(handle, "endStep"))
                if step not in STEPS or step in series:
                    raise ValueError(f"Unexpected or duplicate IFS step {step}")
                values = eccodes.codes_get_values(handle)[offsets]
                valid = np.isfinite(values) & (values >= 0) & (values <= 1)
                packed = np.full(len(points), -1, dtype=np.int16)
                packed[valid] = np.rint(values[valid] * 1000).astype(np.int16)
                series[step] = packed.tolist()  # tenths of volumetric percent
            finally:
                eccodes.codes_release(handle)
    if set(series) != set(STEPS):
        raise ValueError(f"Incomplete IFS forecast: {sorted(series)}")
    if any(sum(value >= 0 for value in series[step]) < len(points) * 0.9 for step in STEPS):
        raise ValueError("Too many missing IFS values over Latvia")
    return [series[step] for step in STEPS]


def update() -> None:
    grid = publish_grid()
    client = Client(source="ecmwf", model="ifs", resol="0p1")
    cycle = client.latest(type="fc", stream="oper", levtype="sol", levelist=1,
                          param="vsw", step=72)
    if cycle is None:
        raise RuntimeError("No complete ECMWF IFS cycle is currently available")
    cycle_text = utc(cycle)
    if FORECAST.exists():
        previous = json.loads(FORECAST.read_text(encoding="utf-8"))
        if (previous.get("cycle_utc") == cycle_text and previous.get("grid_hash") == grid["grid_hash"]
            and previous.get("steps_hours") == STEPS and
            len(previous.get("values_tenths_percent", [])) == len(STEPS)):
            print(f"IFS already current: {cycle_text}", flush=True)
            return
    with tempfile.TemporaryDirectory(prefix="ifs_", dir=OUTPUT) as folder:
        source = Path(folder) / "vsw.grib2"
        client.retrieve(date=cycle.strftime("%Y%m%d"), time=cycle.strftime("%H"),
                        type="fc", stream="oper", levtype="sol", levelist=1,
                        param="vsw", step=STEPS, target=str(source))
        series = decode(source, grid, cycle)
        payload = {"version": 1, "model": "IFS", "source": "ECMWF Open Data",
                   "parameter": "vsw", "levtype": "sol", "levelist": 1,
                   "depth_cm": [0, 7], "source_resolution_degrees": 0.1,
                   "display_grid_m": 1000, "display_method": "nearest original 0.1 degree grid point; no physical downscaling",
                   "unit": "0.1 volumetric percent", "nodata": -1,
                   "cycle_utc": cycle_text, "updated_at_utc": utc(datetime.now(timezone.utc)),
                   "steps_hours": STEPS, "valid_times_utc": [utc(cycle + timedelta(hours=step)) for step in STEPS],
                   "grid_path": "data/ifs/grid.json", "grid_hash": grid["grid_hash"],
                   "point_count": len(grid["points"]), "values_tenths_percent": series}
        target = Path(folder) / "forecast.json"
        write_json(target, payload)
        target.replace(FORECAST)
        print(f"IFS {cycle_text}: {len(STEPS)} steps, {len(grid['points'])} native points, "
              f"{grid['cell_count']} clipped Latvian squares", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--grid-only", action="store_true")
    args = parser.parse_args()
    if args.grid_only:
        result = publish_grid()
        print(f"IFS grid: {result['cell_count']} squares, "
              f"{result['border_only_cell_count']} additional border squares", flush=True)
    else:
        update()
