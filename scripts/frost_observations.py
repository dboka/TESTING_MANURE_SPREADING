"""Read authorized LVĢMC hourly rows without exporting station records."""

from __future__ import annotations

import calendar
import math
from collections import defaultdict
from datetime import datetime, time, timedelta, timezone

import oracledb
from pyproj import Transformer

from update_frost import load_credentials


CODES = ("HTDRY", "HSNOW", "HPRAB", "HMTHAV")
CSV_TIME = "%Y.%m.%d %H:%M:%S"
UTC = timezone.utc


def station_table(cursor, start, stop):
    cursor.execute("""
        SELECT GH_ID, GAUSS1, GAUSS2, GEOGR1, GEOGR2, BEGIN_DATE, END_DATE
        FROM CLIDATA.GEOGRAPHY
        WHERE COUNTRY='Latvija'
          AND ((GAUSS1 IS NOT NULL AND GAUSS2 IS NOT NULL)
               OR (GEOGR1 IS NOT NULL AND GEOGR2 IS NOT NULL))
          AND BEGIN_DATE <= :last_hour AND END_DATE >= :first_hour
        ORDER BY GH_ID, BEGIN_DATE
    """, first_hour=start.replace(tzinfo=None), last_hour=stop.replace(tzinfo=None))
    stations = {}
    versions = defaultdict(list)
    project = Transformer.from_crs(4326, 3059, always_xy=True)
    for ident, x, y, lon, lat, began, ended in cursor:
        ident = ident.strip()
        if ident.startswith("TEST"):
            continue
        if not all(value is not None and math.isfinite(value) for value in (x, y)):
            if (lon is None or lat is None or not -180 <= lon <= 180 or not -90 <= lat <= 90):
                continue
            x, y = project.transform(lon, lat)
        if not all(math.isfinite(value) for value in (x, y)):
            continue
        key = f"{ident}/{began:%Y%m%d%H%M%S}"
        stations[key] = (float(x), float(y))
        versions[ident].append((key, began.replace(tzinfo=UTC), ended.replace(tzinfo=UTC)))
    return stations, versions


def unpack_hourly(source, year, month, start, stop, versions, config):
    code = source["EG_EL_ABBREVIATION"].strip()
    ident = source["EG_GH_ID"].strip()
    slot = str(source["TIME"]).strip()
    if ident not in versions or len(slot) != 5 or slot[2:] != ":00" or not slot[:2].isdigit():
        return
    hour = int(slot[:2])
    if not 0 <= hour < 24:
        return
    lo, hi = config["inputs"][code]["bounds"]
    offset = timedelta(hours=config["hourly_period_end_offset_hours"])
    for day in range(1, calendar.monthrange(year, month)[1] + 1):
        col = f"{day:02d}"
        value = source.get(f"VAL{col}")
        if value is None or not lo <= value <= hi:
            continue
        start_hour = datetime(year, month, day, hour, tzinfo=UTC)
        stamp = start_hour + offset
        if not start <= stamp <= stop:
            continue
        flags = (source.get(f"FI{col}") or "") + (source.get(f"FII{col}") or "")
        if any(f in flags for f in config["hourly_rejected_flags"]):
            continue
        station = next((key for key, began, ended in reversed(versions[ident])
                        if began <= start_hour <= ended), None)
        if station is not None:
            yield stamp.strftime(CSV_TIME), (code, station), float(value)


def read_climate(start, stop, config):
    user, password, dsn = load_credentials()
    first_month = (start - timedelta(hours=config["hourly_period_end_offset_hours"])).date().replace(day=1)
    month = first_month
    hours = defaultdict(dict)
    conflicts = set()
    with oracledb.connect(user=user, password=password, dsn=dsn) as connection, connection.cursor() as cursor:
        cursor.arraysize = 256
        stations, versions = station_table(cursor, datetime.combine(first_month, time.min, UTC), stop)
        while month <= stop.date():
            cursor.execute("""
                SELECT * FROM CLIDATA.RDATA WHERE YEAR=:year AND MONTH=:month
                  AND REGULAR='Y' AND EG_EL_ABBREVIATION IN ('HTDRY','HSNOW','HPRAB','HMTHAV')
            """, year=str(month.year), month=f"{month.month:02d}")
            cols = [item[0].upper() for item in cursor.description]
            for row in cursor:
                for stamp, key, value in unpack_hourly(dict(zip(cols, row)), month.year, month.month,
                                                       start, stop, versions, config):
                    data = hours[stamp]
                    if key in data and data[key] != value:
                        conflicts.add((stamp, key))
                    data[key] = value
            month = (month.replace(day=28) + timedelta(days=4)).replace(day=1)
    for stamp, key in conflicts:
        hours[stamp].pop(key, None)
    used = {station for values in hours.values() for _, station in values}
    return hours, {key: stations[key] for key in used}
