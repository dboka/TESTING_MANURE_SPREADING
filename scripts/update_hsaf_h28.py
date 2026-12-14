"""Append new H SAF H28 passes to the public KIRI observation archive."""

from __future__ import annotations

import argparse
import gzip
import json
import os
import re
import tempfile
from collections import Counter
from datetime import datetime, timedelta, timezone
from ftplib import FTP
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import rasterio
from pyproj import Transformer

from update_snow import ROOT, write_json


OUTPUT = ROOT / "data" / "hsaf"
REMOTE = "/h28/h28_cur_mon_nc"
HOST = "ftphsaf.meteoam.it"
NAME = re.compile(r"METOP([BC])-0\.5km-H28.*?_(20\d{12})_(20\d{12})_(20\d{12})_EU_(E0(?:54|60)N024)\.nc(?:\.gz)?$", re.I)
RIGA = ZoneInfo("Europe/Riga")
CELL_COUNT = 64579


def iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def source_time(name: str) -> datetime:
    match = NAME.search(name)
    return datetime.strptime(match[3], "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)


def select_sources(names: list[str], after: datetime) -> list[tuple[str, datetime, str]]:
    found = []
    for raw in names:
        name = Path(raw).name
        match = NAME.search(name)
        if match:
            start = source_time(name)
            if start >= after:
                found.append((match[1].upper(), start, name))
    return sorted(found)


def groups(sources: list[tuple[str, datetime, str]]) -> list[list[tuple[str, datetime, str]]]:
    result = []
    for item in sources:
        if not result or item[0] != result[-1][-1][0] or \
           item[1].date() != result[-1][-1][1].date() or \
           item[1] - result[-1][-1][1] > timedelta(minutes=5):
            result.append([])
        result[-1].append(item)
    return result


def read_pass(path: Path) -> np.ndarray:
    raw = gzip.decompress(path.read_bytes()) if path.suffix == ".gz" else path.read_bytes()
    if len(raw) != CELL_COUNT * 5:
        raise ValueError(f"Invalid H28 pass size: {path.name}")
    return np.frombuffer(raw, dtype=np.uint8).reshape(CELL_COUNT, 5)


def build_pass(group, downloaded: dict[str, Path], x: np.ndarray, y: np.ndarray):
    records = np.zeros((CELL_COUNT, 5), dtype=np.uint8)
    coordinate_cache = {}
    starts, ends, source_names = [], [], []
    for source_index, (_, _, name) in enumerate(group, 1):
        if source_index > 255:
            raise ValueError("Too many H28 source files in one pass")
        path = downloaded[name]
        with rasterio.open(f"netcdf:{path}:surface_soil_moisture") as src:
            crs = str(src.crs)
            if crs not in coordinate_cache:
                coordinate_cache[crs] = Transformer.from_crs(3857, src.crs, always_xy=True).transform(x, y)
            px, py = coordinate_cache[crs]
            inverse = ~src.transform
            cols = np.floor(inverse.a * px + inverse.b * py + inverse.c).astype(np.int32)
            rows = np.floor(inverse.d * px + inverse.e * py + inverse.f).astype(np.int32)
            inside = (rows >= 0) & (rows < src.height) & (cols >= 0) & (cols < src.width)
            positions = np.flatnonzero(inside)
            raw = src.read(1)[rows[inside], cols[inside]]
            valid = np.isfinite(raw) & (raw != src.nodata) & (raw != 65535) & (raw <= 10000)
            positions = positions[valid]
            raw = raw[valid].astype(np.uint16)
            with rasterio.open(f"netcdf:{path}:processing_flag") as flags_src:
                flags = flags_src.read(1)[rows[positions], cols[positions]].astype(np.uint8)
            with rasterio.open(f"netcdf:{path}:land_cover_flag") as land_src:
                land = land_src.read(1)[rows[positions], cols[positions]].astype(np.uint8)
            records[positions, 0] = raw & 255
            records[positions, 1] = raw >> 8
            records[positions, 2] = flags
            records[positions, 3] = land
            records[positions, 4] = source_index
            tags = src.tags()
            starts.append(datetime.fromisoformat(tags["NC_GLOBAL#sensing_start_time_utc"]).replace(tzinfo=timezone.utc))
            ends.append(datetime.fromisoformat(tags["NC_GLOBAL#sensing_end_time_utc"]).replace(tzinfo=timezone.utc))
            source_names.append(name)
    start, end = min(starts), max(ends)
    mid = start + (end - start) / 2
    key = f"{group[0][0]}_{mid:%Y%m%dT%H%M%SZ}"
    present = records[:, 4] != 0
    flagged = present & (records[:, 2] != 0) & (records[:, 2] != 127)
    counts = Counter(records[present, 2].tolist())
    entry = {
        "id": key, "date_local": mid.astimezone(RIGA).date().isoformat(),
        "satellite": f"Metop-{group[0][0]}", "start_utc": iso(start),
        "end_utc": iso(end), "mid_utc": iso(mid),
        "path": f"overpasses/{key}.bin.gz", "cell_count": int(present.sum()),
        "flagged_count": int(flagged.sum()),
        "processing_flags": {str(k): v for k, v in sorted(counts.items())},
        "sources": source_names,
    }
    return entry, records


def rebuild_current(entries, path_for):
    latest = datetime.fromisoformat(entries[-1]["mid_utc"].replace("Z", "+00:00"))
    recent = [item for item in entries if datetime.fromisoformat(item["mid_utc"].replace("Z", "+00:00")) >= latest - timedelta(hours=72)]
    if len(recent) > 255:
        raise ValueError("Too many H28 passes in the 72 h current window")
    current = np.zeros((CELL_COUNT, 10), dtype=np.uint8)
    for number, entry in enumerate(reversed(recent), 1):
        record = read_pass(path_for(entry))
        present = record[:, 4] != 0
        first = present & (current[:, 4] == 0)
        second = present & (current[:, 4] != 0) & (current[:, 9] == 0)
        current[first, :4] = record[first, :4]
        current[first, 4] = number
        current[second, 5:9] = record[second, :4]
        current[second, 9] = number
    return current.tobytes(), list(reversed(recent))


def rebuild_recent_history(entries, previous_entries, changed_days, old_dates, ids, path_for, staging):
    dates = sorted(set(old_dates) | set(changed_days))
    new_positions = {entry["id"]: number for number, entry in enumerate(entries)}
    old_to_new = {number: new_positions[entry["id"]] for number, entry in enumerate(previous_entries)}
    daily = {}
    for day in changed_days:
        record = np.zeros((CELL_COUNT, 5), dtype=np.uint8)
        pass_numbers = np.zeros(CELL_COUNT, dtype=np.uint16)
        for number, entry in enumerate(entries):
            if entry["date_local"] != day:
                continue
            source = read_pass(path_for(entry))
            present = source[:, 4] != 0
            record[present] = source[present]
            pass_numbers[present] = number
        daily[day] = (record, pass_numbers)
    for source in sorted((OUTPUT / "recent_history").glob("*.json.gz")):
        with gzip.open(source, "rt", encoding="utf-8") as stream:
            payload = json.load(stream)
        if payload["dates"] != old_dates:
            raise ValueError(f"H28 history dates differ: {source.name}")
        old_positions = {day: index for index, day in enumerate(old_dates)}
        for cell_id, series in payload["series"].items():
            cell_index = ids[cell_id]
            for key in ("v", "q", "p"):
                old = series[key]
                series[key] = [old[old_positions[day]] if day in old_positions else None for day in dates]
            series["p"] = [old_to_new[value] if value is not None else None for value in series["p"]]
            for day in changed_days:
                record, pass_numbers = daily[day]
                offset = dates.index(day)
                if record[cell_index, 4]:
                    series["v"][offset] = int(record[cell_index, 0]) | (int(record[cell_index, 1]) << 8)
                    series["q"][offset] = int(record[cell_index, 2])
                    series["p"][offset] = int(pass_numbers[cell_index])
                else:
                    series["v"][offset] = series["q"][offset] = series["p"][offset] = None
        payload["dates"] = dates
        destination = staging / "recent_history" / source.name
        destination.parent.mkdir(parents=True, exist_ok=True)
        with gzip.open(destination, "wt", encoding="utf-8", compresslevel=6) as stream:
            json.dump(payload, stream, ensure_ascii=False, separators=(",", ":"))
    if len(list((staging / "recent_history").glob("*.json.gz"))) != 43:
        raise ValueError("Incomplete H28 recent history")
    return dates


def update_from_files(files: list[Path]):
    index_path = OUTPUT / "index.json"
    index = json.loads(index_path.read_text(encoding="utf-8"))
    geometry = json.loads((ROOT / index["geometry_path"]).read_text(encoding="utf-8"))
    cells = geometry["cells"]
    if index["product"] != "H SAF H28" or len(cells) != CELL_COUNT or \
       index["point_layout_hash"] != geometry["point_layout_hash"]:
        raise ValueError("H28 archive geometry mismatch")
    ids = {str(cell[0]): i for i, cell in enumerate(cells)}
    if len(ids) != CELL_COUNT:
        raise ValueError("Duplicate KIRI cell identifiers")
    x = np.asarray([sum(cell[2:10:2]) / 4 for cell in cells])
    y = np.asarray([sum(cell[3:10:2]) / 4 for cell in cells])
    sources = select_sources([path.name for path in files], datetime.min.replace(tzinfo=timezone.utc))
    downloaded = {path.name: path for path in files}
    previous_ids = {entry["id"] for entry in index["overpasses"]}
    with tempfile.TemporaryDirectory(prefix=".h28_build_", dir=OUTPUT) as temporary:
        staging = Path(temporary)
        new_entries = []
        for group in groups(sources):
            entry, record = build_pass(group, downloaded, x, y)
            if entry["id"] in previous_ids or not entry["cell_count"]:
                continue
            destination = staging / entry["path"]
            destination.parent.mkdir(parents=True, exist_ok=True)
            with gzip.open(destination, "wb", compresslevel=6) as stream:
                stream.write(record.tobytes())
            new_entries.append(entry)
        if not new_entries:
            print("H28 passes unchanged", flush=True)
            return 0
        entries = sorted(index["overpasses"] + new_entries, key=lambda item: item["mid_utc"])
        path_for = lambda entry: (staging / entry["path"] if (staging / entry["path"]).exists() else OUTPUT / entry["path"])
        current, current_passes = rebuild_current(entries, path_for)
        (staging / "current.bin").write_bytes(current)
        changed_days = sorted({entry["date_local"] for entry in new_entries})
        dates = rebuild_recent_history(entries, index["overpasses"], changed_days,
                                       index["dates"], ids, path_for, staging)
        index.update({"overpasses": entries, "dates": dates,
                      "latest_pass_utc": entries[-1]["mid_utc"],
                      "current_passes": current_passes,
                      "updated_at_utc": iso(datetime.now(timezone.utc))})
        write_json(staging / "index.json", index)
        for source in (staging / "overpasses").glob("*.gz"):
            source.replace(OUTPUT / "overpasses" / source.name)
        for source in (staging / "recent_history").glob("*.gz"):
            source.replace(OUTPUT / "recent_history" / source.name)
        (staging / "current.bin").replace(OUTPUT / "current.bin")
        (staging / "index.json").replace(index_path)
        print(f"H28 appended {len(new_entries)} passes, latest {entries[-1]['mid_utc']}", flush=True)
        return len(new_entries)


def download_recent():
    user = os.getenv("HSAF_USER")
    password = os.getenv("HSAF_PASSWORD") or os.getenv("HSAF_PASS")
    if not user or not password:
        raise RuntimeError("HSAF_USER and HSAF_PASSWORD GitHub secrets are required")
    index = json.loads((OUTPUT / "index.json").read_text(encoding="utf-8"))
    last = datetime.fromisoformat(index["latest_pass_utc"].replace("Z", "+00:00"))
    with FTP(HOST, timeout=90) as ftp:
        ftp.login(user, password)
        ftp.cwd(REMOTE)
        names = ftp.nlst()
        selected = select_sources(names, last - timedelta(hours=4))
        if not selected:
            raise ValueError("No recent Latvia H28 source files on FTP")
        with tempfile.TemporaryDirectory(prefix="h28_source_") as temporary:
            folder = Path(temporary)
            paths = []
            for _, _, name in selected:
                destination = folder / name
                with destination.open("wb") as stream:
                    ftp.retrbinary(f"RETR {name}", stream.write, blocksize=256 * 1024)
                if destination.suffix == ".gz":
                    uncompressed = destination.with_suffix("")
                    uncompressed.write_bytes(gzip.decompress(destination.read_bytes()))
                    destination = uncompressed
                paths.append(destination)
            return update_from_files(paths)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-dir", type=Path, help="Use local H28 NetCDF files for validation")
    args = parser.parse_args()
    if args.input_dir:
        files = [path for path in args.input_dir.rglob("*.nc") if NAME.search(path.name)]
        update_from_files(files)
    else:
        download_recent()


if __name__ == "__main__":
    main()
