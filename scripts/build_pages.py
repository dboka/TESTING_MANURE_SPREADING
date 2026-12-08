"""Build the CLIDATA-free Pages artifact from an explicit file allowlist."""

from __future__ import annotations

import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "_site"
FILES = (
    "index.html",
    "data/municipalities.geojson",
    "data/archive/index.json",
    "data/risk_history/index.json",
    "data/snow/config.json",
    "data/snow/forecast.json",
)
DIRECTORIES = (
    "src",
    "vendor",
    "data/grid_static",
    "data/snow/layouts",
    "data/tiles",
)
FORBIDDEN_SUFFIXES = {".csv", ".parquet", ".sqlite", ".db", ".rdata"}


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
    files = [path for path in OUTPUT.rglob("*") if path.is_file()]
    for path in files:
        relative = path.relative_to(OUTPUT)
        if path.suffix.lower() in FORBIDDEN_SUFFIXES or any(
            word in relative.as_posix().lower() for word in ("clidata", "tpt15", "htdry", "frost")
        ):
            raise RuntimeError(f"Forbidden Pages file: {relative}")
    print(f"Pages artifact: {len(files)} public files")


if __name__ == "__main__":
    main()
