"""Publish the latest complete ECMWF IFS 0.1-degree layer-1 soil moisture forecast.

The GRIB2 download stays temporary. The committed JSON retains native grid-point
values and a nearest-point lookup for the existing KIRI cells, without downscaling.
"""

from __future__ import annotations

import argparse
import json
import os
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import eccodes
import numpy as np
from ecmwf.opendata import Client
from pyproj import Transformer


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "data/ifs/forecast.json"
GEOMETRY = ROOT / "data/snow/layouts/883834b29bdbe28c/cell_geometry.json"
STEPS = tuple(range(0, 73, 3))
NI = 3600
NJ = 1801


def cell_mapping() -> tuple[dict, np.ndarray, np.ndarray]:
    geometry = json.loads(GEOMETRY.read_text(encoding="utf-8"))
    cells = geometry["cells"]
    if geometry["crs"] != "EPSG:3857" or len(cells) != 64579:
        raise ValueError("Unexpected KIRI cell geometry")
    x = np.array([sum(cell[2:10:2]) / 4 for cell in cells])
    y = np.array([sum(cell[3:10:2]) / 4 for cell in cells])
    lon, lat = Transformer.from_crs(3857, 4326, always_xy=True).transform(x, y)
    row = np.rint((90 - lat) * 10).astype(np.int32)
    col = np.rint(np.mod(lon - 180, 360) * 10).astype(np.int32) % NI
    if not (np.all((0 <= row) & (row < NJ)) and np.all((0 <= col) & (col < NI))):
        raise ValueError("KIRI cells are outside the ECMWF grid")
    indexes, inverse = np.unique(row * NI + col, return_inverse=True)
    return geometry, indexes, inverse


def read_grib(path: Path, indexes: np.ndarray, cycle: datetime) -> list[list[int | None]]:
    values_by_step: dict[int, list[int | None]] = {}
    with path.open("rb") as stream:
        while (handle := eccodes.codes_grib_new_from_file(stream)) is not None:
            try:
                get = lambda key: eccodes.codes_get(handle, key)
                step = int(get("step"))
                if (get("shortName") != "vsw" or get("typeOfLevel") != "soilLayer" or
                    get("level") != 1 or get("units") != "m**3 m**-3" or
                    get("gridType") != "regular_ll" or get("Ni") != NI or get("Nj") != NJ or
                    abs(get("iDirectionIncrementInDegrees") - 0.1) > 1e-6 or
                    abs(get("jDirectionIncrementInDegrees") - 0.1) > 1e-6 or
                    get("latitudeOfFirstGridPointInDegrees") != 90 or
                    get("longitudeOfFirstGridPointInDegrees") != 180 or
                    get("iScansNegatively") != 0 or get("jScansPositively") != 0 or
                    get("date") != int(cycle.strftime("%Y%m%d")) or
                    get("time") != cycle.hour * 100 or step not in STEPS or
                    step in values_by_step):
                    raise ValueError(f"Unexpected IFS GRIB field at step {step}")
                raw = np.asarray(eccodes.codes_get_double_elements(handle, "values", indexes.tolist()))
                valid = np.isfinite(raw) & (raw > 0) & (raw <= 1)
                values_by_step[step] = [int(round(v * 1000)) if good else None
                                        for v, good in zip(raw, valid)]
            finally:
                eccodes.codes_release(handle)
    if set(values_by_step) != set(STEPS):
        raise ValueError(f"Incomplete IFS forecast: {sorted(values_by_step)}")
    return [values_by_step[step] for step in STEPS]


def build_payload(geometry: dict, indexes: np.ndarray, inverse: np.ndarray,
                  by_step: list[list[int | None]], cycle: datetime) -> dict:
    # A model sea/undefined value is zero or missing, never a 0% soil reading.
    for step, values in zip(STEPS, by_step):
        valid = np.fromiter((value is not None for value in values), dtype=bool)
        if valid[inverse].mean() < 0.8:
            raise ValueError(f"Too few valid land cells at +{step} h")
    points = []
    for i, index in enumerate(indexes):
        row, col = divmod(int(index), NI)
        longitude = (180 + col / 10) % 360
        if longitude > 180:
            longitude -= 360
        points.append([round(90 - row / 10, 1), round(longitude, 1),
                       [values[i] for values in by_step]])
    now = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    return {
        "version": 1, "model": "ECMWF IFS", "parameter": "vsw", "level": 1,
        "depth_cm": [0, 7], "unit": "m3/m3", "resolution_deg": 0.1,
        "sampling": "nearest model grid point; no physical downscaling",
        "cycle_utc": cycle.isoformat(timespec="seconds").replace("+00:00", "Z"),
        "updated_at_utc": now,
        "hours": [(cycle + timedelta(hours=step)).isoformat(timespec="seconds").replace("+00:00", "Z")
                  for step in STEPS],
        "steps": list(STEPS), "geometry_path": str(GEOMETRY.relative_to(ROOT)).replace("\\", "/"),
        "point_layout_hash": geometry["point_layout_hash"], "cell_count": len(inverse),
        "point_count": len(points), "cell_point_indices": inverse.tolist(), "points": points,
        "nodata": None, "value_scale": 0.001,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true", help="Re-download an already published cycle")
    args = parser.parse_args()
    client = Client(source="ecmwf", model="ifs", resol="0p1",
                    maximum_retries=3, retry_after=20)
    latest = client.latest(stream="oper", type="fc", step=72, param="vsw",
                           levtype="sol", levelist=1)
    if latest is None:
        raise RuntimeError("No complete ECMWF IFS cycle is available")
    cycle = latest.replace(tzinfo=timezone.utc)
    old = json.loads(OUTPUT.read_text(encoding="utf-8")) if OUTPUT.exists() else {}
    if not args.force and old.get("cycle_utc") == cycle.isoformat(timespec="seconds").replace("+00:00", "Z"):
        print(f"IFS cycle {old['cycle_utc']} unchanged")
        return
    geometry, indexes, inverse = cell_mapping()
    with tempfile.TemporaryDirectory(prefix="kiri_ifs_") as temporary:
        grib = Path(temporary) / "ifs-vsw-layer1.grib2"
        client.retrieve(date=cycle.strftime("%Y-%m-%d"), time=cycle.hour,
                        stream="oper", type="fc", step=list(STEPS), param="vsw",
                        levtype="sol", levelist=1, target=str(grib))
        by_step = read_grib(grib, indexes, cycle)
    payload = build_payload(geometry, indexes, inverse, by_step, cycle)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=OUTPUT.parent,
                                     suffix=".tmp", delete=False) as stream:
        temporary_path = Path(stream.name)
        json.dump(payload, stream, ensure_ascii=False, separators=(",", ":"))
    try:
        os.replace(temporary_path, OUTPUT)
    finally:
        temporary_path.unlink(missing_ok=True)
    print(f"Published IFS {payload['cycle_utc']}: {payload['point_count']} points, "
          f"{payload['cell_count']} cells, {len(STEPS)} steps")


if __name__ == "__main__":
    main()
