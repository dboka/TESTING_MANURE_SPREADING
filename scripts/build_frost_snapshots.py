"""Replay thermal-only publication slots without reading observations after a slot."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

import update_thermal as model
from thermal_snapshots import archive_product, slots_between


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", type=datetime.fromisoformat, required=True)
    parser.add_argument("--end", type=datetime.fromisoformat, required=True)
    parser.add_argument("--env-file", type=Path)
    args = parser.parse_args()
    slots = list(slots_between(args.start, args.end))
    if not slots:
        parser.error("The range contains no publication slots")
    if args.env_file:
        for line in args.env_file.read_text(encoding="utf-8-sig").splitlines():
            if line.strip() and not line.lstrip().startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip().strip("\"'"))
    config_bytes = (model.OUTPUT / "config.json").read_bytes()
    config = json.loads(config_bytes)
    geo = model.grid_geometry()
    spatial = model.Kriging(Path(os.getenv("KIRI_FROST_COVARIATES",
        Path.home() / "Desktop/interpolacija_Qgis/Kodi/interpolacija")), geo[0], geo[1], config)
    signature = hashlib.sha256(config_bytes + spatial.signature.encode()).hexdigest()
    first = model.initial_hour(slots[0].astimezone(timezone.utc), config) - model.ONE_HOUR
    stop = slots[-1].astimezone(timezone.utc)
    print(f"Read observations {model.iso(first)} to {model.iso(stop)}; replay {len(slots)} slots", flush=True)
    hours, stations = model.read_climate(first, stop, config)
    print(f"Read {len(hours)} hours and {len(stations)} station versions", flush=True)
    deep = json.loads((model.ROOT / "data/frost/stations.json").read_bytes())
    generated = datetime.now(timezone.utc)
    output = model.OUTPUT / "history"
    with TemporaryDirectory(prefix="kiri-frost-slots-") as temporary:
        staging = Path(temporary)
        def capture(metadata, metrics, reference):
            metadata.update(config_sha256=hashlib.sha256(config_bytes).hexdigest(),
                            spatial_sha256=spatial.signature)
            model.publish(staging, metadata, metrics, (reference, None, signature), generated)
            archive_product(output, metadata, (staging / "metrics.bin.gz").read_bytes(),
                            reference, reconstructed=True)
            print(f"Saved {reference.astimezone(model.RIGA).isoformat()} observations {metadata['data_time_utc']} classes {metadata['counts']}", flush=True)
        model.summarize(hours, stop, staging, config, signature, stations, geo, deep, spatial,
                        snapshot_stops=[s.astimezone(timezone.utc) for s in slots], on_snapshot=capture)


if __name__ == "__main__":
    main()
