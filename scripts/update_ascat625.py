"""Download H SAF H122 swaths and publish only real Latvian 6.25 km points.

Run once for a historical window, then hourly for the latest two UTC days.
Each day is an atomic checkpoint: a failed download retains the prior archive.
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
import re
import tempfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from ftplib import FTP
from pathlib import Path
from threading import local

from ascat625_common import ROOT, daily_means, read_swath


OUTPUT = ROOT / "data/ascat625"
REMOTE = "/h122/h122_cur_mon_nc"
NAME = re.compile(r"METOP([BC])-6\.25km-H122_C_LIIB_(\d{14})_(\d{14})_(\d{14})____\.nc$")
THREAD = local()


def load_env(path: Path | None) -> None:
    if path is None:
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.lstrip().startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        if key.strip() in ("HSAF_USER", "HSAF_PASSWORD", "HSAF_PASS"):
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def connect() -> FTP:
    user, password = os.getenv("HSAF_USER"), os.getenv("HSAF_PASSWORD") or os.getenv("HSAF_PASS")
    if not user or not password:
        raise RuntimeError("HSAF_USER and HSAF_PASSWORD are required")
    ftp = FTP("ftphsaf.meteoam.it", timeout=60)
    ftp.login(user, password)
    ftp.set_pasv(True)
    return ftp


def available(ftp: FTP, first: date, last: date) -> dict[str, list[tuple]]:
    days = defaultdict(list)
    for path in ftp.nlst(REMOTE):
        match = NAME.search(path)
        if not match:
            continue
        satellite, produced, started, ended = match.groups()
        day = date.fromisoformat(f"{started[:4]}-{started[4:6]}-{started[6:8]}")
        if first <= day <= last:
            days[day.isoformat()].append((path, satellite, started, ended, produced))
    for items in days.values():
        items.sort(key=lambda item: (item[2], item[0]))
    return days


def download(item: tuple, target: Path) -> Path:
    path = item[0]
    destination = target / Path(path).name
    if destination.exists() and destination.stat().st_size > 1000:
        return destination
    for attempt in range(2):
        ftp = getattr(THREAD, "ftp", None)
        if ftp is None:
            THREAD.ftp = ftp = connect()
        part = destination.with_suffix(".part")
        try:
            with part.open("wb") as stream:
                ftp.retrbinary(f"RETR {path}", stream.write, blocksize=256 * 1024)
            if part.stat().st_size < 1000:
                raise ValueError(f"H122 file too small: {path}")
            part.replace(destination)
            return destination
        except Exception:
            part.unlink(missing_ok=True)
            ftp.close()
            THREAD.ftp = None
            if attempt:
                raise
    raise AssertionError("unreachable")


def read_archive(path: Path) -> dict:
    with gzip.open(path, "rt", encoding="utf-8") as source:
        return json.load(source)


def write_gzip(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("wb", dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        with gzip.GzipFile(fileobj=stream, mode="wb", mtime=0) as zipped:
            zipped.write(json.dumps(payload, ensure_ascii=False,
                                    separators=(",", ":")).encode("utf-8"))
    os.replace(temporary, path)


def save_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent,
                                     delete=False) as stream:
        temporary = Path(stream.name)
        json.dump(payload, stream, ensure_ascii=False, separators=(",", ":"))
    os.replace(temporary, path)


def group_passes(day: str, observations: list[tuple]) -> list[dict]:
    # A pass comprises contiguous native swath observations from one satellite.
    groups = []
    by_satellite = defaultdict(list)
    for satellite, row in observations:
        by_satellite[satellite].append(row)
    for satellite, rows in by_satellite.items():
        rows.sort(key=lambda row: row[3])
        current = []
        for row in rows:
            if current and row[3] - current[-1][3] > 15 * 60:
                groups.append((satellite, current))
                current = []
            current.append(row)
        if current:
            groups.append((satellite, current))
    result = []
    for satellite, rows in sorted(groups, key=lambda group: group[1][0][3]):
        # Duplicate GPI/time observations can occur at swath boundaries.
        unique = {(row[0], row[3]): row for row in rows}
        rows = sorted(unique.values(), key=lambda row: (row[3], row[0]))
        start, end = rows[0][3], rows[-1][3]
        result.append({
            "id": f"{satellite}_{datetime.fromtimestamp(start, timezone.utc):%Y%m%dT%H%M%SZ}",
            "satellite": f"Metop-{satellite}",
            "start_utc": datetime.fromtimestamp(start, timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
            "end_utc": datetime.fromtimestamp(end, timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
            "observations": [[row[0], row[3], row[4], row[5], row[6], row[7], row[8]] for row in rows],
            "valid_count": sum(row[7] for row in rows),
        })
    return result


def process_day(day: str, items: list[tuple], scratch: Path, workers: int) -> bool:
    target = OUTPUT / "days" / f"{day}.json.gz"
    old = read_archive(target) if target.exists() else {"files": [], "passes": []}
    previous = set(old["files"])
    pending = [item for item in items if Path(item[0]).name not in previous]
    if not pending:
        return False
    observations = []
    for entry in old["passes"]:
        satellite = entry["satellite"][-1]
        for row in entry["observations"]:
            observations.append((satellite, (row[0], 0, 0, row[1], row[2], row[3], row[4], row[5], row[6])))
    points = {}
    if (OUTPUT / "points.json").exists():
        points = {str(row[0]): row[1:] for row in json.loads((OUTPUT / "points.json").read_text(encoding="utf-8"))["points"]}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        # Small batches limit temporary storage and NetCDF library access stays serial.
        for offset in range(0, len(pending), 24):
            batch = pending[offset:offset + 24]
            paths = list(pool.map(lambda item: download(item, scratch), batch))
            for item, path in zip(batch, paths):
                try:
                    rows = read_swath(path, "H122")
                finally:
                    path.unlink(missing_ok=True)
                for row in rows:
                    key = str(row[0])
                    coordinate = [row[1], row[2]]
                    if key in points and points[key] != coordinate:
                        raise ValueError(f"H122 grid point moved: {key}")
                    points[key] = coordinate
                    observations.append((item[1], row))
            if offset == 0 or (offset + 24) % 240 == 0:
                print(f"H122 {day}: {min(offset + 24, len(pending))}/{len(pending)} files", flush=True)
    passes = group_passes(day, observations)
    all_rows = []
    for entry in passes:
        for row in entry["observations"]:
            all_rows.append((row[0], 0, 0, row[1], row[2], row[3], row[4], row[5], row[6]))
    daily = daily_means(all_rows)
    payload = {"product": "H122", "date_utc": day,
               "files": sorted(previous | {Path(item[0]).name for item in pending}),
               "passes": passes,
               "daily": [[location, round(value, 2)] for (location, _date), value in sorted(daily.items())],
               "complete_through_utc": max(item[3] for item in items)}
    # Write the coordinate list before the day referencing any new locations.
    save_json(OUTPUT / "points.json", {"product": "H122/H129", "sampling_km": 6.25,
              "points": [[int(key), *value] for key, value in sorted(points.items(), key=lambda item: int(item[0]))]})
    write_gzip(target, payload)
    print(f"H122 {day}: {len(passes)} passes, {len(daily)} valid daily points", flush=True)
    return True


def update_index(observation_updated: bool = True) -> None:
    entries = []
    for path in sorted((OUTPUT / "days").glob("*.json.gz")):
        day = read_archive(path)
        # A UTC date may have source swaths but no pass over Latvia yet.
        # Keep its checkpoint, but default the map to the latest real pass.
        if not day["passes"]:
            continue
        entries.append({"date": day["date_utc"], "path": f"days/{path.name}",
                        "passes": [{key: entry[key] for key in ("id", "satellite", "start_utc", "end_utc", "valid_count")}
                                   for entry in day["passes"]]})
    if not entries:
        return
    previous_path = OUTPUT / "index.json"
    previous = json.loads(previous_path.read_text(encoding="utf-8")) if previous_path.exists() else {}
    now = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    climate_meta = OUTPUT / "climatology.json"
    climate_updated = (json.loads(climate_meta.read_text(encoding="utf-8"))["published_at_utc"]
                       if climate_meta.exists() else None)
    save_json(OUTPUT / "index.json", {"version": 1, "product": "H122", "unit": "percent saturation",
              "sampling_km": 6.25, "approximate_resolution_km": 15,
              "grid": "native Fibonacci location_id", "daily_method": "UTC mean of quality-filtered unique observations",
              "first_date": entries[0]["date"], "latest_date": entries[-1]["date"],
              "updated_at_utc": now if observation_updated else previous.get("updated_at_utc", now),
              "days": entries, "climatology_available": (OUTPUT / "climatology.bin.gz").exists(),
              "climatology_updated_at_utc": climate_updated})


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from-date", type=date.fromisoformat)
    parser.add_argument("--to-date", type=date.fromisoformat)
    parser.add_argument("--credentials-env-file", type=Path)
    parser.add_argument("--scratch", type=Path)
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    load_env(args.credentials_env_file)
    last = args.to_date or datetime.now(timezone.utc).date()
    published = OUTPUT / "index.json"
    previous_date = date.fromisoformat(json.loads(published.read_text(encoding="utf-8"))["latest_date"]) if published.exists() else last
    first = args.from_date or max(date(2026, 12, 3), min(previous_date - timedelta(days=1), last - timedelta(days=2)))
    if first > last or args.workers < 1 or args.workers > 8:
        raise ValueError("Invalid date range or worker count")
    ftp = connect()
    try:
        days = available(ftp, first, last)
    finally:
        ftp.quit()
    print(f"H122 FTP: {sum(map(len, days.values()))} swaths across {len(days)} UTC dates", flush=True)
    if not days:
        raise RuntimeError("No H122 files available")
    scratch_parent = args.scratch or Path(tempfile.gettempdir())
    scratch_parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="kiri_h122_", dir=scratch_parent) as temporary:
        for day, items in sorted(days.items()):
            if process_day(day, items, Path(temporary), args.workers):
                update_index()


if __name__ == "__main__":
    main()
