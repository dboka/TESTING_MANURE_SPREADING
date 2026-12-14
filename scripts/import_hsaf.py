"""Import existing H SAF H28 observations and KIRI H28 history for public display.

Run locally after the H28 downloader and KIRI_2 build_moisture_archive.py.
Only derived 1 km cell samples are published; NetCDF and FTP credentials stay local.
"""

from __future__ import annotations

import argparse
import gzip
import json
import shutil
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "data/hsaf"
CELL_COUNT = 64579
RECORD_BYTES = 5


def read_pass(path: Path) -> bytes:
    payload = path.read_bytes()
    if len(payload) != CELL_COUNT * RECORD_BYTES:
        raise ValueError(f"Invalid H28 overpass length: {path.name}")
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True, help="KIRI_2/data/moisture")
    parser.add_argument("--history", type=Path, required=True,
                        help="KIRI/GRID_SAGATAVE/frontend/data/indicator_history/hsaf")
    args = parser.parse_args()
    archive = json.loads((args.archive / "index.json").read_text(encoding="utf-8"))
    if (archive["product"] != "H SAF H28" or archive["cell_count"] != CELL_COUNT or
        archive["unit"] != "percent saturation"):
        raise ValueError("Unexpected H SAF product or cell count")
    geometry = json.loads((ROOT / "data" / archive["geometry_path"]).read_text(encoding="utf-8"))
    cells = geometry["cells"]
    if len(cells) != CELL_COUNT or geometry["point_layout_hash"] != archive["point_layout_hash"]:
        raise ValueError("H28 grid does not match public KIRI geometry")
    ids = [str(cell[0]) for cell in cells]
    if len(set(ids)) != CELL_COUNT:
        raise ValueError("Duplicate KIRI cell identifiers")
    entries = [dict(entry) for entry in archive["overpasses"] if entry["cell_count"] > 0]
    entries.sort(key=lambda entry: entry["mid_utc"])
    if not entries:
        raise ValueError("No H28 observations cover KIRI cells")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "overpasses").mkdir(exist_ok=True)
    pass_bytes = []
    for entry in entries:
        source = args.archive / entry["path"]
        data = read_pass(source)
        pass_bytes.append(data)
        shutil.copy2(source, OUTPUT / "overpasses" / source.name)
        entry["path"] = f"overpasses/{source.name}"

    # One latest and one preceding actual pass per cell, within the last 72 h.
    last_time = datetime.fromisoformat(entries[-1]["mid_utc"].replace("Z", "+00:00"))
    recent_indices = [i for i, entry in enumerate(entries)
                      if datetime.fromisoformat(entry["mid_utc"].replace("Z", "+00:00")) >=
                      last_time - timedelta(hours=72)]
    if len(recent_indices) > 255:
        raise ValueError("Too many passes for compact current record")
    current = bytearray(CELL_COUNT * 10)
    for pass_number, index in enumerate(reversed(recent_indices), 1):
        data = pass_bytes[index]
        for cell_index in range(CELL_COUNT):
            source_offset = cell_index * RECORD_BYTES
            if not data[source_offset + 4]:
                continue
            offset = cell_index * 10
            slot = offset if not current[offset + 4] else offset + 5
            if current[slot + 4]:
                continue
            current[slot:slot + 4] = data[source_offset:source_offset + 4]
            current[slot + 4] = pass_number
    (OUTPUT / "current.bin").write_bytes(current)

    # Daily actual observations for each cell, following the original KIRI
    # H28 history without treating an older pass as a fresh observation.
    grouped = defaultdict(list)
    for index, entry in enumerate(entries):
        grouped[entry["date_local"]].append(index)
    days = sorted(grouped)
    daily = []
    for day in days:
        values = [None] * CELL_COUNT
        flags = [None] * CELL_COUNT
        passes = [None] * CELL_COUNT
        for index in grouped[day]:
            data = pass_bytes[index]
            for cell_index in range(CELL_COUNT):
                offset = cell_index * RECORD_BYTES
                if data[offset + 4]:
                    values[cell_index] = data[offset] | (data[offset + 1] << 8)
                    flags[cell_index] = data[offset + 2]
                    passes[cell_index] = index
        daily.append((values, flags, passes))

    positions = {cell_id: i for i, cell_id in enumerate(ids)}
    (OUTPUT / "history").mkdir(exist_ok=True)
    (OUTPUT / "recent_history").mkdir(exist_ok=True)
    old_history_files = sorted(args.history.glob("*.json.gz"))
    if len(old_history_files) != 43:
        raise ValueError("Expected 43 KIRI H28 history files")
    total_history_cells = 0
    for source in old_history_files:
        with gzip.open(source, "rt", encoding="utf-8") as stream:
            old = json.load(stream)
        if (old["indicator"] != "hsaf" or old["unit"] != "%" or
            old["municipality_code"] != source.name.removesuffix(".json.gz")):
            raise ValueError(f"Unexpected H28 history product: {source.name}")
        cell_ids = list(old["series"])
        if not set(cell_ids).issubset(positions):
            raise ValueError(f"H28 history grid mismatch: {source.name}")
        total_history_cells += len(cell_ids)
        shutil.copy2(source, OUTPUT / "history" / source.name)
        series = {}
        for cell_id in cell_ids:
            position = positions[cell_id]
            series[cell_id] = {
                "v": [item[0][position] for item in daily],
                "q": [item[1][position] for item in daily],
                "p": [item[2][position] for item in daily],
            }
        payload = {"product": "H SAF H28", "unit": "percent saturation",
                   "dates": days, "series": series}
        with gzip.open(OUTPUT / "recent_history" / source.name, "wt",
                       encoding="utf-8", compresslevel=6) as stream:
            json.dump(payload, stream, ensure_ascii=False, separators=(",", ":"))
    if total_history_cells != CELL_COUNT:
        raise ValueError("Incomplete historical H28 cell coverage")

    index = {
        "version": 1, "product": "H SAF H28", "unit": "percent saturation",
        "value_scale_percent": 0.01, "cell_count": CELL_COUNT,
        "point_layout_hash": archive["point_layout_hash"],
        "geometry_path": f"data/{archive['geometry_path']}",
        "current_path": "current.bin", "record_bytes": 5,
        "current_record_layout": "latest[raw_u16_le,processing_flag,land_cover_flag,pass_index_u8],previous[same]",
        "current_passes": [entries[i] for i in reversed(recent_indices)],
        "max_current_age_hours": 72, "latest_pass_utc": entries[-1]["mid_utc"],
        "dates": days, "overpasses": entries,
        "history_start": "2026-05-02", "history_end": old["dates"][-1],
        "history_path_pattern": "history/{municipality_code}.json.gz",
        "recent_history_path_pattern": "recent_history/{municipality_code}.json.gz",
        "climatology": {"available": False,
                        "reason": "2015-2024 KIRI climatology is Copernicus SWI010, not H SAF H28"},
        "updated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
    }
    (OUTPUT / "index.json").write_text(json.dumps(index, ensure_ascii=False,
                                                  separators=(",", ":")), encoding="utf-8")
    print(f"Imported {len(entries)} H28 passes, {len(days)} recent days, "
          f"{total_history_cells} historical KIRI cells")


if __name__ == "__main__":
    main()
