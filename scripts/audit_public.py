"""Reject raw CLIDATA sources and connection details from the public repo."""

from __future__ import annotations

import json
import gzip
import hashlib
import re
import subprocess
import base64
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EXACT = {
    "scripts/test_risk_continuity.js",
    "assets/lvgmc-logo.jpg",
    "reports/Sasaluma_modela_metodologija_V4_ar_atsaucem.docx", "scripts/test_risk_summary.js",
    "scripts/ssm_archive.py", "scripts/update_ssm.py", "scripts/test_ssm.py", "scripts/package_ssm.py", "SSM_METHODOLOGY.md",
    ".gitignore", ".github/workflows/operations.yml", "README.md", "docs/OPERATIONS.md", "index.html", "forecast-history.html",
    "requirements-public.txt", "data/municipalities.geojson",
    "data/archive/index.json", "data/risk_history/index.json",
    "data/snow/config.json", "data/snow/forecast.json",
    "data/precipitation/forecast.json", "data/precipitation/status.json",
    "data/nightly/status.json",
    "data/operational/index.json", "data/operational/status.json",
    "data/frost/latest.json", "data/frost/stations.json",
    "scripts/audit_public.py", "scripts/build_pages.py",
    "scripts/update_snow.py", "scripts/snow_history.py",
    "scripts/update_precipitation.py", "scripts/update_lvgmc.py", "scripts/test_update_precipitation.py",
    "scripts/import_hsaf.py", "scripts/update_hsaf_h28.py", "scripts/update_nightly.py",
    "scripts/update_ifs.py", "scripts/update_ifs_job.py",
    "scripts/operational.py", "scripts/slot_gate.py", "scripts/update_frost.py", "scripts/build_risk_history.py",
    "scripts/test_operational.py",
    "scripts/test_risk_parity.js",
    "scripts/test_risk_scope.js", "scripts/benchmark_risk.js", "scripts/test_interface.py", "docs/INTERFACE.md",
    "scripts/test_hourly_views.js", "scripts/test_local_clock.py", "scripts/update_local_hourly.py",
    "scripts/run_local_hourly.ps1", "scripts/install_local_hourly.ps1",
    "scripts/test_thermal_history.js",
    "scripts/test_frost_snapshots.js",
    "FROST_METHODOLOGY.md", "scripts/frost_model.py", "scripts/update_thermal.py",
    "scripts/frost_observations.py", "scripts/frost_spatial.py", "scripts/publish_thermal_local.py",
    "scripts/build_thermal_history.py", "scripts/build_frost_snapshots.py", "scripts/thermal_snapshots.py",
    "scripts/rebuild_thermal_history.py",
    "scripts/test_frost_model.py", "data/thermal/config.json", "data/thermal/latest.json",
    "data/thermal/checkpoint.npz", "data/thermal/metrics.bin.gz",
}
PREFIXES = ("src/", "vendor/", "data/ssm/", "data/grid_static/", "data/snow/layouts/", "data/tiles/",
            "data/thermal/history/", "data/frost/history/", "data/archive/snapshots/", "data/risk_history/", "data/hsaf/",
            "data/forecast_history/", "data/ifs/", "data/operational/")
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
    forecast_history = json.loads((ROOT / "data/forecast_history/index.json").read_text(encoding="utf-8"))
    for snapshot in forecast_history["snapshots"]:
        for product in ("snow", "precipitation"):
            version = snapshot["forecasts"][product]
            expected = f"versions/{product}/{version['source_sha256']}.json.gz"
            if version["path"] != expected or f"data/forecast_history/{expected}" not in tracked:
                raise RuntimeError(f"Missing archived {product} forecast for {snapshot['date_utc']}")
    hsaf = json.loads((ROOT / "data/hsaf/index.json").read_text(encoding="utf-8"))
    if hsaf["current_path"] != "current.bin" or "data/hsaf/current.bin" not in tracked:
        raise RuntimeError("Missing H28 current map")
    for entry in hsaf["overpasses"]:
        relative = f"data/hsaf/{entry['path']}"
        if not entry["path"].startswith("overpasses/") or relative not in tracked:
            raise RuntimeError(f"Missing H28 overpass: {relative}")
    ssm = json.loads((ROOT / "data/ssm/index.json").read_text(encoding="utf-8"))
    if ssm["dataset"] != "ssm_europe_1km_daily_v1" or ssm["reference"]["start"] != "2016-01-01" or ssm["reference"]["end"] != "2025-12-31":
        raise RuntimeError("Wrong SSM product or reference period")
    if ssm["point_layout_hash"] != hsaf["point_layout_hash"] or ssm["cell_count"] != hsaf["cell_count"]:
        raise RuntimeError("SSM grid differs from KIRI")
    def ssm_asset(relative, size):
        if ".." in Path(relative).parts or Path(relative).is_absolute():
            raise RuntimeError("Invalid SSM asset path")
        path = f"data/ssm/{relative}"
        if path not in tracked:
            raise RuntimeError(f"Missing SSM asset: {path}")
        raw = gzip.decompress((ROOT / path).read_bytes())
        if len(raw) != size:
            raise RuntimeError(f"Wrong SSM asset length: {path}")
        return raw
    current = ssm_asset(ssm["current_path"], ssm["cell_count"] * 3)
    if hashlib.sha256(current).hexdigest()[:16] not in ssm["current_path"]:
        raise RuntimeError("SSM current checksum differs")
    if not ssm.get("overpasses") or ssm["overpasses_start"] != "2026-12-03":
        raise RuntimeError("SSM observation selection is missing")
    for entry in ssm["overpasses"]:
        raw = ssm_asset(entry["path"], ssm["cell_count"])
        if hashlib.sha256(raw).hexdigest() != entry["sha256"] or sum(v <= 200 for v in raw) != entry["cell_count"]:
            raise RuntimeError("SSM selected observation differs from its manifest")
    ssm_ids = []
    for code, group in ssm["municipalities"].items():
        count = len(group["cell_ids"])
        ssm_ids.extend(group["cell_ids"])
        ssm_asset(group["climatology"], count * 366 * 9)
        days = []
        for month in group["history"]:
            raw = ssm_asset(month["path"], count * len(month["dates"]))
            if hashlib.sha256(raw).hexdigest()[:16] not in month["path"]:
                raise RuntimeError("SSM history checksum differs")
            days.extend(month["dates"])
        if days != ssm["history_dates"]:
            raise RuntimeError(f"SSM calendar differs: {code}")
    if len(set(ssm_ids)) != ssm["cell_count"] or len(ssm_ids) != ssm["cell_count"]:
        raise RuntimeError("Incomplete or duplicate SSM cells")
    thermal_history = json.loads((ROOT / "data/thermal/history/index.json").read_bytes())
    thermal_config = json.loads((ROOT / "data/thermal/config.json").read_bytes())
    thermal_latest = json.loads((ROOT / "data/thermal/latest.json").read_bytes())
    if thermal_latest["version"] != thermal_config["version"] or thermal_history["model_version"] != thermal_config["version"]:
        raise RuntimeError("The configured, current and historical thermal model versions differ")
    for key, entry in thermal_history["entries"].items():
        if ".." in Path(entry["path"]).parts or Path(entry["path"]).is_absolute():
            raise RuntimeError("Invalid thermal history path")
        root = f"data/thermal/history/{entry['path']}"
        for name in ("latest.json", "metrics.bin.gz"):
            if f"{root}/{name}" not in tracked:
                raise RuntimeError(f"Missing thermal history asset: {root}/{name}")
        meta = json.loads((ROOT / root / "latest.json").read_bytes())
        if meta["version"] != thermal_history["model_version"]:
            raise RuntimeError(f"Thermal history model version differs: {key}")
        classes = base64.b64decode(meta["classes"], validate=True)
        if meta["layout"] != hsaf["point_layout_hash"] or meta["cell_count"] != hsaf["cell_count"] or len(classes) != meta["cell_count"] * 2:
            raise RuntimeError(f"Thermal history grid differs: {key}")
        if any(c < 1 or c > 6 for c in classes) or [classes[:meta["cell_count"]].count(c) for c in range(1, 7)] != meta["counts"]:
            raise RuntimeError(f"Invalid thermal classes: {key}")
        raw = (ROOT / root / "metrics.bin.gz").read_bytes()
        if hashlib.sha256(raw).hexdigest() != meta["metrics_sha256"] or len(gzip.decompress(raw)) != len(meta["metrics"]) * meta["cell_count"] * 4:
            raise RuntimeError(f"Thermal history metrics differ: {key}")
        if meta["reference_time_utc"] != entry["reference_time_utc"] or datetime.fromisoformat(meta["data_time_utc"]) > datetime.fromisoformat(meta["reference_time_utc"]):
            raise RuntimeError(f"Thermal history uses future observations: {key}")
        if entry.get("daily_model") and (entry["date"] != key or not meta.get("daily_model") or meta.get("reference_hour_local") != "12:00"):
            raise RuntimeError(f"Daily thermal reference differs: {key}")
        if entry.get("thermal_snapshot"):
            from zoneinfo import ZoneInfo
            slot = datetime.fromisoformat(entry["reference_time_utc"]).astimezone(ZoneInfo("Europe/Riga"))
            if (not key.startswith("slot:") or slot.hour not in (0, 6, 12, 18) or slot.minute != 35
                or not meta.get("thermal_snapshot") or meta["slot_local"] != entry["slot_local"]
                or meta["metrics_sha256"] != entry["metrics_sha256"]
                or meta["reconstructed"] != entry["reconstructed"]):
                raise RuntimeError(f"Thermal snapshot slot differs: {key}")
    operational = json.loads((ROOT / "data/operational/index.json").read_text(encoding="utf-8"))
    for entry in operational["snapshots"]:
        relative = f"data/operational/{entry['manifest_path']}"
        if relative not in tracked:
            raise RuntimeError(f"Missing operational snapshot: {relative}")
        manifest = json.loads((ROOT / relative).read_text(encoding="utf-8"))
        for value in manifest["objects"].values():
            asset = f"data/operational/{value['path']}"
            if asset not in tracked:
                raise RuntimeError(f"Missing operational object: {asset}")
    print(f"Audited {len(paths)} public tracked files; raw sources and connection details excluded")


if __name__ == "__main__":
    main()
