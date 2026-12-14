"""Refresh independent public products and retain compact, immutable forecast versions."""

from __future__ import annotations

import gzip
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from update_snow import ROOT, write_json


ARCHIVE = ROOT / "data" / "forecast_history"
STATUS = ROOT / "data" / "nightly" / "status.json"
PRODUCTS = {
    "snow": ("update_snow.py", ROOT / "data" / "snow" / "forecast.json"),
    "precipitation": ("update_precipitation.py", ROOT / "data" / "precipitation" / "forecast.json"),
    "hsaf_h28": ("update_hsaf_h28.py", ROOT / "data" / "hsaf" / "index.json"),
}


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def archive_forecasts(outcomes: dict, captured: str) -> None:
    index_path = ARCHIVE / "index.json"
    index = json.loads(index_path.read_text(encoding="utf-8")) if index_path.exists() else {"version": 1, "snapshots": []}
    versions = {}
    for product in ("snow", "precipitation"):
        path = PRODUCTS[product][1]
        raw = path.read_bytes()
        payload = json.loads(raw)
        digest = payload["source_sha256"]
        relative = f"versions/{product}/{digest}.json.gz"
        target = ARCHIVE / relative
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            with gzip.open(target, "wb", compresslevel=6) as stream:
                stream.write(raw)
        versions[product] = {
            "path": relative,
            "source_sha256": digest,
            "issue_utc": payload.get("issued_at_utc") or payload.get("version_time_utc"),
            "updated": outcomes[product]["ok"],
        }
    hsaf = json.loads(PRODUCTS["hsaf_h28"][1].read_text(encoding="utf-8"))
    snapshot = {
        "date_utc": captured[:10], "captured_at_utc": captured,
        "forecasts": versions, "hsaf_latest_pass_utc": hsaf["latest_pass_utc"],
        "hsaf_updated": outcomes["hsaf_h28"]["ok"],
    }
    index["snapshots"] = [item for item in index["snapshots"] if item["date_utc"] != snapshot["date_utc"]] + [snapshot]
    write_json(index_path, index)


def main() -> int:
    outcomes = {}
    for product, (script, _) in PRODUCTS.items():
        run = subprocess.run([sys.executable, str(ROOT / "scripts" / script)],
                             cwd=ROOT, capture_output=True, text=True, env=os.environ.copy())
        output = (run.stdout + run.stderr).strip()
        outcomes[product] = {
            "ok": run.returncode == 0,
            "attempted_at_utc": now(),
            "message": output.splitlines()[-1][:300] if output else "",
        }
        print(f"{product}: exit {run.returncode}\n{output[-3000:]}", flush=True)
        if product == "hsaf_h28" and run.returncode and os.getenv("GITHUB_ACTIONS") == "true":
            # The runner has a clean checkout. Never publish a partial H28 write.
            subprocess.run(["git", "restore", "--", "data/hsaf"], cwd=ROOT, check=True)
            subprocess.run(["git", "clean", "-fd", "--", "data/hsaf"], cwd=ROOT, check=True)
    captured = now()
    archive_forecasts(outcomes, captured)
    write_json(STATUS, {"updated_at_utc": captured, "products": outcomes})
    write_json(ROOT / "data" / "precipitation" / "status.json", outcomes["precipitation"])
    for product, result in outcomes.items():
        if not result["ok"]:
            print(f"::warning::{product} refresh failed; retained the last valid data", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
