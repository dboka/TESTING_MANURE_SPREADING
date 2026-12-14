"""Reject raw CLIDATA sources and connection details from the public repo."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EXACT = {
    ".gitignore", ".github/workflows/pages.yml", ".github/workflows/ifs-moisture.yml", ".github/workflows/ascat625.yml", ".github/workflows/lvgmc-forecasts.yml", "README.md", "index.html",
    "requirements-public.txt", "data/municipalities.geojson",
    "data/archive/index.json", "data/risk_history/index.json",
    "data/snow/config.json", "data/snow/forecast.json",
    "data/precipitation/forecast.json", "data/precipitation/status.json",
    "data/frost/latest.json", "data/frost/stations.json",
    "data/ifs/forecast.json", "requirements-ifs.txt", "requirements-ascat.txt",
    "scripts/audit_public.py", "scripts/build_pages.py",
    "scripts/update_snow.py", "scripts/snow_history.py",
    "scripts/update_precipitation.py", "scripts/update_lvgmc.py", "scripts/test_update_precipitation.py",
    "scripts/update_ifs_moisture.py", "scripts/import_hsaf.py",
    "scripts/ascat625_common.py", "scripts/update_ascat625.py",
    "scripts/validate_ascat625.py",
}
PREFIXES = ("src/", "vendor/", "data/grid_static/", "data/snow/layouts/", "data/tiles/",
            "data/frost/history/", "data/archive/snapshots/", "data/risk_history/", "data/hsaf/", "data/ascat625/")
FORBIDDEN_SUFFIXES = {".csv", ".parquet", ".sqlite", ".db", ".rdata"}
CONNECTION_PATTERN = re.compile(r"postgres|password|passwd|secret|jdbc|dsn|db_host|db_user|connection|C:\\\\Users\\\\", re.I)


def main() -> None:
    output = subprocess.check_output(["git", "ls-files", "--cached", "-z"], cwd=ROOT)
    paths = [Path(raw.decode("utf-8")) for raw in output.split(b"\0") if raw]
    if not paths:
        raise RuntimeError("No files are staged or tracked")
    for path in paths:
        relative = path.as_posix()
        if relative not in EXACT and not relative.startswith(PREFIXES):
            raise RuntimeError(f"File outside public allowlist: {relative}")
        if path.suffix.lower() in FORBIDDEN_SUFFIXES or any(
            term in relative.lower() for term in ("clidata", "tpt15", "htdry", "source")
        ):
            raise RuntimeError(f"Forbidden tracked file: {relative}")
        if (ROOT / path).is_symlink():
            raise RuntimeError(f"Linked tracked file: {relative}")
        if relative.startswith(("data/frost/", "data/archive/", "data/risk_history/")):
            text = (ROOT / path).read_text(encoding="utf-8")
            if CONNECTION_PATTERN.search(text) or "CLIDATA" in text.upper() or "RDATA" in text.upper():
                raise RuntimeError(f"Possible connection detail in {relative}")
    tracked = {path.as_posix() for path in paths}
    archive = json.loads((ROOT / "data/archive/index.json").read_text(encoding="utf-8"))
    for entry in archive["snapshots"]:
        for key in ("forecast_path", "config_path", "frost_path", "stations_path"):
            if f"data/archive/{entry[key]}" not in tracked:
                raise RuntimeError(f"Untracked archive display file: {entry[key]}")
    history = json.loads((ROOT / "data/risk_history/index.json").read_text(encoding="utf-8"))
    for entry in history["entries"]:
        if f"data/risk_history/{entry['path']}" not in tracked:
            raise RuntimeError(f"Untracked risk history file: {entry['path']}")
    print(f"Audited {len(paths)} public tracked files; raw sources and connection details excluded")


if __name__ == "__main__":
    main()
