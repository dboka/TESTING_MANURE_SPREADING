"""Resumable H129 FTP ingestion and complete 2007–2024 ASCAT climatology.

Keep --state on a persistent disk. No partial climatology is published: the
binary and metadata are replaced only after every archive month is complete.
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
import re
import sqlite3
import tempfile
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from ftplib import all_errors, error_perm
from pathlib import Path

from ascat625_common import ROOT, climatology, encode_climatology, read_swath
from update_ascat625 import connect, download, load_env, save_json, update_index


OUTPUT = ROOT / "data/ascat625"
NAME = re.compile(r"METOP[ABC]-6\.25km-H129_C_LIIB_\d{14}_(\d{14})_\d{14}____\.nc$")
SATELLITES = ("metop_a", "metop_b", "metop_c")
MONTHS = tuple(f"{year:04d}-{month:02d}" for year in range(2007, 2025) for month in range(1, 13))


def open_state(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA synchronous=NORMAL")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS files(name TEXT PRIMARY KEY, month TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS observations(
          location INTEGER NOT NULL, time INTEGER NOT NULL, value REAL NOT NULL,
          PRIMARY KEY(location,time));
        CREATE TABLE IF NOT EXISTS points(location INTEGER PRIMARY KEY, lat REAL NOT NULL, lon REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS months(month TEXT PRIMARY KEY, file_count INTEGER NOT NULL);
    """)
    return db


def month_files(month: str) -> list[str]:
    year, number = month.split("-")
    paths = []
    # Listing connections otherwise sit idle while an entire month downloads.
    ftp = connect()
    try:
        for satellite in SATELLITES:
            folder = f"/h129/netcdf/{satellite}/{year}/{number}"
            try:
                for path in ftp.nlst(folder):
                    match = NAME.search(path)
                    if match and match.group(1).startswith(year + number):
                        paths.append(path)
            except error_perm as error:
                if not str(error).startswith("550"):
                    raise
    finally:
        ftp.close()
    return sorted(set(paths))


def ingest_month(db: sqlite3.Connection, month: str, scratch: Path,
                 workers: int, remaining: int | None) -> int:
    paths = month_files(month)
    if not paths:
        raise RuntimeError(f"H129 has no files in {month}; check archive coverage")
    known = {row[0] for row in db.execute("SELECT name FROM files WHERE month=?", (month,))}
    pending = [path for path in paths if Path(path).name not in known]
    if remaining is not None:
        pending = pending[:remaining]
    print(f"H129 {month}: {len(known)}/{len(paths)} files already processed", flush=True)
    processed = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for offset in range(0, len(pending), 24):
            batch = pending[offset:offset + 24]
            # Reuse the H122 downloader's retry and thread-local FTP connection.
            downloaded = list(pool.map(lambda path: download((path,), scratch), batch))
            for path, local in zip(batch, downloaded):
                try:
                    rows = read_swath(local, "H129")
                finally:
                    local.unlink(missing_ok=True)
                with db:
                    db.executemany("INSERT OR IGNORE INTO points VALUES (?,?,?)",
                                   [(row[0], row[1], row[2]) for row in rows])
                    # The exact H122 quality policy is used for H129. Duplicates
                    # at swath boundaries contribute only once to a UTC daily mean.
                    db.executemany("INSERT OR IGNORE INTO observations VALUES (?,?,?)",
                                   [(row[0], row[3], row[4]) for row in rows if row[7] and row[4] is not None])
                    db.execute("INSERT OR IGNORE INTO files VALUES (?,?)", (Path(path).name, month))
                processed += 1
            print(f"H129 {month}: {len(known)+processed}/{len(paths)} files", flush=True)
    count = db.execute("SELECT count(*) FROM files WHERE month=?", (month,)).fetchone()[0]
    if count == len(paths):
        with db:
            db.execute("INSERT OR REPLACE INTO months VALUES (?,?)", (month, count))
    return processed


def publish(db: sqlite3.Connection, state: Path) -> None:
    completed = {row[0] for row in db.execute("SELECT month FROM months")}
    missing = sorted(set(MONTHS) - completed)
    if missing:
        print(f"H129 archive incomplete: {len(completed)}/{len(MONTHS)} months; first missing {missing[0]}", flush=True)
        return
    points = list(db.execute("SELECT location,lat,lon FROM points ORDER BY location"))
    if not points:
        raise RuntimeError("Complete archive contains no Latvian ASCAT points")
    operational = OUTPUT / "points.json"
    if operational.exists():
        h122 = {row[0]: (row[1], row[2]) for row in json.loads(
            operational.read_text(encoding="utf-8"))["points"]}
        for location, latitude, longitude in points:
            if location in h122 and (abs(h122[location][0] - latitude) > 0.0001 or
                                      abs(h122[location][1] - longitude) > 0.0001):
                raise ValueError(f"H122/H129 native grid mismatch at {location}")
    from datetime import datetime, timezone
    daily = {}
    for location, timestamp, value in db.execute("SELECT location,time,value FROM observations ORDER BY location,time"):
        day = datetime.fromtimestamp(timestamp, timezone.utc).date().isoformat()
        key = (location, day)
        if key not in daily:
            daily[key] = [0.0, 0]
        daily[key][0] += value
        daily[key][1] += 1
    mean = {key: total / count for key, (total, count) in daily.items()}
    values = climatology(mean, [row[0] for row in points])
    binary = encode_climatology(values)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("wb", dir=OUTPUT, delete=False) as stream:
        temporary = Path(stream.name)
        with gzip.GzipFile(fileobj=stream, mode="wb", mtime=0) as zipped:
            zipped.write(binary)
    os.replace(temporary, OUTPUT / "climatology.bin.gz")
    save_json(OUTPUT / "climatology.json", {
        "product": "H129", "operational_product": "H122", "years": [2007, 2024],
        "days": 366, "window_days": 31, "unit": "percent saturation",
        "daily_method": "UTC mean of quality-filtered unique observations",
        "encoding": "little-endian uint16; day-major, point-major; mean, median, P10, P25, P75, P90 in 0.1 percentage point; count integer; 65535 NoData",
        "points": [row[0] for row in points], "source_files": db.execute("SELECT count(*) FROM files").fetchone()[0],
        "published_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")})
    update_index(False)
    print(f"Published H129 climatology for {len(points)} native points and 366 calendar days", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--credentials-env-file", type=Path)
    parser.add_argument("--state", required=True, type=Path, help="persistent local SQLite file, never commit it")
    parser.add_argument("--scratch", type=Path)
    parser.add_argument("--from-month", choices=MONTHS, default=MONTHS[0])
    parser.add_argument("--to-month", choices=MONTHS, default=MONTHS[-1])
    parser.add_argument("--max-files", type=int, help="stop after this many additional FTP files")
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    if not 1 <= args.workers <= 8 or args.from_month > args.to_month:
        raise ValueError("Invalid month range or worker count")
    load_env(args.credentials_env_file)
    db = open_state(args.state)
    done = 0
    with tempfile.TemporaryDirectory(prefix="kiri_h129_", dir=args.scratch) as temporary:
        for month in MONTHS:
            if not args.from_month <= month <= args.to_month:
                continue
            if db.execute("SELECT 1 FROM months WHERE month=?", (month,)).fetchone():
                continue
            budget = None if args.max_files is None else args.max_files - done
            if budget is not None and budget <= 0:
                break
            for attempt in range(1, 11):
                try:
                    done += ingest_month(db, month, Path(temporary), args.workers, budget)
                    break
                except (*all_errors, OSError, EOFError) as error:
                    if attempt == 10:
                        raise
                    print(f"H129 {month}: FTP interruption ({type(error).__name__}); retry {attempt}/10", flush=True)
                    time.sleep(min(300, 15 * attempt))
    publish(db, args.state)
    db.close()


if __name__ == "__main__":
    main()
