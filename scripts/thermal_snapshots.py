"""Archive derived thermal products at the four Europe/Riga publication slots."""
from __future__ import annotations

import base64
import gzip
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

RIGA = ZoneInfo("Europe/Riga")
UTC = timezone.utc
SLOT_HOURS = (0, 6, 12, 18)


def iso(stamp):
    return stamp.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def publication_slot(stamp):
    """The local producer prepares the :35 slot starting at :25."""
    local = stamp.astimezone(RIGA)
    if local.hour not in SLOT_HOURS or local.minute < 25:
        raise ValueError("Thermal publication must belong to a 00/06/12/18:35 Riga slot")
    return local.replace(minute=35, second=0, microsecond=0)


def slots_between(start, end):
    if start.tzinfo is None or end.tzinfo is None or end < start:
        raise ValueError("Use an ordered, timezone-aware slot range")
    day = start.astimezone(RIGA).date()
    while day <= end.astimezone(RIGA).date():
        for hour in SLOT_HOURS:
            slot = datetime(day.year, day.month, day.day, hour, 35, tzinfo=RIGA)
            if start <= slot <= end:
                yield slot
        day += timedelta(days=1)


def archive_product(output, metadata, compressed, slot, *, reconstructed=False, index=None):
    """Write classifications and metrics only; never forecast or total-risk data."""
    local = slot.astimezone(RIGA)
    if local.hour not in SLOT_HOURS or local.minute != 35 or local.second or local.microsecond:
        raise ValueError("Not a Riga publication slot")
    reference = iso(slot)
    data_time = datetime.fromisoformat(metadata["data_time_utc"].replace("Z", "+00:00"))
    if data_time > slot or not 0 <= (slot-data_time).total_seconds()/3600 < metadata["stale_after_hours"]:
        raise ValueError("Thermal snapshot has future or stale observations")
    if not reconstructed:
        generated = datetime.fromisoformat(metadata["generated_at_utc"].replace("Z", "+00:00"))
        if not slot-timedelta(minutes=10) <= generated < slot+timedelta(minutes=25):
            raise ValueError("Thermal product was not generated for this publication slot")
    n = metadata["cell_count"]
    classes = base64.b64decode(metadata["classes"], validate=True)
    if len(classes) != 2*n or not set(classes) <= set(range(1,7)):
        raise ValueError("Invalid thermal snapshot classes")
    if hashlib.sha256(compressed).hexdigest() != metadata["metrics_sha256"]:
        raise ValueError("Thermal snapshot metrics checksum differs")
    if len(gzip.decompress(compressed)) != len(metadata["metrics"])*n*4:
        raise ValueError("Thermal snapshot metrics size differs")
    output = Path(output)
    index_path = output / "index.json"
    if index is None:
        index = json.loads(index_path.read_bytes()) if index_path.exists() else {
            "version": 1, "model_version": metadata["version"], "entries": {}}
    if index["model_version"] != metadata["version"]:
        raise ValueError("Thermal history model versions differ")
    ident = slot.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
    relative = f"slots/{ident}"
    key = f"slot:{ident}"
    # A true captured product takes precedence over a later historical replay.
    previous = index["entries"].get(key)
    if previous and not previous.get("reconstructed", True):
        return index, []
    archived = {**metadata, "reconstructed": reconstructed,
                "reference_time_utc": reference, "snapshot_time_utc": reference,
                "slot_local": local.isoformat(), "thermal_snapshot": True}
    if reconstructed:
        archived["reconstruction_note"] = "Pašreizējā modeļa vēsturisks pārrēķins; avota ieraksti var būt vēlāk laboti"
    destination = output / relative
    destination.mkdir(parents=True, exist_ok=True)
    metrics_path, meta_path = destination / "metrics.bin.gz", destination / "latest.json"
    metrics_path.write_bytes(compressed)
    meta_path.write_text(json.dumps(archived, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    index["entries"][key] = {"path": relative, "reference_time_utc": reference,
        "slot_local": local.isoformat(), "thermal_snapshot": True, "reconstructed": reconstructed,
        "data_time_utc": metadata["data_time_utc"], "metrics_sha256": metadata["metrics_sha256"]}
    index["entries"] = dict(sorted(index["entries"].items()))
    output.mkdir(parents=True, exist_ok=True)
    temporary = index_path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(index, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    temporary.replace(index_path)
    return index, [metrics_path, meta_path, index_path]
