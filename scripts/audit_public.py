"""Reject any tracked file outside the public testing allowlist."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EXACT = {
    ".gitignore", ".github/workflows/pages.yml", "README.md", "index.html",
    "requirements-public.txt", "data/municipalities.geojson",
    "data/archive/index.json", "data/risk_history/index.json",
    "data/snow/config.json", "data/snow/forecast.json",
    "scripts/audit_public.py", "scripts/build_pages.py",
    "scripts/update_snow.py", "scripts/snow_history.py",
}
PREFIXES = ("src/", "vendor/", "data/grid_static/", "data/snow/layouts/", "data/tiles/")
FORBIDDEN_SUFFIXES = {".csv", ".parquet", ".sqlite", ".db", ".rdata"}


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
            term in relative.lower() for term in ("clidata", "tpt15", "htdry", "frost")
        ):
            raise RuntimeError(f"Forbidden tracked file: {relative}")
        if (ROOT / path).is_symlink():
            raise RuntimeError(f"Linked tracked file: {relative}")
    for relative, key in (("data/archive/index.json", "snapshots"),
                          ("data/risk_history/index.json", "entries")):
        if json.loads((ROOT / relative).read_text(encoding="utf-8")).get(key) != []:
            raise RuntimeError(f"Private history found in {relative}")
    print(f"Audited {len(paths)} public tracked files; no CLIDATA paths or data formats")


if __name__ == "__main__":
    main()
