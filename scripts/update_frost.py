"""Backfill and update 15 cm daily soil temperature from CLIDATA.

Six real TPT15A stations drive an IDW p=2 surface on the existing KIRI cells.
The TESTRGX duplicate stays in the source CSV but is excluded from surfaces.
"""

from __future__ import annotations

import calendar
import csv
import hashlib
import json
import os
import sqlite3
import tempfile
import zlib
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import oracledb
from pyproj import Transformer


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "data" / "frost"
START = date(2026, 8, 1)
RIGA = ZoneInfo("Europe/Riga")
POWER = 2
REAL_IDS = {"RIDM99MS", "RIDO99MS", "RILP99PA", "RIPR99PA", "RISI99PA", "RIST99PA"}


def load_credentials():
    candidates = (
        ROOT / ".env",
        ROOT.parent / "MESLI_PROJECT" / "TPT15" / ".env",
        ROOT.parent / "MESLI_PROJECT" / "KIRI" / "GRID_SAGATAVE" / ".env",
    )
    for path in candidates:
        if not path.is_file():
            continue
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
        break
    user = os.getenv("CLIDATA_ORACLE_USER") or os.getenv("CLIDATA_USER")
    password = os.getenv("CLIDATA_ORACLE_PASSWORD") or os.getenv("CLIDATA_PASSWORD")
    dsn = os.getenv("CLIDATA_ORACLE_DSN") or os.getenv("CLIDATA_DSN")
    if not all((user, password, dsn)):
        raise RuntimeError("CLIDATA credentials are unavailable")
    client = os.getenv("CLIDATA_ORACLE_INSTANTCLIENT")
    if client:
        try:
            oracledb.init_oracle_client(lib_dir=client)
        except Exception:
            pass
    return user, password, dsn


def months_through(last: date):
    year, month = START.year, START.month
    while (year, month) <= (last.year, last.month):
        yield year, month
        month += 1
        if month == 13:
            year, month = year + 1, 1


def download_rows(last: date):
    user, password, dsn = load_credentials()
    rows = []
    ids = set()
    with oracledb.connect(user=user, password=password, dsn=dsn) as connection, connection.cursor() as cursor:
        for year, month in months_through(last):
            cursor.execute(
                "SELECT * FROM CLIDATA.RDATA WHERE YEAR=:year AND MONTH=:month "
                "AND EG_EL_ABBREVIATION='TPT15A' ORDER BY EG_GH_ID, TIME",
                year=str(year), month=f"{month:02d}",
            )
            columns = [item[0].upper() for item in cursor.description]
            for record in cursor:
                source = dict(zip(columns, record))
                ident = str(source["EG_GH_ID"]).strip()
                if str(source["TIME"]).strip() != "AVG":
                    raise ValueError(f"Unexpected TPT15A time slot for {ident}")
                ids.add(ident)
                for day in range(1, calendar.monthrange(year, month)[1] + 1):
                    observed = date(year, month, day)
                    if observed > last:
                        break
                    value = source.get(f"VAL{day:02d}")
                    if value is None:
                        continue
                    rows.append({
                        "station_id": ident, "date": observed.isoformat(), "value_c": float(value),
                        "time": "AVG", "regular": str(source.get("REGULAR") or "").strip(),
                        "fi": str(source.get(f"FI{day:02d}") or "").strip(),
                        "fii": str(source.get(f"FII{day:02d}") or "").strip(),
                        "validation": str(source.get("VALIDATION") or "").strip(),
                        "is_test_station": ident.upper().startswith("TEST"),
                        "use_for_interpolation": ident in REAL_IDS,
                    })
        if not REAL_IDS.issubset(ids):
            raise ValueError(f"Expected six real TPT15A stations; found {sorted(ids)}")
        params = {f"id{i}": ident for i, ident in enumerate(sorted(ids))}
        placeholders = ",".join(f":id{i}" for i in range(len(params)))
        params["target"] = datetime.combine(last, time.min)
        cursor.execute(
            "SELECT GH_ID, NAME, GAUSS1, GAUSS2, ELEVATION, BEGIN_DATE "
            f"FROM CLIDATA.GEOGRAPHY WHERE GH_ID IN ({placeholders}) "
            "AND BEGIN_DATE <= :target AND END_DATE >= :target "
            "ORDER BY GH_ID, BEGIN_DATE DESC", params,
        )
        geography = {}
        for ident, name, x, y, elevation, _began in cursor:
            geography.setdefault(str(ident).strip(), (str(name).strip(), float(x), float(y), float(elevation)))
    if not REAL_IDS.issubset(geography):
        raise ValueError("Missing current coordinates for one or more real stations")
    if len({(row["station_id"], row["date"]) for row in rows}) != len(rows):
        raise ValueError("Duplicate station/date observation")
    if any(not np.isfinite(row["value_c"]) or not -40 <= row["value_c"] <= 40 for row in rows):
        raise ValueError("Invalid soil temperature")
    rows.sort(key=lambda row: (row["date"], row["station_id"]))
    to_lonlat = Transformer.from_crs(3059, 4326, always_xy=True)
    stations = {}
    for ident, (name, x, y, elevation) in geography.items():
        lon, lat = to_lonlat.transform(x, y)
        stations[ident] = {
            "id": ident, "name": name, "lat": round(lat, 6), "lon": round(lon, 6),
            "x_lks92": x, "y_lks92": y, "elevation_m": elevation,
            "is_test_station": ident.upper().startswith("TEST"),
        }
    return rows, stations


def grid_geometry():
    forecast = json.loads((ROOT / "data" / "snow" / "forecast.json").read_text(encoding="utf-8"))
    base = ROOT / "data" / "snow"
    path = base / forecast.get("layout_root", "") / "cell_geometry.json"
    geometry = json.loads(path.read_text(encoding="utf-8"))
    cells = geometry["cells"]
    ids = [int(cell[0]) for cell in cells]
    if len(ids) != 64579 or len(set(ids)) != len(ids):
        raise ValueError("The KIRI 1 km cell geometry has changed unexpectedly")
    centroids = np.array([[(cell[2] + cell[4] + cell[6] + cell[8]) / 4,
                           (cell[3] + cell[5] + cell[7] + cell[9]) / 4] for cell in cells])
    project = Transformer.from_crs(3857, 3059, always_xy=True)
    x, y = project.transform(centroids[:, 0], centroids[:, 1])
    return ids, np.column_stack([x, y]), geometry["point_layout_hash"]


def municipality_cells(ids):
    by_id = {ident: index for index, ident in enumerate(ids)}
    result = {}
    seen = set()
    for source in sorted((ROOT / "data" / "grid_static").glob("*.geojson")):
        data = json.loads(source.read_text(encoding="utf-8"))
        cell_ids = [int(feature["properties"]["grid_id"]) for feature in data["features"]]
        if any(ident not in by_id for ident in cell_ids):
            raise ValueError(f"Municipality grid not in the map geometry: {source.name}")
        seen.update(cell_ids)
        result[source.stem] = cell_ids
    if len(result) != 43 or seen != set(ids):
        raise ValueError("Municipality grids do not cover the same cells as the frost map")
    return result


def create_schema(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS stations (
      station_id TEXT PRIMARY KEY, name TEXT NOT NULL, lat REAL NOT NULL, lon REAL NOT NULL,
      x_lks92 REAL NOT NULL, y_lks92 REAL NOT NULL, elevation_m REAL, is_test_station INTEGER NOT NULL
    );
    CREATE TABLE IF NOT EXISTS observations (
      station_id TEXT NOT NULL, observed_date TEXT NOT NULL, value_c REAL NOT NULL,
      regular TEXT, fi TEXT, fii TEXT, validation TEXT,
      PRIMARY KEY(station_id, observed_date)
    );
    CREATE TABLE IF NOT EXISTS surfaces (
      observed_date TEXT PRIMARY KEY, station_count INTEGER NOT NULL,
      grid_layout_hash TEXT NOT NULL, source_hash TEXT NOT NULL,
      min_c REAL NOT NULL, max_c REAL NOT NULL, values_milli_zlib BLOB NOT NULL
    );
    """)


def idw_surface(targets, stations, station_values, cache):
    used = tuple(sorted(station_values))
    if used not in cache:
        points = np.array([(stations[ident]["x_lks92"], stations[ident]["y_lks92"]) for ident in used])
        distances = np.linalg.norm(targets[:, None, :] - points[None, :, :], axis=2)
        safe = np.maximum(distances, 1e-8)
        weights = safe ** -POWER
        weights /= weights.sum(axis=1, keepdims=True)
        cache[used] = (weights.astype(np.float32), distances.min(axis=1))
    weights, nearest = cache[used]
    values = np.array([station_values[ident] for ident in used], dtype=np.float32)
    predicted = weights @ values
    if not np.all(np.isfinite(predicted)) or np.any(predicted < values.min() - 0.001) or np.any(predicted > values.max() + 0.001):
        raise ValueError("IDW surface is invalid or outside observed range")
    milli = np.rint(predicted * 1000).astype("<i2")
    return milli, nearest


def write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def main():
    today = datetime.now(RIGA).date()
    if today < START:
        raise ValueError("Current date precedes the requested backfill")
    rows, stations = download_rows(today)
    by_day = defaultdict(dict)
    for row in rows:
        if row["station_id"] in REAL_IDS:
            by_day[row["date"]][row["station_id"]] = row["value_c"]
    eligible = {day: values for day, values in by_day.items() if len(values) >= 5}
    full_days = [day for day, values in eligible.items() if len(values) == 6]
    if not full_days:
        raise ValueError("No day has observations at all six real stations")
    latest_day = max(full_days)
    if (today - date.fromisoformat(latest_day)).days > 3:
        raise ValueError("Latest six-station observation is more than three days old")
    ids, targets, layout_hash = grid_geometry()
    municipal = municipality_cells(ids)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(OUTPUT / "frost.sqlite")
    try:
        create_schema(db)
        for station in stations.values():
            db.execute("INSERT OR REPLACE INTO stations VALUES (?,?,?,?,?,?,?,?)", (
                station["id"], station["name"], station["lat"], station["lon"],
                station["x_lks92"], station["y_lks92"], station["elevation_m"], int(station["is_test_station"]),
            ))
        for row in rows:
            db.execute("INSERT OR REPLACE INTO observations VALUES (?,?,?,?,?,?,?)", (
                row["station_id"], row["date"], row["value_c"], row["regular"], row["fi"],
                row["fii"], row["validation"],
            ))
        existing = {day: (source_hash, grid_hash) for day, source_hash, grid_hash in
                    db.execute("SELECT observed_date, source_hash, grid_layout_hash FROM surfaces")}
        cache = {}
        rebuilt = 0
        for day in sorted(eligible):
            values = eligible[day]
            signature = json.dumps({"stations": [(ident, values[ident], stations[ident]["x_lks92"],
                                                     stations[ident]["y_lks92"]) for ident in sorted(values)]},
                                   separators=(",", ":"))
            source_hash = hashlib.sha256(signature.encode()).hexdigest()
            if existing.get(day) == (source_hash, layout_hash):
                continue
            milli, _nearest = idw_surface(targets, stations, values, cache)
            db.execute("INSERT OR REPLACE INTO surfaces VALUES (?,?,?,?,?,?,?)", (
                day, len(values), layout_hash, source_hash,
                float(milli.min()) / 1000, float(milli.max()) / 1000,
                zlib.compress(milli.tobytes(), level=6),
            ))
            rebuilt += 1
        db.commit()
        surfaces = db.execute("SELECT observed_date, station_count, values_milli_zlib FROM surfaces "
                              "WHERE grid_layout_hash=? ORDER BY observed_date", (layout_hash,)).fetchall()
        dates = [record[0] for record in surfaces]
        matrix = np.stack([np.frombuffer(zlib.decompress(record[2]), dtype="<i2") for record in surfaces])
        if matrix.shape[1] != len(ids):
            raise ValueError("Stored frost surface has a different KIRI grid size")
        latest_index = dates.index(latest_day)
        latest_values = matrix[latest_index]
        _, nearest = idw_surface(targets, stations, eligible[latest_day], cache)
        latest_errors = []
        for ident in sorted(REAL_IDS):
            station = stations[ident]
            other_values = {key: value for key, value in eligible[latest_day].items() if key != ident}
            estimate, _ = idw_surface(np.array([[station["x_lks92"], station["y_lks92"]]]),
                                      stations, other_values, {})
            latest_errors.append(float(estimate[0]) / 1000 - eligible[latest_day][ident])
        loo_rmse_c = round(float(np.sqrt(np.mean(np.square(latest_errors)))), 2)
        station_history = defaultdict(list)
        history_quality = defaultdict(dict)
        for row in rows:
            if row["station_id"] in REAL_IDS:
                station_history[row["station_id"]].append([row["date"], row["value_c"]])
                history_quality[row["station_id"]][row["date"]] = {"fi": row["fi"], "fii": row["fii"]}
        latest_quality = {row["station_id"]: {
            "regular": row["regular"], "fi": row["fi"], "fii": row["fii"],
            "validation": row["validation"],
        } for row in rows if row["date"] == latest_day and row["station_id"] in REAL_IDS}
        station_payload = [{**stations[ident], "value_c": eligible[latest_day][ident],
                            "quality": latest_quality[ident],
                            "history_quality": history_quality[ident],
                            "history": station_history[ident]} for ident in sorted(REAL_IDS)]
        end_local = datetime.combine(date.fromisoformat(latest_day) + timedelta(days=1), time.min, RIGA)
        data_time_utc = end_local.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
        generated = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
        with tempfile.TemporaryDirectory(prefix=".frost_build_", dir=OUTPUT) as temporary_dir:
            staging = Path(temporary_dir)
            if OUTPUT.resolve() not in staging.resolve().parents:
                raise ValueError("Frost staging directory is outside the project")
            with (staging / "source.csv").open("w", encoding="utf-8-sig", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
            write_json(staging / "stations.json", {"date": latest_day, "data_time_utc": data_time_utc,
                                                    "stations": station_payload})
            index = {ident: position for position, ident in enumerate(ids)}
            for code, cell_ids in municipal.items():
                write_json(staging / "history" / f"{code}.json", {
                    "dates": dates,
                    "station_counts": [record[1] for record in surfaces],
                    "cells": {str(ident): matrix[:, index[ident]].tolist() for ident in cell_ids},
                })
            write_json(staging / "latest.json", {
                "source": "15 cm soil-temperature station observations", "date": latest_day, "data_time_utc": data_time_utc,
                "generated_at_utc": generated, "geometry_layout_hash": layout_hash,
                "station_count": 6, "cell_count": len(ids), "unit": "0.001 °C",
                "method": "IDW p=2 in EPSG:3059", "cell_ids": ids,
                "loo_rmse_c": loo_rmse_c,
                "values_milli": latest_values.tolist(),
                "nearest_station_km": np.round(nearest / 1000, 1).tolist(),
                "history_first_date": dates[0], "history_last_date": dates[-1],
                "history_days": len(dates), "stale_after_hours": 72,
            })
            (OUTPUT / "history").mkdir(exist_ok=True)
            (OUTPUT / "source").mkdir(exist_ok=True)
            for path in (staging / "history").glob("*.json"):
                path.replace(OUTPUT / "history" / path.name)
            (staging / "stations.json").replace(OUTPUT / "stations.json")
            (staging / "source.csv").replace(OUTPUT / "source" / f"tpt15a_daily_since_{START.isoformat()}.csv")
            (staging / "latest.json").replace(OUTPUT / "latest.json")
        print(f"TPT15A: {len(rows)} raw observations; {len(dates)} surfaces; "
              f"{rebuilt} recalculated; latest {latest_day} from six stations; {len(ids)} KIRI cells", flush=True)
    finally:
        db.close()


if __name__ == "__main__":
    main()
