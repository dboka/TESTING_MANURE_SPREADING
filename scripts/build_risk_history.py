"""Publish compact frost-only reconstructions for days without a saved KIRI map."""

from __future__ import annotations

import json
import sqlite3
import zlib
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "data" / "risk_history"
RIGA = ZoneInfo("Europe/Riga")


def write_json(path: Path, payload: dict) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    temporary.replace(path)


def utc_text(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def main() -> None:
    archive = json.loads((ROOT / "data" / "archive" / "index.json").read_text(encoding="utf-8"))
    first_date = min(date.fromisoformat(entry["date"]) for entry in archive["snapshots"])
    latest = json.loads((ROOT / "data" / "frost" / "latest.json").read_text(encoding="utf-8"))
    station_source = json.loads((ROOT / "data" / "frost" / "stations.json").read_text(encoding="utf-8"))
    if latest["cell_count"] != len(latest["cell_ids"]):
        raise ValueError("Frost cell IDs do not match the surface size")
    station_histories = {station["id"]: {day: value for day, value in station["history"]}
                         for station in station_source["stations"]}
    OUTPUT.mkdir(parents=True, exist_ok=True)
    entries = []
    with sqlite3.connect(ROOT / "data" / "frost" / "frost.sqlite") as db:
        surfaces = db.execute("SELECT observed_date, station_count, grid_layout_hash, source_hash, "
                              "values_milli_zlib FROM surfaces ORDER BY observed_date")
        for observed_text, count, layout_hash, source_hash, compressed in surfaces:
            observed = date.fromisoformat(observed_text)
            display = observed + timedelta(days=1)
            if display < first_date or display > datetime.now(RIGA).date() or count != 6:
                continue
            if layout_hash != latest["geometry_layout_hash"]:
                continue
            values = np.frombuffer(zlib.decompress(compressed), dtype="<i2")
            if len(values) != latest["cell_count"]:
                raise ValueError(f"Frost surface size differs on {observed}")
            stations = []
            for station in station_source["stations"]:
                value = station_histories[station["id"]].get(observed_text)
                if value is None:
                    raise ValueError(f"Missing {observed} value for {station['id']}")
                stations.append({"id": station["id"], "name": station["name"],
                                 "lat": station["lat"], "lon": station["lon"], "value_c": value})
            start_local = datetime.combine(display, time.min, RIGA)
            end_local = datetime.combine(display + timedelta(days=1), time.min, RIGA)
            hours = []
            current = start_local.astimezone(timezone.utc)
            while current < end_local.astimezone(timezone.utc):
                hours.append(utc_text(current))
                current += timedelta(hours=1)
            payload = {
                "date": display.isoformat(), "observed_date": observed_text,
                "data_time_utc": utc_text(start_local),
                "display_end_utc": utc_text(end_local - timedelta(seconds=1)),
                "grid_layout_hash": layout_hash, "source_hash": source_hash,
                "station_count": count, "hours_utc": hours,
                "values_milli": values.tolist(), "stations": stations,
            }
            path = OUTPUT / f"{display.isoformat()}.json"
            if not path.exists() or json.loads(path.read_text(encoding="utf-8")).get("source_hash") != source_hash:
                write_json(path, payload)
            entries.append({"date": display.isoformat(), "path": path.name,
                            "observed_date": observed_text, "source_hash": source_hash})
    write_json(OUTPUT / "index.json", {"first_date": first_date.isoformat(), "entries": entries})
    print(f"Published {len(entries)} frost-only historical days", flush=True)


if __name__ == "__main__":
    main()
