"""Store each distinct validated LVĢMC snow forecast as one Parquet file."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

import pandas as pd
import pyarrow.parquet as parquet


def utc_text(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def write_json(path: Path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    temporary.replace(path)


def archive_version(frame: pd.DataFrame, source_sha256: str, last_modified: str | None,
                    downloaded_at_utc: str, history_dir: Path):
    """Return the version record and whether a new file was created."""
    index_path = history_dir / "index.json"
    index = json.loads(index_path.read_text(encoding="utf-8")) if index_path.exists() else {"versions": []}
    existing = next((entry for entry in index["versions"] if entry["source_sha256"] == source_sha256), None)
    if existing:
        if not (history_dir / existing["file"]).exists():
            raise FileNotFoundError(f"History index points to missing file: {existing['file']}")
        return existing, False

    version_time = (
        parsedate_to_datetime(last_modified).astimezone(timezone.utc)
        if last_modified else datetime.fromisoformat(downloaded_at_utc.replace("Z", "+00:00"))
    )
    version_time_utc = utc_text(version_time)
    filename = f"{version_time:%Y%m%dT%H%M%SZ}_{source_sha256[:12]}.parquet"
    history_dir.mkdir(parents=True, exist_ok=True)
    path = history_dir / filename
    temporary = path.with_suffix(".parquet.tmp")
    point_ids = frame.Lat.map(lambda value: f"{value:.3f}") + "_" + \
                frame.Lon.map(lambda value: f"{value:.3f}")
    if point_ids.nunique() != len(frame[["Lat", "Lon"]].drop_duplicates()):
        raise ValueError("Forecast points collide when rounded to the stable point ID")
    records = pd.DataFrame({
        "point_id": point_ids,
        "lat": frame.Lat.astype("float32"),
        "lon": frame.Lon.astype("float32"),
        "forecast_hour_utc": frame.Datetime,
        "snow_depth_cm": frame.Value.astype("float32"),
        "version_time_utc": pd.Timestamp(version_time_utc),
        "downloaded_at_utc": pd.Timestamp(downloaded_at_utc),
    })
    records.to_parquet(temporary, engine="pyarrow", compression="zstd", index=False)
    if parquet.ParquetFile(temporary).metadata.num_rows != len(records):
        temporary.unlink()
        raise ValueError("History Parquet row count does not match the validated CSV")
    temporary.replace(path)

    entry = {
        "source_sha256": source_sha256,
        "version_time_utc": version_time_utc,
        "downloaded_at_utc": downloaded_at_utc,
        "source_last_modified": last_modified,
        "file": filename,
        "rows": len(records),
        "points": records.point_id.nunique(),
        "first_forecast_hour_utc": utc_text(frame.Datetime.min().to_pydatetime()),
        "last_forecast_hour_utc": utc_text(frame.Datetime.max().to_pydatetime()),
    }
    index["versions"].append(entry)
    write_json(index_path, index)
    return entry, True
