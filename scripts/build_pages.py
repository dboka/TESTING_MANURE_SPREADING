"""Build Pages from display data while excluding raw sources and credentials."""

from __future__ import annotations

import shutil
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "_site"
FILES = (
    "assets/lvgmc-logo.jpg",
    "index.html",
    "forecast-history.html",
    "FROST_METHODOLOGY.md",
    "SSM_METHODOLOGY.md",
    "reports/Sasaluma_modela_metodologija_V4_ar_atsaucem.docx",
    "data/thermal/config.json",
    "data/thermal/latest.json",
    "data/thermal/metrics.bin.gz",
    "data/municipalities.geojson",
    "data/archive/index.json",
    "data/risk_history/index.json",
    "data/snow/config.json",
    "data/snow/forecast.json",
    "data/precipitation/forecast.json",
    "data/precipitation/status.json",
    "data/nightly/status.json",
    "data/operational/index.json",
    "data/operational/status.json",
    "data/frost/latest.json",
    "data/frost/stations.json",
)
DIRECTORIES = (
    "src",
    "vendor",
    "data/grid_static",
    "data/snow/layouts",
    "data/tiles",
    "data/hsaf",
    "data/ssm",
    "data/ifs",
    "data/forecast_history",
    "data/operational/objects",
    "data/operational/snapshots",
)
FORBIDDEN_SUFFIXES = {".csv", ".parquet", ".sqlite", ".db", ".rdata"}


def copy_json(relative: str) -> None:
    source = ROOT / relative
    if not source.is_file() or source.is_symlink() or source.suffix != ".json":
        raise RuntimeError(f"Missing or linked display JSON: {source}")
    destination = OUTPUT / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)


def main() -> None:
    if OUTPUT.exists():
        raise RuntimeError(f"Build output already exists: {OUTPUT}")
    for relative in FILES:
        source = ROOT / relative
        if not source.is_file() or source.is_symlink():
            raise RuntimeError(f"Missing or linked public file: {source}")
        destination = OUTPUT / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
    for relative in DIRECTORIES:
        source = ROOT / relative
        if not source.is_dir():
            raise RuntimeError(f"Missing public directory: {source}")
        if any(path.is_symlink() for path in source.rglob("*")):
            raise RuntimeError(f"Linked file in public directory: {source}")
        shutil.copytree(source, OUTPUT / relative)
    for source in (ROOT / "data/frost/history").glob("*.json"):
        if not source.stem.isdigit():
            raise RuntimeError(f"Unexpected frost history file: {source.name}")
        copy_json(source.relative_to(ROOT).as_posix())
    # Ship the active model's indexed products; retain older versions in Git.
    # Including superseded V3 metric grids would exceed the Pages size limit.
    copy_json("data/thermal/history/index.json")
    thermal = json.loads((ROOT / "data/thermal/history/index.json").read_bytes())
    for entry in thermal["entries"].values():
        relative = Path(entry["path"])
        if relative.is_absolute() or ".." in relative.parts:
            raise RuntimeError(f"Invalid thermal history path: {relative}")
        for name in ("latest.json", "metrics.bin.gz"):
            source = ROOT / "data/thermal/history" / relative / name
            if not source.is_file() or source.is_symlink():
                raise RuntimeError(f"Missing or linked thermal file: {source}")
            destination = OUTPUT / source.relative_to(ROOT)
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
    archive = json.loads((ROOT / "data/archive/index.json").read_text(encoding="utf-8"))
    for entry in archive["snapshots"]:
        for key in ("forecast_path", "config_path", "frost_path", "stations_path"):
            relative = Path(entry[key])
            if relative.parts[0] != "snapshots" or relative.name not in {
                "forecast.json", "config.json", "frost.json", "stations.json"
            }:
                raise RuntimeError(f"Unexpected archive path: {relative}")
            copy_json((Path("data/archive") / relative).as_posix())
    history = json.loads((ROOT / "data/risk_history/index.json").read_text(encoding="utf-8"))
    for entry in history["entries"]:
        if entry["path"] != f"{entry['date']}.json":
            raise RuntimeError(f"Unexpected risk history path: {entry['path']}")
        copy_json(f"data/risk_history/{entry['path']}")
    files = [path for path in OUTPUT.rglob("*") if path.is_file()]
    for path in files:
        relative = path.relative_to(OUTPUT)
        if path.suffix.lower() in FORBIDDEN_SUFFIXES or any(
            word in relative.as_posix().lower() for word in ("clidata", "tpt15", "htdry", "source")
        ):
            raise RuntimeError(f"Forbidden Pages file: {relative}")
    size = sum(path.stat().st_size for path in files)
    if size >= 1_000_000_000:
        raise RuntimeError(f"Pages artifact exceeds 1 GB: {size} bytes")
    print(f"Pages artifact: {len(files)} public files")


if __name__ == "__main__":
    main()
