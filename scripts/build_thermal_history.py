"""Reconstruct the current frost model for every existing map selector entry."""

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

import update_thermal as model

ROOT = model.ROOT
OUTPUT = model.OUTPUT / "history"


def targets():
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
    entries = targets()
    config_bytes = (model.OUTPUT / "config.json").read_bytes()
    config = json.loads(config_bytes)
    geo = model.grid_geometry()
    spatial = model.Kriging(Path.home() / "Desktop/interpolacija_Qgis/Kodi/interpolacija", geo[0], geo[1], config)
    signature = hashlib.sha256(config_bytes + spatial.signature.encode()).hexdigest()
    dates = [datetime.fromisoformat(item["at"]).astimezone(timezone.utc) for item in entries]
    first = model.initial_hour(min(dates), config) - model.ONE_HOUR
    observations, stations = model.read_climate(first, max(dates), config)
    deep = json.loads((ROOT / "data/frost/stations.json").read_bytes())
    generated = datetime.now(timezone.utc)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    index = {"version": 1, "model_version": config["version"], "entries": {}}
    with TemporaryDirectory(prefix="kiri-thermal-history-") as temporary:
        checkpoint = Path(temporary)
        for entry, stamp in zip(entries, dates):
            name = entry["key"].replace("operational:", "")
            destination = OUTPUT / name
            metadata, metrics, state = model.summarize(observations, stamp, checkpoint, config,
                                                       signature, stations, geo, deep, spatial)
            metadata.update(reconstructed=True, reference_time_utc=model.iso(stamp),
                            reconstruction_note="Pašreizējā modeļa vēsturisks pārrēķins")
            model.publish(checkpoint, metadata, metrics, state, generated)
            destination.mkdir(exist_ok=True)
            for filename in ("latest.json", "metrics.bin.gz"):
                (destination / filename).write_bytes((checkpoint / filename).read_bytes())
            index["entries"][entry["key"]] = {"path": name, "reference_time_utc": model.iso(stamp)}
            print(entry["key"], metadata["data_time_utc"], metadata["counts"], flush=True)
    (OUTPUT / "index.json").write_text(json.dumps(index, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


if __name__ == "__main__":
    main()
