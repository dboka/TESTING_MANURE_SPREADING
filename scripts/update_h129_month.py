"""Ingest the next H129 archive month and compile climatology when complete.

Each monthly derived archive is a persistent Git checkpoint. Original global
NetCDF files and the temporary SQLite database never enter the repository.
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
import tempfile
import time
from collections import defaultdict
from datetime import datetime, timezone
from ftplib import all_errors
from pathlib import Path

from ascat625_common import climatology, encode_climatology
from build_ascat625_climatology import MONTHS, ingest_month, open_state
from update_ascat625 import OUTPUT, save_json, update_index, write_gzip


MONTHLY = OUTPUT / "h129_months"


def export_month(db, month: str) -> None:
    completed = db.execute("SELECT file_count FROM months WHERE month=?", (month,)).fetchone()
    if not completed:
        raise RuntimeError(f"H129 month {month} is incomplete")
    daily = defaultdict(lambda: [0.0, 0])
    for location, timestamp, value in db.execute("SELECT location,time,value FROM observations"):
        day = datetime.fromtimestamp(timestamp, timezone.utc).date().isoformat()
        if not day.startswith(month):
            continue
        total = daily[(location, day)]
        total[0] += value
        total[1] += 1
    payload = {
        "product": "H129", "month": month, "source_files": completed[0],
        "daily_method": "UTC mean of quality-filtered unique observations",
        "points": list(db.execute("SELECT location,lat,lon FROM points ORDER BY location")),
        "daily": [[location, day, round(total / count, 4), count]
                  for (location, day), (total, count) in sorted(daily.items())],
    }
    write_gzip(MONTHLY / f"{month}.json.gz", payload)
    print(f"H129 {month}: saved {len(payload['daily'])} valid point-days from {completed[0]} source files", flush=True)


def compile_complete() -> bool:
    if not all((MONTHLY / f"{month}.json.gz").is_file() for month in MONTHS):
        done = sum((MONTHLY / f"{month}.json.gz").is_file() for month in MONTHS)
        print(f"H129 monthly checkpoints: {done}/{len(MONTHS)}; complete climatology withheld", flush=True)
        return False
    points = {}
    daily = {}
    source_files = 0
    for month in MONTHS:
        with gzip.open(MONTHLY / f"{month}.json.gz", "rt", encoding="utf-8") as source:
            item = json.load(source)
        if item["product"] != "H129" or item["month"] != month or item["source_files"] <= 0:
            raise ValueError(f"Invalid H129 monthly checkpoint: {month}")
        source_files += item["source_files"]
        for location, latitude, longitude in item["points"]:
            if location in points and (abs(points[location][0] - latitude) > .0001 or
                                       abs(points[location][1] - longitude) > .0001):
                raise ValueError(f"H129 native grid mismatch at {location}")
            points[location] = (latitude, longitude)
        for location, day, value, count in item["daily"]:
            if not day.startswith(month) or count < 1 or not 0 <= value <= 100:
                raise ValueError(f"Invalid H129 daily value: {month}/{location}")
            key = (location, day)
            if key in daily:
                raise ValueError(f"Duplicate H129 point-day: {key}")
            daily[key] = value
    operational = OUTPUT / "points.json"
    if operational.exists():
        h122 = {row[0]: (row[1], row[2]) for row in json.loads(
            operational.read_text(encoding="utf-8"))["points"]}
        for location, coordinate in points.items():
            if location in h122 and (abs(h122[location][0] - coordinate[0]) > .0001 or
                                      abs(h122[location][1] - coordinate[1]) > .0001):
                raise ValueError(f"H122/H129 native grid mismatch at {location}")
    locations = sorted(points)
    values = climatology(daily, locations)
    with tempfile.NamedTemporaryFile("wb", dir=OUTPUT, delete=False) as stream:
        temporary = Path(stream.name)
        with gzip.GzipFile(fileobj=stream, mode="wb", mtime=0) as zipped:
            zipped.write(encode_climatology(values))
    os.replace(temporary, OUTPUT / "climatology.bin.gz")
    save_json(OUTPUT / "climatology.json", {
        "product": "H129", "operational_product": "H122", "years": [2007, 2024],
        "days": 366, "window_days": 31, "unit": "percent saturation",
        "daily_method": "UTC mean of quality-filtered unique observations",
        "encoding": "little-endian uint16; day-major, point-major; mean, median, P10, P25, P75, P90 in 0.1 percentage point; count integer; 65535 NoData",
        "points": locations, "source_files": source_files,
        "published_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")})
    update_index(False)
    print(f"Published complete H129 2007–2024 climatology for {len(locations)} native points", flush=True)
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--month", choices=MONTHS, help="specific month, otherwise next missing")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--compile-only", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.workers <= 8:
        raise ValueError("Invalid worker count")
    if args.compile_only:
        compile_complete()
        return
    month = args.month or next((item for item in MONTHS
                                if not (MONTHLY / f"{item}.json.gz").exists()), None)
    if month is None:
        if (OUTPUT / "climatology.bin.gz").exists() and (OUTPUT / "climatology.json").exists():
            print("H129 complete climatology already published", flush=True)
        else:
            compile_complete()
        return
    with tempfile.TemporaryDirectory(prefix="kiri_h129_month_") as temporary:
        root = Path(temporary)
        db = open_state(root / "state.sqlite")
        try:
            for attempt in range(1, 5):
                try:
                    ingest_month(db, month, root, args.workers, None)
                    break
                except (*all_errors, OSError, EOFError) as error:
                    if attempt == 4:
                        raise
                    print(f"H129 {month}: FTP interruption ({type(error).__name__}); retry {attempt}/4", flush=True)
                    time.sleep(15 * attempt)
            export_month(db, month)
        finally:
            db.close()
    compile_complete()


if __name__ == "__main__":
    main()
