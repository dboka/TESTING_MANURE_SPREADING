"""Reconstruct the frost model for map entries or an explicit daily date range."""

import argparse
import hashlib
import json
import os
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

import update_thermal as model

ROOT = model.ROOT
OUTPUT = model.OUTPUT / "history"


def targets(start=None, end=None):
    if start is not None:
        if end is None or end < start:
            raise ValueError("A daily range needs an end date on or after its start")
        return [{"key": (day := start + timedelta(days=n)).isoformat(),
                 "at": datetime.combine(day, time(12), model.RIGA).isoformat(),
                 "daily_model": True}
                for n in range((end-start).days+1)]
    daily = {entry["date"]: {"key": entry["date"],
             "at": entry.get("display_end_utc", f"{entry['date']}T12:00:00Z")}
             for entry in json.loads((ROOT / "data/risk_history/index.json").read_bytes())["entries"]}
    for entry in json.loads((ROOT / "data/archive/index.json").read_bytes())["snapshots"]:
        if entry.get("config_path"):
            daily[entry["date"]] = {"key": entry["date"], "at": entry["captured_at_utc"]}
    result = list(daily.values())
    for entry in json.loads((ROOT / "data/operational/index.json").read_bytes())["snapshots"]:
        result.append({"key": f"operational:{entry['id']}", "at": entry["slot_local"]})
    return sorted(result, key=lambda item: datetime.fromisoformat(item["at"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", type=date.fromisoformat)
    parser.add_argument("--end", type=date.fromisoformat)
    parser.add_argument("--env-file", type=Path)
    args = parser.parse_args()
    if bool(args.start) != bool(args.end):
        parser.error("--start and --end must be provided together")
    if args.env_file:
        for line in args.env_file.read_text(encoding="utf-8-sig").splitlines():
            if line.strip() and not line.lstrip().startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip().strip("\"'"))
    entries = targets(args.start, args.end)
    config_bytes = (model.OUTPUT / "config.json").read_bytes()
    config = json.loads(config_bytes)
    geo = model.grid_geometry()
    spatial = model.Kriging(Path(os.getenv("KIRI_FROST_COVARIATES",
                            Path.home() / "Desktop/interpolacija_Qgis/Kodi/interpolacija")), geo[0], geo[1], config)
    signature = hashlib.sha256(config_bytes + spatial.signature.encode()).hexdigest()
    dates = [datetime.fromisoformat(item["at"]).astimezone(timezone.utc) for item in entries]
    first = model.initial_hour(min(dates), config) - model.ONE_HOUR
    print(f"Read hourly history {model.iso(first)} to {model.iso(max(dates))}", flush=True)
    observations, stations = model.read_climate(first, max(dates), config)
    print(f"Read {len(observations)} hours, {len(stations)} station versions", flush=True)
    deep = json.loads((ROOT / "data/frost/stations.json").read_bytes())
    generated = datetime.now(timezone.utc)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    index_path = OUTPUT / "index.json"
    index = json.loads(index_path.read_bytes()) if index_path.exists() else {
        "version": 1, "model_version": config["version"], "entries": {}}
    if index["model_version"] != config["version"]:
        raise ValueError("Existing history uses a different model version")
    with TemporaryDirectory(prefix="kiri-thermal-history-") as temporary:
        checkpoint = Path(temporary)
        for entry, stamp in zip(entries, dates):
            name = entry["key"].replace("operational:", "")
            destination = OUTPUT / name
            metadata, metrics, state = model.summarize(observations, stamp, checkpoint, config,
                                                       signature, stations, geo, deep, spatial)
            metadata.update(reconstructed=True, reference_time_utc=model.iso(stamp),
                            reconstruction_note="Pašreizējā modeļa vēsturisks pārrēķins",
                            config_sha256=hashlib.sha256(config_bytes).hexdigest(),
                            spatial_sha256=spatial.signature,
                            input_hour_count=sum(label <= stamp.strftime(model.CSV_TIME) for label in observations))
            if entry.get("daily_model"):
                metadata.update(daily_model=True, reference_timezone="Europe/Riga",
                                reference_hour_local="12:00")
            model.publish(checkpoint, metadata, metrics, state, generated)
            destination.mkdir(exist_ok=True)
            for filename in ("latest.json", "metrics.bin.gz"):
                (destination / filename).write_bytes((checkpoint / filename).read_bytes())
            index["entries"][entry["key"]] = {"path": name, "reference_time_utc": model.iso(stamp),
                                             **({"daily_model": True, "date": entry["key"],
                                                 "reference_hour_local": "12:00"} if entry.get("daily_model") else {})}
            print(entry["key"], metadata["data_time_utc"], metadata["counts"], flush=True)
    index["entries"] = dict(sorted(index["entries"].items()))
    temporary_index = index_path.with_suffix(".json.tmp")
    temporary_index.write_text(json.dumps(index, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    temporary_index.replace(index_path)


if __name__ == "__main__":
    main()
