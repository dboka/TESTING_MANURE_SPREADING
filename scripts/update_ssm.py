"""Append recent actual SSM samples using existing public monthly histories.

The immutable reference is never rebuilt by operational updates. This runner
needs CDSE_USER and CDSE_PASSWORD; no ten-year raw archive is needed on CI.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from ssm_archive import ROOT, PASS_START, Tokens, catalog, export_months, export_overpasses, grid, load_env, read_json, sample, write_gzip, write_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path)
    args = parser.parse_args()
    load_env(args.env_file)
    out = ROOT / "data/ssm"
    index = read_json(out / "index.json")
    hsaf, ids, lon, lat, digest = grid()
    if index["reference"]["grid_sha256"] != digest or index["cell_count"] != len(ids):
        raise ValueError("SSM update grid differs from reference")
    after = min(date.today()-timedelta(days=30), date.fromisoformat(index["latest_product_date"])-timedelta(days=7))
    products = catalog(after.isoformat(), date.today().isoformat())
    if not products:
        raise RuntimeError("No recent SSM products in catalogue")
    known = {p["date"]: p for p in index["sources"]}
    additions = [p for p in products if p["date"] >= index["history_dates"][0] and
                 (p["date"] not in known or known[p["date"]]["Id"] != p["Id"])]
    if not additions and index.get("overpasses"):
        print("SSM already up to date")
        return
    last = max(index["latest_product_date"], products[-1]["date"])
    start = date(int(last[:4]), 1, 1) - timedelta(days=12)
    days = [(start+timedelta(days=n)).isoformat() for n in range((date.fromisoformat(last)-start).days+1)]
    day_positions = {day: i for i, day in enumerate(days)}
    history = np.full((len(ids), len(days)), 255, dtype="u1")
    positions = {str(c): i for i, c in enumerate(ids)}
    for code, group in index["municipalities"].items():
        offsets = [positions[c] for c in group["cell_ids"]]
        for month in group["history"]:
            data = np.frombuffer(gzip.decompress((out / month["path"]).read_bytes()), dtype="u1").reshape(len(offsets), len(month["dates"]))
            for n, day in enumerate(month["dates"]):
                if day in day_positions:
                    history[offsets, day_positions[day]] = data[:, n]
    tokens = Tokens()
    for p in additions:
        values, tags = sample(p, tokens, lon, lat)
        known[p["date"]] = {k: p.get(k) for k in ("date", "Id", "Name") } | tags
        if p["date"] in day_positions:
            history[:, day_positions[p["date"]]] = values
        print(f"SSM updated {p['date']}", flush=True)
    current = np.full((len(ids), 3), 255, dtype="u1")
    for n in range(len(days)):
        valid = history[:, n] <= 200
        current[valid, 0] = history[valid, n]
        current[valid, 1], current[valid, 2] = n & 255, n >> 8
    for code, group in index["municipalities"].items():
        group["history"] = export_months(out, history, days, [positions[c] for c in group["cell_ids"]], code)
    path = f"current/{hashlib.sha256(current.tobytes()).hexdigest()[:16]}.bin.gz"
    write_gzip(out / path, current.tobytes())
    overpasses = export_overpasses(out, history, days, list(known.values()), index.get("overpasses", []))
    index.update(current_path=path, history_dates=days, latest_product_date=last,
                 overpasses=overpasses, overpasses_start=PASS_START,
                 latest_observation_date=next((days[n] for n in reversed(range(len(days))) if (history[:, n] <= 200).any()), None),
                 sources=[known[d] for d in sorted(known) if d >= days[0]],
                 updated_at_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    write_json(out / "index.json", index)


if __name__ == "__main__":
    main()
