"""Validate published ASCAT archives and optional complete H129 climatology."""

from __future__ import annotations

import gzip
import json
import math
import struct
from collections import defaultdict
from pathlib import Path

from ascat625_common import ROOT


def main() -> None:
    base = ROOT / "data/ascat625"
    index = json.loads((base / "index.json").read_text(encoding="utf-8"))
    grid = json.loads((base / "points.json").read_text(encoding="utf-8"))
    points = {row[0]: row[1:] for row in grid["points"]}
    assert index["product"] == "H122" and index["unit"] == "percent saturation"
    assert index["first_date"] == "2026-12-03"
    assert len(points) == len(grid["points"])
    assert index["latest_date"] == index["days"][-1]["date"]
    observed = 0
    for entry in index["days"]:
        with gzip.open(base / entry["path"], "rt", encoding="utf-8") as source:
            day = json.load(source)
        assert day["date_utc"] == entry["date"] and day["passes"]
        assert len(day["files"]) == len(set(day["files"]))
        daily = defaultdict(dict)
        for item in day["passes"]:
            assert item["valid_count"] == sum(row[5] for row in item["observations"])
            assert len({(row[0], row[1]) for row in item["observations"]}) == len(item["observations"])
            for location, timestamp, value, processing, surface, valid, reason in item["observations"]:
                assert location in points and isinstance(timestamp, int)
                assert value is None or 0 <= value <= 100
                assert bool(valid) == (reason == 0)
                if valid:
                    daily[location][timestamp] = value
                observed += 1
        encoded = dict(day["daily"])
        assert set(encoded) == set(daily)
        for location, samples in daily.items():
            expected = sum(samples.values()) / len(samples)
            assert math.isclose(encoded[location], expected, abs_tol=0.0051)
    print(f"H122 validated: {len(index['days'])} days, {len(points)} native points, {observed} observations")
    if not index["climatology_available"]:
        assert not (base / "climatology.bin.gz").exists()
        print("H129 complete climatology is not yet published")
        return
    metadata = json.loads((base / "climatology.json").read_text(encoding="utf-8"))
    with gzip.open(base / "climatology.bin.gz", "rb") as source:
        binary = source.read()
    assert metadata["product"] == "H129" and metadata["days"] == 366
    assert metadata["years"] == [2007, 2024] and metadata["window_days"] == 31
    assert len(binary) == 366 * len(metadata["points"]) * 7 * 2
    assert len(metadata["points"]) == len(set(metadata["points"]))
    print(f"H129 validated: 366 calendar days, {len(metadata['points'])} native points")


if __name__ == "__main__":
    main()
