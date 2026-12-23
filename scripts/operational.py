"""Run independent KIRI acquisitions and capture one immutable Riga-time slot."""

from __future__ import annotations

import argparse
import base64
import gzip
import hashlib
import io
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OPERATIONAL = DATA / "operational"
RIGA = ZoneInfo("Europe/Riga")
HOURS = (0, 6, 12, 18)
SOURCES = {
    "snow": ("update_snow.py", DATA / "snow/forecast.json"),
    "precipitation": ("update_precipitation.py", DATA / "precipitation/forecast.json"),
    "hsaf_h28": ("update_hsaf_h28.py", DATA / "hsaf/index.json"),
    "ifs": ("update_ifs.py", DATA / "ifs/forecast.json"),
    "frost": ("update_frost.py", DATA / "frost/latest.json"),
}
FRESH_HOURS = {"snow": 24, "precipitation": 12, "hsaf_h28": 72, "ifs": 18, "frost": 72}
PRODUCT_DIRS = {"snow": "data/snow", "precipitation": "data/precipitation",
                "hsaf_h28": "data/hsaf", "ifs": "data/ifs", "frost": "data/frost"}


def iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def parse(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def log(event: str, **fields) -> None:
    print(json.dumps({"event": event, "at_utc": iso(datetime.now(timezone.utc)), **fields},
                     ensure_ascii=False, separators=(",", ":")), flush=True)


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    temporary.replace(path)


def slot_for(now: datetime) -> datetime:
    local = now.astimezone(RIGA)
    for day in (local.date(), local.date() - timedelta(days=1)):
        for hour in reversed(HOURS):
            slot = datetime(day.year, day.month, day.day, hour, 35, tzinfo=RIGA)
            if slot <= local:
                return slot
    raise AssertionError("No operational slot")


def next_slot(slot: datetime) -> datetime:
    local = slot.astimezone(RIGA)
    if local.hour == 18:
        day = local.date() + timedelta(days=1)
        return datetime(day.year, day.month, day.day, 0, 35, tzinfo=RIGA)
    return local.replace(hour=HOURS[HOURS.index(local.hour) + 1])


def run_source(name: str, script: str, attempts: int = 2) -> dict:
    for attempt in range(1, attempts + 1):
        started = datetime.now(timezone.utc)
        try:
            result = subprocess.run([sys.executable, str(ROOT / "scripts" / script)],
                                    cwd=ROOT, capture_output=True, text=True, timeout=1200,
                                    env=os.environ.copy())
            ok = result.returncode == 0
            output = (result.stdout if ok else result.stderr or result.stdout).strip()
            message = output.splitlines()[-1][:300] if output else ""
        except subprocess.TimeoutExpired:
            ok, message = False, "Source update exceeded 20 minutes"
        log("source_attempt", source=name, attempt=attempt, ok=ok, message=message,
            duration_seconds=round((datetime.now(timezone.utc) - started).total_seconds(), 1))
        if ok:
            return {"ok": True, "attempted_at_utc": iso(started), "attempts": attempt, "message": message}
        if attempt < attempts:
            time.sleep(5 * attempt)
    if os.getenv("GITHUB_ACTIONS") == "true" and name in PRODUCT_DIRS:
        relative = PRODUCT_DIRS[name]
        subprocess.run(["git", "restore", "--", relative], cwd=ROOT, check=True)
        subprocess.run(["git", "clean", "-fd", "--", relative], cwd=ROOT, check=True,
                       capture_output=True, text=True)
        log("source_restored", source=name, path=relative)
    return {"ok": False, "attempted_at_utc": iso(started), "attempts": attempts, "message": message}


def sync_thermal_feed(slot):
    """Read the workstation's derived publication from main within the normal slot."""
    attempted = datetime.now(timezone.utc)
    ready = False
    message = "Derived thermal assessment has not arrived for this Riga slot"
    hosted = os.getenv("GITHUB_ACTIONS") == "true"
    for attempt in range(3 if hosted else 1):
        try:
            if hosted:
                subprocess.run(["git", "fetch", "--quiet", "origin", "main"], cwd=ROOT,
                               check=True, capture_output=True, timeout=60)
                subprocess.run(["git", "restore", "--source=FETCH_HEAD", "--worktree", "--",
                                "data/thermal", "data/frost/latest.json", "data/frost/stations.json",
                                "data/frost/history"], cwd=ROOT, check=True, capture_output=True)
            data = json.loads((DATA / "thermal/latest.json").read_text(encoding="utf-8"))
            ready = parse(data["generated_at_utc"]) >= slot.astimezone(timezone.utc) - timedelta(minutes=10)
            if ready:
                message = "Derived CLIDATA assessment received from workstation"
                break
        except (OSError, KeyError, ValueError, subprocess.SubprocessError):
            message = "Derived workstation assessment could not be read"
        if hosted and attempt < 2:
            time.sleep(20)
    return {"ok": ready, "attempted_at_utc": iso(attempted), "attempts": attempt + 1, "message": message}


def validate(now: datetime) -> tuple[dict, dict]:
    products = {name: json.loads(path.read_text(encoding="utf-8"))
                for name, (_, path) in SOURCES.items()}
    snow, precip, hsaf, ifs, frost = (products[name] for name in SOURCES)
    config = json.loads((DATA / "snow/config.json").read_text(encoding="utf-8"))
    stations = json.loads((DATA / "frost/stations.json").read_text(encoding="utf-8"))
    geometry = json.loads((DATA / "snow" / snow["layout_root"] / "cell_geometry.json").read_text(encoding="utf-8"))
    if len(geometry["cells"]) != 64579 or geometry["point_layout_hash"] != snow["point_layout_hash"]:
        raise ValueError("Snow geometry does not match the decision grid")
    if len(snow["hours"]) < 12 or len(snow["points"]) < 1000 or any(
        len(point[2]) != len(snow["hours"]) for point in snow["points"]):
        raise ValueError("Incomplete snow forecast")
    if precip["point_layout_hash"] != snow["point_layout_hash"] or len(precip["points"]) < 1000 or any(
        len(point) != 4 for point in precip["points"]):
        raise ValueError("Incomplete precipitation forecast or grid mismatch")
    if ifs["point_count"] < 1000 or len(ifs["values_tenths_percent"]) != 25 or any(
        len(row) != ifs["point_count"] for row in ifs["values_tenths_percent"]):
        raise ValueError("Incomplete IFS forecast")
    if hsaf["cell_count"] != 64579 or hsaf["point_layout_hash"] != snow["point_layout_hash"] or (
        DATA / "hsaf/current.bin").stat().st_size != 645790:
        raise ValueError("Incomplete H28 current map or grid mismatch")
    if frost["cell_count"] != 64579 or frost["geometry_layout_hash"] != snow["point_layout_hash"] or \
       frost["station_count"] != 6 or len(frost["values_milli"]) != 64579 or \
       len(frost["cell_ids"]) != 64579 or stations["date"] != frost["date"]:
        raise ValueError("Incomplete frost observations or grid mismatch")
    if not 0 < config["stale_after_hours"] <= 168:
        raise ValueError("Invalid snow freshness threshold")
    times = {
        "snow": snow["source_updated_at_utc"], "precipitation": precip["issued_at_utc"],
        "hsaf_h28": hsaf["latest_pass_utc"], "ifs": ifs["cycle_utc"],
        "frost": frost["data_time_utc"],
    }
    freshness = {}
    for name, stamp in times.items():
        age = (now - parse(stamp)).total_seconds() / 3600
        freshness[name] = {"source_time_utc": stamp, "age_hours": round(max(0, age), 2),
                           "fresh": -1 <= age <= FRESH_HOURS[name], "threshold_hours": FRESH_HOURS[name]}
    thermal_path = DATA / "thermal/latest.json"
    if thermal_path.is_file():
        thermal = json.loads(thermal_path.read_text(encoding="utf-8"))
        classes = base64.b64decode(thermal["classes"], validate=True)
        if (thermal["cell_count"] != len(geometry["cells"]) or len(classes) != 2 * len(geometry["cells"])
                or thermal["layout"] != snow["point_layout_hash"] or not set(classes) <= set(range(1, 7))):
            raise ValueError("Invalid thermal classification grid")
        age = (now - parse(thermal["data_time_utc"])).total_seconds() / 3600
        freshness["thermal"] = {"source_time_utc": thermal["data_time_utc"], "age_hours": round(age, 2),
                                "fresh": 0 <= age < thermal["stale_after_hours"],
                                "threshold_hours": thermal["stale_after_hours"]}
        products["thermal"] = thermal
    return {**products, "config": config, "stations": stations, "geometry": geometry}, freshness


def risk_bins(products: dict, captured: datetime) -> tuple[bytes, str | None, dict]:
    snow, frost, config, geometry = (products[name] for name in ("snow", "frost", "config", "geometry"))
    current_hour = captured.replace(minute=0, second=0, microsecond=0)
    hour = iso(current_hour)
    index = snow["hours"].index(hour) if hour in snow["hours"] else None
    snow_age = (captured - parse(snow["source_updated_at_utc"])).total_seconds() / 3600
    frost_age = (captured - parse(frost["data_time_utc"])).total_seconds() / 3600
    snow_valid = index is not None and -1 <= snow_age <= config["stale_after_hours"]
    frost_valid = -1 <= frost_age <= frost["stale_after_hours"]
    frost_index = {ident: i for i, ident in enumerate(frost["cell_ids"])}
    thermal = products.get("thermal")
    if thermal:
        age = (captured - parse(thermal["data_time_utc"])).total_seconds() / 3600
        states = base64.b64decode(thermal["classes"])[len(geometry["cells"]):] if 0 <= age < thermal["stale_after_hours"] else None
    threshold = round(config["warning_threshold_cm"] * 10)
    bins = bytearray(len(geometry["cells"]))
    counts = {"restriction": 0, "warning": 0, "clear": 0, "insufficient": 0}
    for offset, cell in enumerate(geometry["cells"]):
        point = snow["points"][cell[1]][2]
        value = point[index] if snow_valid else -1
        snow_bin = 0
        if value >= 0:
            if value > threshold:
                snow_bin = 1
            elif value > 0:
                snow_bin = 2
            elif any(v >= threshold for v in point[index + 1:index + 60]):
                snow_bin = 2
            elif any(v > 0 for v in point[index + 1:index + 60]):
                snow_bin = 2
        if thermal:
            state = states[offset] if states else 6
            frost_bin = 1 if state == 3 else 2 if state in (2, 4) else 0
        else:
            observation_index = frost_index.get(cell[0])
            temperature = frost["values_milli"][observation_index] if frost_valid and observation_index is not None else None
            frost_bin = 1 if temperature is not None and temperature < 0 else 0
        frost_clear = state == 1 if thermal else temperature is not None and temperature >= 0
        result = 1 if 1 in (snow_bin, frost_bin) else 2 if 2 in (snow_bin, frost_bin) else 3 if value >= 0 and frost_clear else 4
        bins[offset] = result
        counts[{1: "restriction", 2: "warning", 3: "clear", 4: "insufficient"}[result]] += 1
    return bytes(bins), hour if index is not None else None, counts


def store_object(name: str, raw: bytes) -> dict:
    digest = hashlib.sha256(raw).hexdigest()
    suffix = ".bin.gz" if name in ("hsaf_current", "risk_bins", "thermal_metrics") else ".json.gz"
    relative = f"objects/{digest}{suffix}"
    target = OPERATIONAL / relative
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        buffer = io.BytesIO()
        with gzip.GzipFile(fileobj=buffer, mode="wb", compresslevel=6, mtime=0) as stream:
            stream.write(raw)
        target.write_bytes(buffer.getvalue())
    return {"path": relative, "sha256": digest, "bytes": len(raw)}


def capture(slot: datetime, now: datetime, products: dict, freshness: dict, outcomes: dict) -> tuple[dict, bool]:
    key = f"{slot.hour:02d}35"
    manifest_path = OPERATIONAL / "snapshots" / slot.date().isoformat() / f"{key}.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        for value in manifest["objects"].values():
            if not (OPERATIONAL / value["path"]).is_file():
                raise FileNotFoundError(f"Snapshot object missing: {value['path']}")
        return manifest, False
    objects = {}
    for name in ("snow", "precipitation", "ifs", "frost", "stations", "hsaf_h28"):
        path = SOURCES[name][1] if name in SOURCES else DATA / "frost/stations.json"
        raw = path.read_bytes()
        if name == "frost":
            stable = json.loads(raw)
            stable.pop("generated_at_utc", None)
            raw = json.dumps(stable, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        objects[name] = store_object(name, raw)
    if products.get("thermal"):
        thermal = dict(products["thermal"])
        objects["thermal"] = store_object("thermal", json.dumps(thermal, separators=(",", ":")).encode())
        raw_metrics = (DATA / "thermal/metrics.bin.gz").read_bytes()
        if hashlib.sha256(raw_metrics).hexdigest() != thermal["metrics_sha256"]:
            raise ValueError("Thermal metrics and categories differ")
        objects["thermal_metrics"] = store_object("thermal_metrics", gzip.decompress(raw_metrics))
    objects["snow_config"] = store_object("snow_config", (DATA / "snow/config.json").read_bytes())
    objects["ifs_grid"] = store_object("ifs_grid", (DATA / "ifs/grid.json").read_bytes())
    objects["hsaf_current"] = store_object("hsaf_current", (DATA / "hsaf/current.bin").read_bytes())
    bins, hour, counts = risk_bins(products, now)
    objects["risk_bins"] = store_object("risk_bins", bins)
    manifest = {
        "version": 1, "id": f"{slot.date().isoformat()}-{key}",
        "date": slot.date().isoformat(), "slot_local": slot.isoformat(timespec="minutes"),
        "captured_at_utc": iso(now), "forecast_hour_utc": hour,
        "grid_layout_hash": products["snow"]["point_layout_hash"], "cell_count": len(bins),
        "risk_counts": counts, "risk_method_version": 2,
        "risk_method": "KiriRisk snow and empirical thermal state; moisture excluded" if products.get("thermal")
                       else "KiriRisk snow and IDW frost; moisture excluded",
        "processing": {"frost_generated_at_utc": products["frost"].get("generated_at_utc"),
                       "frost_method": products["frost"].get("method"),
                       "snow_threshold_cm": products["config"]["warning_threshold_cm"]},
        "freshness": freshness, "outcomes": outcomes, "objects": objects,
        "quality": {"hsaf_processing_flags": products["hsaf_h28"]["overpasses"][-1].get("processing_flags", {})
                    if products["hsaf_h28"].get("overpasses") else {},
                    "frost_station_flags": {s["id"]: s.get("quality") for s in products["stations"]["stations"]}},
    }
    write_json(manifest_path, manifest)
    index_path = OPERATIONAL / "index.json"
    index = json.loads(index_path.read_text(encoding="utf-8")) if index_path.exists() else {"version": 1, "snapshots": []}
    index["snapshots"] = sorted(index["snapshots"] + [{
        "id": manifest["id"], "date": manifest["date"], "slot_local": manifest["slot_local"],
        "captured_at_utc": manifest["captured_at_utc"],
        "manifest_path": manifest_path.relative_to(OPERATIONAL).as_posix(),
    }], key=lambda entry: entry["slot_local"])
    write_json(index_path, index)
    return manifest, True


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", action="store_true", help="Validate and capture existing data without network access")
    parser.add_argument("--slot", help="Riga slot as YYYY-MM-DDTHH:35, for reproducible checks")
    args = parser.parse_args()
    now = datetime.now(timezone.utc)
    slot = datetime.fromisoformat(args.slot).replace(tzinfo=RIGA) if args.slot else slot_for(now)
    if slot.hour not in HOURS or slot.minute != 35:
        raise ValueError("Slot must be 00:35, 06:35, 12:35 or 18:35 Riga time")
    previous_path = OPERATIONAL / "status.json"
    previous = json.loads(previous_path.read_text(encoding="utf-8")) if previous_path.exists() else {}
    outcomes = {}
    if args.offline:
        outcomes = {name: {"ok": None, "attempted_at_utc": iso(now), "attempts": 0,
                           "message": "Offline validation; retained existing data"} for name in SOURCES}
    else:
        for name, (script, _) in SOURCES.items():
            if name == "frost":
                outcomes[name] = {"ok": None, "attempted_at_utc": iso(now), "attempts": 0,
                                  "message": "Daily soil temperature supplied by the workstation with CLIDATA access"}
                continue
            outcomes[name] = run_source(name, script)
        # No installed in situ feed exists yet. The status is explicit and cannot imply zero risk.
    if args.offline:
        outcomes["thermal"] = {"ok": None, "attempted_at_utc": iso(now), "attempts": 0,
                               "message": "Offline validation; retained thermal data"}
    else:
        outcomes["thermal"] = sync_thermal_feed(slot)
    outcomes["insitu"] = {"ok": None, "attempted_at_utc": iso(now), "attempts": 0,
                          "message": "No in situ soil-moisture feed configured"}
    products, freshness = validate(now)
    if not args.offline:
        from update_nightly import archive_forecasts
        archive_forecasts(outcomes, iso(now))
    manifest, created = capture(slot, now, products, freshness, outcomes)
    status = {"version": 1, "validated_at_utc": iso(now), "slot_local": slot.isoformat(timespec="minutes"),
              "next_check_utc": iso(next_slot(slot_for(now))), "snapshot_id": manifest["id"],
              "snapshot_created": created, "datasets": {
                  name: {**freshness[name], **outcomes[name]} for name in freshness},
              "insitu": outcomes["insitu"],
              "workflow_state": "validation" if args.offline else "degraded" if
              any(result.get("ok") is False for result in outcomes.values()) or
              any(not item["fresh"] for name, item in freshness.items() if name != "frost") else "ready",
              "previous_validated_at_utc": previous.get("validated_at_utc")}
    write_json(previous_path, status)
    write_json(DATA / "nightly/status.json", {"updated_at_utc": iso(now), "products": outcomes})
    write_json(DATA / "precipitation/status.json", outcomes["precipitation"])
    write_json(DATA / "ifs/status.json", outcomes["ifs"])
    log("snapshot", id=manifest["id"], created=created, risk_counts=manifest["risk_counts"],
        workflow_state=status["workflow_state"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
