"""CLMS SSM v1: resumable Latvia-only archive and static 2016-2025 climatology.

Raw samples stay outside the public repository. COG range reads fetch Latvia
only; source mask codes and source identifiers are retained without gap filling.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import rasterio
import requests
from pyproj import Transformer
from rasterio.windows import Window

ROOT = Path(__file__).resolve().parents[1]
DATASET = "ssm_europe_1km_daily_v1"
START, END = "2016-01-01", "2025-12-31"
FIELDS = ["p10", "p25", "p50", "p75", "p90", "count", "years"]
PASS_START = "2026-12-03"
RADIUS, MIN_COUNT, MIN_YEARS = 15, 20, 5


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    tmp.replace(path)


def write_gzip(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(gzip.compress(value, compresslevel=6, mtime=0))
    tmp.replace(path)


def load_env(path):
    if path and path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip() and not line.lstrip().startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


class Tokens:
    def __init__(self):
        self.lock, self.token, self.expires = threading.Lock(), None, 0

    def get(self):
        with self.lock:
            if self.token and time.monotonic() < self.expires - 90:
                return self.token
            r = requests.post("https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token",
                              data={"grant_type": "password", "client_id": os.getenv("CDSE_CLIENT_ID", "cdse-public"),
                                    "username": os.environ["CDSE_USER"], "password": os.environ["CDSE_PASSWORD"]}, timeout=60)
            # Never include response bodies or tokens in public logs.
            if not r.ok:
                raise RuntimeError(f"CDSE authentication: HTTP {r.status_code}")
            payload = r.json()
            self.token, self.expires = payload["access_token"], time.monotonic() + payload.get("expires_in", 600)
            return self.token


def catalog(start, end):
    query = ("Collection/Name eq 'CLMS' and Attributes/OData.CSC.StringAttribute/any(a:"
             f"a/Name eq 'datasetIdentifier' and a/OData.CSC.StringAttribute/Value eq '{DATASET}') and "
             "Attributes/OData.CSC.StringAttribute/any(a:a/Name eq 'fileFormat' and a/OData.CSC.StringAttribute/Value eq 'cog') "
             f"and ContentDate/Start ge {start}T00:00:00Z and ContentDate/Start le {end}T23:59:59Z")
    url = "https://catalogue.dataspace.copernicus.eu/odata/v1/Products"
    params = {"$filter": query, "$top": 1000, "$orderby": "ContentDate/Start asc", "$select": "Id,Name,ContentDate,PublicationDate,S3Path"}
    products = {}
    while url:
        r = requests.get(url, params=params, timeout=90)
        r.raise_for_status()
        payload = r.json()
        for item in payload["value"]:
            day = item["ContentDate"]["Start"][:10]
            # Deterministic newest revision if the catalogue contains duplicates.
            if day not in products or (item["PublicationDate"], item["Name"], item["Id"]) > (
                    products[day]["PublicationDate"], products[day]["Name"], products[day]["Id"]):
                products[day] = item
        url, params = payload.get("@odata.nextLink"), None
    return [dict(item, date=day) for day, item in sorted(products.items())]


def grid():
    hsaf = read_json(ROOT / "data/hsaf/index.json")
    geometry = read_json(ROOT / hsaf["geometry_path"])
    cells = geometry["cells"]
    ids = np.asarray([c[0] for c in cells], dtype="<u4")
    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate cell IDs")
    x, y = np.asarray([np.mean(c[2:10:2]) for c in cells]), np.asarray([np.mean(c[3:10:2]) for c in cells])
    lon, lat = Transformer.from_crs(geometry["crs"], 4326, always_xy=True).transform(x, y)
    digest = hashlib.sha256(ids.tobytes() + np.column_stack((x, y)).astype("<f8").tobytes()).hexdigest()
    return hsaf, ids, lon, lat, digest


def sample(product, tokens, lon, lat):
    name = product["Name"]
    if not name.startswith("c_gls_SSM1km_") or not name.endswith("_cog"):
        raise ValueError("Unexpected SSM product")
    band = name.replace("SSM1km_", "SSM1km-SSM_", 1).removesuffix("_cog") + ".tiff"
    url = f"https://download.dataspace.copernicus.eu/odata/v1/Products({product['Id']})/Nodes({name})/Nodes({band})/%24value"
    for attempt in range(4):
        try:
            with rasterio.Env(GDAL_HTTP_HEADERS="Authorization: Bearer " + tokens.get(), GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
                              CPL_VSIL_CURL_USE_HEAD="NO", GDAL_HTTP_MAX_RETRY="1", GDAL_HTTP_RETRY_DELAY="1",
                              GDAL_HTTP_TIMEOUT="30", GDAL_HTTP_CONNECTTIMEOUT="15"):
                with rasterio.open("/vsicurl/" + url) as src:
                    if src.crs.to_epsg() != 4326 or src.dtypes[0] != "uint8" or src.scales != (0.5,) or src.offsets != (0.0,):
                        raise ValueError("Unexpected SSM CRS, type or scale")
                    rows, cols = rasterio.transform.rowcol(src.transform, lon, lat)
                    rows, cols = np.asarray(rows), np.asarray(cols)
                    if rows.min() < 0 or cols.min() < 0 or rows.max() >= src.height or cols.max() >= src.width:
                        raise ValueError("SSM product does not cover the grid")
                    r0, c0 = rows.min(), cols.min()
                    window = Window(int(c0), int(r0), int(cols.max()-c0+1), int(rows.max()-r0+1))
                    values = src.read(1, window=window)[rows-r0, cols-c0]
                    return values.copy(), {"platform": src.tags().get("platform"), "version": src.tags().get("product_version")}
        except Exception:
            if attempt == 3:
                raise RuntimeError(f"SSM range read failed: {product['date']}") from None
            time.sleep(2**attempt)


def harvest(args):
    hsaf, ids, lon, lat, digest = grid()
    identity = args.archive / "grid.json"
    if identity.exists() and read_json(identity)["sha256"] != digest:
        raise ValueError("Archive grid has changed")
    write_json(identity, {"sha256": digest, "cell_ids": ids.tolist(), "point_layout_hash": hsaf["point_layout_hash"]})
    products = catalog(args.start, args.end)
    if not products:
        raise RuntimeError("Empty SSM catalogue")
    write_json(args.archive / f"catalog_{args.start}_{args.end}.json", products)
    remaining = []
    for item in products:
        meta = args.archive / "daily" / item["date"][:4] / (item["date"] + ".json")
        raw = meta.with_suffix(".bin.gz")
        if not (meta.exists() and raw.exists() and read_json(meta)["Id"] == item["Id"]
                and len(gzip.decompress(raw.read_bytes())) == len(ids)):
            remaining.append(item)
    tokens = Tokens()
    tokens.get()
    def worker(item):
        values, tags = sample(item, tokens, lon, lat)
        target = args.archive / "daily" / item["date"][:4] / (item["date"] + ".bin.gz")
        write_gzip(target, values.tobytes())
        write_json(target.with_suffix("").with_suffix(".json"), dict(item, **tags,
                   sha256=hashlib.sha256(values.tobytes()).hexdigest(), valid_count=int((values <= 200).sum())))
        return item["date"]
    print(f"SSM catalog {len(products)} days; {len(remaining)} to acquire", flush=True)
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        pending = [executor.submit(worker, item) for item in remaining]
        for n, future in enumerate(as_completed(pending), 1):
            day = future.result()
            if n == 1 or n % 50 == 0 or n == len(remaining):
                print(f"SSM acquired {n}/{len(remaining)}: {day}", flush=True)


def calendar_day(day):
    """366-day calendar anchored to a leap year; March never shifts."""
    return (date(2000, day.month, day.day) - date(2000, 1, 1)).days


def read_matrix(args, start, end):
    _, ids, _, _, _ = grid()
    days, rows = [], []
    for path in sorted((args.archive / "daily").glob("*/*.bin.gz")):
        day = path.name[:10]
        if start <= day <= end:
            meta = read_json(path.with_suffix("").with_suffix(".json"))
            raw = gzip.decompress(path.read_bytes())
            if len(raw) != len(ids) or hashlib.sha256(raw).hexdigest() != meta["sha256"]:
                raise ValueError(f"Corrupt archive sample: {day}")
            days.append(day)
            rows.append(np.frombuffer(raw, dtype="u1"))
    if not rows:
        raise ValueError("No archived SSM samples")
    return days, np.stack(rows)


def pools(days):
    doy = np.asarray([calendar_day(date.fromisoformat(d)) for d in days])
    return [np.flatnonzero(np.minimum(abs(doy-d), 366-abs(doy-d)) <= RADIUS) for d in range(366)]


def statistics(values, years):
    valid = values <= 200
    count = valid.sum(axis=0).astype("<u2")
    year_count = np.asarray([valid[years == y].any(axis=0) for y in np.unique(years)]).sum(axis=0).astype("u1")
    # Sorting uint8 once per column is substantially faster than nanpercentile's
    # per-column NaN handling. Linear rank interpolation is mathematically equal.
    ordered = np.sort(np.where(valid, values, 255), axis=0)
    ranks = np.asarray([.1, .25, .5, .75, .9])[:, None] * np.maximum(count.astype("i4")-1, 0)
    lower, upper = np.floor(ranks).astype("i4"), np.ceil(ranks).astype("i4")
    columns = np.arange(values.shape[1])[None, :]
    quantiles = ordered[lower, columns] * (upper-ranks) + ordered[upper, columns] * (ranks-lower)
    exact = lower == upper
    quantiles[exact] = ordered[lower, columns][exact]
    good = (count >= MIN_COUNT) & (year_count >= MIN_YEARS)
    quantiles[:, ~good] = np.nan
    quantiles = np.rint(np.nan_to_num(quantiles, nan=255)).astype("u1")
    return quantiles, count, year_count


def export_months(out, history, days, offsets, code):
    entries = []
    for month in sorted({d[:7] for d in days}):
        columns = [i for i, d in enumerate(days) if d.startswith(month)]
        raw = history[np.ix_(offsets, columns)].tobytes()
        digest = hashlib.sha256(raw).hexdigest()[:16]
        path = f"history/{month}/{code}_{digest}.bin.gz"
        write_gzip(out / path, raw)
        entries.append({"path": path, "dates": [days[i] for i in columns]})
    return entries


def export_overpasses(out, history, days, sources, previous=()):
    """One actual CLMS daily footprint per date; never fill from another day."""
    entries = {p["date"]: p for p in previous if p["date"] >= PASS_START}
    positions = {day: n for n, day in enumerate(days)}
    for source in sources:
        day = source["date"]
        if day < PASS_START or day not in positions:
            continue
        values = history[:, positions[day]]
        raw = values.tobytes()
        digest = hashlib.sha256(raw).hexdigest()
        path = f"overpasses/{day}_{digest[:16]}.bin.gz"
        write_gzip(out / path, raw)
        entries[day] = {"date": day, "path": path, "sha256": digest,
                        "cell_count": int((values <= 200).sum()),
                        "product_id": source["Id"], "product_name": source["Name"],
                        "platform": source.get("platform"), "version": source.get("version")}
    return [entries[day] for day in sorted(entries)]


def build(args):
    hsaf, ids, _, _, digest = grid()
    days, matrix = read_matrix(args, START, END)
    expected = {p["date"] for p in catalog(START, END)}
    if set(days) != expected:
        raise ValueError(f"Reference archive incomplete: {len(expected-set(days))} catalogue days missing")
    years = np.asarray([int(d[:4]) for d in days])
    result = np.full((len(ids), 366, 9), 255, dtype="u1")
    windows = pools(days)
    for d, positions in enumerate(windows):
        for begin in range(0, len(ids), 2048):
            stop = min(begin+2048, len(ids))
            q, count, ny = statistics(matrix[positions, begin:stop], years[positions])
            result[begin:stop, d, :5] = q.T
            result[begin:stop, d, 5:7] = count.view("u1").reshape(-1, 2)
            result[begin:stop, d, 7] = ny
            result[begin:stop, d, 8] = 0  # reserved for future flags
        if d % 30 == 0:
            print(f"SSM climatology day {d+1}/366", flush=True)
    local = args.archive / "climatology.bin"
    local.write_bytes(result.tobytes())
    reference = {"dataset": DATASET, "start": START, "end": END, "radius_days": RADIUS,
                 "minimum_count": MIN_COUNT, "minimum_years": MIN_YEARS, "days": 366,
                 "record_bytes": 9, "fields": FIELDS, "grid_sha256": digest,
                 "reference_source_days": len(days), "sha256": hashlib.sha256(result.tobytes()).hexdigest()}
    write_json(args.archive / "climatology.json", reference)
    publish(args)


def publish(args):
    hsaf, ids, _, _, digest = grid()
    reference = read_json(args.archive / "climatology.json")
    if reference["grid_sha256"] != digest:
        raise ValueError("Climatology grid differs")
    climatology = np.frombuffer((args.archive / "climatology.bin").read_bytes(), dtype="u1").reshape(len(ids), 366, 9)
    all_days, all_values = read_matrix(args, START, args.end)
    year = int(all_days[-1][:4])
    # Keep December's last acquisitions when the operational year rolls over.
    start = date(year, 1, 1) - timedelta(days=12)
    history_days = [(start+timedelta(days=n)).isoformat() for n in range((date.fromisoformat(all_days[-1])-start).days+1)]
    history = np.full((len(ids), len(history_days)), 255, dtype="u1")
    for day, row in zip(all_days, all_values):
        if history_days[0] <= day <= history_days[-1]:
            history[:, (date.fromisoformat(day)-start).days] = row
    # Per-cell latest real observation. No fabricated observation on empty days.
    current = np.full((len(ids), 3), 255, dtype="u1")
    for index in range(len(history_days)):
        valid = history[:, index] <= 200
        current[valid, 0] = history[valid, index]
        current[valid, 1] = index & 255
        current[valid, 2] = index >> 8
    out = ROOT / "data/ssm"
    out.mkdir(exist_ok=True)
    # Immutable assets plus an atomic index prevent mixed versions during updates.
    climatology_key = reference["sha256"][:16]
    current_key = hashlib.sha256(current.tobytes()).hexdigest()[:16]
    positions = {str(value): i for i, value in enumerate(ids)}
    municipalities = {}
    for source in sorted((ROOT / "data/hsaf/history").glob("*.json.gz")):
        old = json.loads(gzip.decompress(source.read_bytes()))
        cell_ids = list(old["series"])
        offsets = [positions[c] for c in cell_ids]
        code = source.name.split(".")[0]
        cpath = f"climatology/{climatology_key}/{code}.bin.gz"
        write_gzip(out / cpath, climatology[offsets].tobytes())
        months = export_months(out, history, history_days, offsets, code)
        municipalities[code] = {"cell_ids": cell_ids, "climatology": cpath, "history": months}
    if sum(len(v["cell_ids"]) for v in municipalities.values()) != len(ids):
        raise ValueError("Municipality coverage incomplete")
    current_path = f"current/{current_key}.bin.gz"
    write_gzip(out / current_path, current.tobytes())
    sources = [read_json(args.archive / "daily" / d[:4] / (d+".json")) for d in all_days if d >= history_days[0]]
    old_index = read_json(out / "index.json") if (out / "index.json").exists() else {}
    overpasses = export_overpasses(out, history, history_days, sources, old_index.get("overpasses", []))
    write_json(out / "index.json", {"version": 1, "dataset": DATASET, "product": "Copernicus SSM v1", "unit": "percent saturation",
               "scale": 0.5, "nodata": 255, "point_layout_hash": hsaf["point_layout_hash"], "geometry_path": hsaf["geometry_path"],
               "cell_count": len(ids), "current_path": current_path, "current_record_bytes": 3,
               "history_dates": history_days, "latest_product_date": all_days[-1], "reference": reference,
               "latest_observation_date": next((history_days[n] for n in reversed(range(len(history_days))) if (history[:, n] <= 200).any()), None),
               "municipalities": municipalities, "sources": [{k: p.get(k) for k in ("date", "Id", "Name", "platform", "version")} for p in sources],
               "overpasses": overpasses, "overpasses_start": PASS_START,
               "updated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    print(f"Published SSM: {len(ids)} cells; {len(history_days)} current-year days; reference {reference['reference_source_days']} days", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["harvest", "build", "publish", "all", "update"])
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--env-file", type=Path)
    parser.add_argument("--start", default=START)
    parser.add_argument("--end", default=date.today().isoformat())
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    args.archive = args.archive.resolve()
    if args.archive.is_relative_to(ROOT):
        raise ValueError("Raw archive must be outside the public repository")
    load_env(args.env_file)
    if args.command == "update":
        args.start = (date.today()-timedelta(days=30)).isoformat()
    if args.command in ("harvest", "all", "update"):
        harvest(args)
    if args.command in ("build", "all"):
        build(args)
    elif args.command in ("publish", "update"):
        publish(args)


if __name__ == "__main__":
    main()
