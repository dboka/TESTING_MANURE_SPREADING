"""Update the local thermal preview hourly, without publishing or fetching forecasts."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")
import update_thermal as model

ROOT = model.ROOT
OUTPUT = ROOT / "data/local/thermal"
UTC = timezone.utc


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    temporary.replace(path)


def clock_slots(start, stop):
    """Use Riga clock hours; UTC iteration handles both daylight-saving changes."""
    at = start.replace(minute=0, second=0, microsecond=0)
    while at <= stop:
        if at.astimezone(model.RIGA).hour in (0, 6, 12, 18):
            yield at
        at += timedelta(hours=1)


def archive_clock(output, metadata, compressed, reference, index):
    if reference.astimezone(model.RIGA).hour not in (0, 6, 12, 18) or reference.minute or reference.second:
        raise ValueError("Snapshots must use 00:00, 06:00, 12:00 or 18:00 Riga time")
    data_time = datetime.fromisoformat(metadata["data_time_utc"].replace("Z", "+00:00"))
    if data_time != reference:
        # A previous hour must never be relabelled as the requested clock state.
        raise ValueError("A clock snapshot requires observations for its exact hour")
    ident = reference.strftime("%Y%m%dT%H%M%SZ")
    key = f"clock:{model.iso(reference)}"
    if key in index["entries"]:
        return
    path = f"slots/{ident}"
    destination = output / path
    destination.mkdir(parents=True, exist_ok=True)
    archived = {**metadata, "thermal_snapshot": True, "reference_time_utc": model.iso(reference),
                "snapshot_time_utc": model.iso(reference), "slot_local": reference.astimezone(model.RIGA).isoformat(),
                "local_preview": True}
    (destination / "metrics.bin.gz").write_bytes(compressed)
    write_json(destination / "latest.json", archived)
    index["entries"][key] = {"path": path, "reference_time_utc": model.iso(reference),
        "slot_local": reference.astimezone(model.RIGA).isoformat(), "thermal_snapshot": True,
        "reconstructed": False, "data_time_utc": metadata["data_time_utc"], "metrics_sha256": metadata["metrics_sha256"]}
    write_json(output / "index.json", index)


def calculate(now, output=OUTPUT):
    stop = now.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
    output.mkdir(parents=True, exist_ok=True)
    checkpoint_path = output / "checkpoint.npz"
    if not checkpoint_path.exists():
        shutil.copy2(model.OUTPUT / "checkpoint.npz", checkpoint_path)
    config_bytes = (model.OUTPUT / "config.json").read_bytes()
    config = json.loads(config_bytes)
    geo = model.grid_geometry()
    directory = Path(os.getenv("KIRI_FROST_COVARIATES", Path.home() / "Desktop/interpolacija_Qgis/Kodi/interpolacija")).resolve()
    spatial = model.Kriging(directory, geo[0], geo[1], config)
    signature = hashlib.sha256(config_bytes + spatial.signature.encode()).hexdigest()
    checkpoint, _ = model.read_checkpoint(output, f"{geo[2]}:{signature}", len(geo[0]), stop)
    first = model.initial_hour(stop, config) - model.ONE_HOUR
    if checkpoint and checkpoint > stop - timedelta(days=config["archive_max_days"]):
        first = min(checkpoint, stop - (config["revision_hours"] + config["stale_hours"] + 1) * model.ONE_HOUR)
    print(f"Read hourly observations through {model.iso(stop)}", flush=True)
    hours, stations = model.read_climate(first, stop, config)
    print(f"Read {len(hours)} hourly periods", flush=True)
    deep = json.loads((ROOT / "data/frost/stations.json").read_bytes())
    history = output / "history"
    index_path = history / "index.json"
    index = json.loads(index_path.read_bytes()) if index_path.exists() else {"version": 1, "model_version": config["version"], "entries": {}}
    last_published = json.loads((model.OUTPUT / "latest.json").read_bytes())
    beginning = datetime.fromisoformat(last_published["data_time_utc"].replace("Z", "+00:00")) + model.ONE_HOUR
    beginning = max(beginning, stop - timedelta(days=3))
    slots = [slot for slot in clock_slots(beginning, stop)
             if f"clock:{model.iso(slot)}" not in index["entries"] and slot.strftime(model.CSV_TIME) in hours]
    with TemporaryDirectory(prefix="kiri-local-hour-") as temporary:
        staging = Path(temporary)
        def capture(metadata, metrics, reference):
            if metadata["data_time_utc"] != model.iso(reference):
                return
            model.publish(staging, metadata, metrics, (reference, None, signature), now)
            archive_clock(history, metadata, (staging / "metrics.bin.gz").read_bytes(), reference, index)
            print(f"Saved clock state {reference.astimezone(model.RIGA).isoformat()}", flush=True)
        metadata, metrics, state = model.summarize(hours, stop, output, config, signature, stations, geo, deep, spatial,
            snapshot_stops=slots, on_snapshot=capture)
    metadata.update(local_preview=True, reference_time_utc=model.iso(stop),
                    config_sha256=hashlib.sha256(config_bytes).hexdigest(), spatial_sha256=spatial.signature)
    model.publish(output, metadata, metrics, state, now)
    write_json(ROOT / "data/local/runtime.json", {"version": 1, "thermal_latest": "data/local/thermal/latest.json",
        "thermal_history": "data/local/thermal/history/index.json", "hourly_observations": True})
    write_json(output / "status.json", {"ok": True, "attempted_at_utc": model.iso(now),
        "reference_time_utc": model.iso(stop), "data_time_utc": metadata["data_time_utc"]})
    print(f"Local thermal state: {metadata['data_time_utc']}; requested {model.iso(stop)}", flush=True)
    return metadata


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as-of", type=datetime.fromisoformat)
    args = parser.parse_args()
    now = args.as_of or datetime.now(UTC)
    if now.tzinfo is None:
        parser.error("--as-of must include a time zone")
    try:
        calculate(now)
    except Exception:
        write_json(OUTPUT / "status.json", {"ok": False, "attempted_at_utc": model.iso(now),
            "message": "Local hourly observations or calculation unavailable; retained the previous valid result"})
        raise


if __name__ == "__main__":
    main()
