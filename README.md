# KIRI testing map

Public GitHub Pages map for the existing KIRI 1 × 1 km grid. The risk, snow and frost views retain their existing code and behavior. Soil moisture is a separate view under **Kāpēc? → Mitrums**, with **ECMWF IFS**, **HSAF Soil Moisture** (H28) and **HSAF ASCAT 6,25 km + klimatoloģija** (H122/H129) buttons. None of the moisture products is included in the combined spreading risk classification yet.

Run locally with `python -m http.server 8000 --bind 127.0.0.1`; open `http://127.0.0.1:8000/`. `python scripts/build_pages.py` creates the Pages artifact, and `python scripts/audit_public.py` checks the tracked public files. The artifact includes derived map data only. Raw GRIB2, NetCDF, source database files and credentials are excluded.

## ECMWF IFS volumetric soil moisture

Source: [ECMWF Open Data IFS](https://www.ecmwf.int/en/forecasts/datasets/open-data), retrieved with [`ecmwf-opendata`](https://github.com/ecmwf/ecmwf-opendata). `scripts/update_ifs_moisture.py` asks for the latest complete `oper/fc` 00, 06, 12 or 18 UTC cycle: `resol=0p1`, `param=vsw`, `levtype=sol`, `levelist=1` (0–7 cm), steps 0–72 hours at three-hour intervals. GRIB2 is downloaded temporarily and decoded with ecCodes. The script validates all 25 fields, grid metadata, cycle, value range and land coverage before atomically replacing `data/ifs/forecast.json`. An incomplete download or validation failure leaves the last valid forecast in place and fails the workflow visibly.

Each KIRI cell centroid is assigned the nearest original 0.1° IFS point. The published file stores only the 1,060 distinct model points needed for Latvia, 25 time values per point, and a cell-to-point lookup. Values are stored as thousandths of m³/m³ and displayed as `m³/m³ × 100` percent. Zero or missing model sea values are NoData. Mapping to 1 km cells is a display lookup; it does **not** physically downscale the forecast or increase its native resolution.

`.github/workflows/ifs-moisture.yml` checks every three hours, installs `requirements-ifs.txt`, retrieves a new complete cycle, and commits only a changed forecast. `.github/workflows/pages.yml` deploys the new commit after the updater finishes; ordinary pushes and manual deployments still work. The map shows the model cycle, download time, a 0–72 h slider, a legend recalculated for each selected hour, and the complete 25-step forecast for a clicked cell. Browser fetches for the current forecast bypass the cache, while geometry and history files are cached within the page.

## H SAF H28 satellite soil moisture

Source: [H SAF H28 ASCAT surface soil moisture](https://user.eumetsat.int/catalogue/EO%3AEUM%3ADAT%3A1032), a 0.5 km sampled satellite product, from the existing local KIRI NetCDF archive. `KIRI_2/scripts/build_moisture_archive.py` samples actual H28 observations at KIRI cell centroids, preserving processing and land-cover flags. `scripts/import_hsaf.py` transfers the derived overpass binaries and the original KIRI H28 history to `data/hsaf/`. No random or simulated values are used. Import after updating the local H28 NetCDF archive:

```powershell
python ..\KIRI_2\scripts\build_moisture_archive.py
python scripts\import_hsaf.py --archive ..\KIRI_2\data\moisture --history ..\MESLI_PROJECT\KIRI\GRID_SAGATAVE\frontend\data\indicator_history\hsaf
```

The H28 default map shows the latest actual observation for each cell from the last 72 hours; the selected cell also shows its previous actual overpass when available. The selector opens each retained real overpass. The cell chart combines the original H28 history (May–October 2026) with available recent daily H28 observations, leaving missing days blank. H28 values are **relative soil saturation** in percent, not IFS volumetric moisture. The original four-color saturation scale (0–24, 25–49, 50–74 and 75–100%) and magenta quality-flag color are retained. The cell panel displays the quality and land-cover flags, satellite and observation time.

The 2015–2024 mean, P10–P90 and P25–P75 curves in the older KIRI implementation came from **Copernicus SWI010**, a different product. They are intentionally omitted for H28 because the data cannot be interpreted as H28 climatology. A matching H28 climatology would have to be built from a consistent H28 archive before those statistics can be added. H28 import currently uses the local archive; this repository does not have the source download credentials. Re-import and commit derived files to publish new satellite passes.

## H SAF ASCAT 6.25 km: H122 observations and H129 climatology

Sources: [H122 product user manual](https://hsaf.meteoam.it/service/pdf/ASCAT_SSM_NRT_6_25km_H122_PUM_v0_2.pdf), [H129/H130 algorithm description](https://hsaf.meteoam.it/service/pdf/ASCAT_SSM_CDR_6.25km_H129_H130_ATBD_v0.1.pdf), [H SAF FTP access](https://hsaf.meteoam.it/support/faqs), and [TUW-GEO/ascat](https://github.com/TUW-GEO/ascat). Both products use the native 6.25 km ASCAT Fibonacci `location_id` grid and report degree of saturation (0–100%), **not** IFS volumetric soil moisture. The 6.25 km figure is the sampling distance; the approximate effective footprint is 15 km. Coordinates are clipped to Latvia's municipality polygons. The map draws native points as circles of 3.125 km radius, without assigning values to the KIRI 1 km cells or claiming physical downscaling. This ASCAT layer has its own point IDs and independent data flow on the shared Leaflet map.

`scripts/update_ascat625.py` retrieves actual H122 NetCDF swaths from H SAF FTP, groups observations into individual satellite passes, deduplicates point/time overlaps, and writes one compressed day archive under `data/ascat625/days/` plus `points.json` and `index.json`. The initial archive begins **2026-12-03**. Date and pass selectors allow previous observations. The default map shows the latest raw observation per point for the selected UTC day. A magenta border marks a value excluded from quality-filtered comparison; unobserved and missing points remain NoData. Clicking a native point shows its raw pass history, valid/flagged status, and quality reasons. The map offers relative saturation, anomaly in percentage points, percentile rank, and P10/P25/P75/P90 climatology maps when the complete H129 climatology has been published. The last update time is displayed.

The **same conservative quality predicate** is used for H122 and H129: decoded moisture within 0–100%, processing flag zero; surface flag water, frozen-soil and snow bits clear; snow-cover and frozen-soil probabilities below 50%; subsurface-scattering probability below 10%; and moisture sensitivity at least 1 dB. Missing quality fields fail the predicate. Raw flagged H122 measurements remain visible only on the current-value map, with a magenta outline; they never enter daily means, anomalies, ranks or climatology. This rule uses product quality and screening fields described in the H122 manual and is stricter than accepting every numerical measurement. A daily value is the UTC mean of distinct quality-filtered point/timestamp observations; H129 uses the identical aggregation before climatology.

`scripts/build_ascat625_climatology.py` reads the **H129** FTP archive for Metop-A/B/C from 2007 through 2024. It keeps an untracked SQLite checkpoint of processed filenames and quality-filtered point observations on a persistent disk, so an interrupted download can resume. All months must be complete before it publishes `climatology.bin.gz` and `climatology.json`; partial history is never labeled climatology. For each native point, it first computes one daily mean, then for every calendar day calculates the mean, median, P10, P25, P75, P90 and number of valid daily observations in a circular ±15 calendar-day window over all 2007–2024 years. Leap day has its own calendar position. Statistics are stored as compact little-endian 16-bit integers at 0.1 percentage-point precision, with 65535 for NoData; the count is unscaled. The browser requires at least 20 valid daily observations for climate map classes. P10–P90 and P25–P75 chart bands and the mean line appear only when this complete binary is available.

The FTP archive is a large collection of **global hourly NetCDF files**, so a full 18-year ingestion is a substantial one-time transfer. The browser explicitly disables climate layers until the complete derived climatology is published; no proxy series, random fill, or partially computed statistics are shown. `.github/workflows/h129-climatology.yml` checks every ten minutes, processing the next missing historical month with `scripts/update_h129_month.py`. Its concurrency group allows only one month at a time. It commits only compact, quality-filtered daily means under `data/ascat625/h129_months/`; these intermediate checkpoints are excluded from the Pages artifact. Once all 216 months are present, that same script compiles and publishes the 366-day native-grid climatology. A failed month can be retried on the next run without publishing an incomplete climate layer. The workflow uses the same H SAF secrets as the hourly H122 workflow.

For a local, resumable full-archive build, use a persistent state path on a disk with ample space:

```powershell
pip install -r requirements-ascat.txt
$env:HSAF_USER = '<registered H SAF user>'
$env:HSAF_PASSWORD = '<registered H SAF password>'
python scripts/build_ascat625_climatology.py --state D:\kiri_h129.sqlite --scratch D:\ --workers 6
```

The hourly `.github/workflows/ascat625.yml` requires repository secrets `HSAF_USER` and `HSAF_PASSWORD`. It checks H122 FTP every hour, atomically checkpoints each UTC day, archives real passes, and commits only derived changes. A failed transfer leaves previously published days and climatology unchanged. The Pages workflow deploys a successful update. Source NetCDF files, the H129 SQLite checkpoint and FTP credentials must stay outside the repository. H129 is a one-time historical build distributed across scheduled monthly checkpoints; the H122 hourly workflow does not repeat it.

## Data integrity and verification

IFS and H28 use the published KIRI geometry hash and cell IDs; H122/H129 use the matching native `location_id` grid. Missing observations or model values remain NoData. The browser reports network and schema errors per product. IFS and H28 share the existing canvas/WebGL renderer and KIRI selection; ASCAT uses a separate native-point Leaflet layer and selection. Snow, frost and risk remain independent.

The initial IFS dataset was decoded from a complete 2026-12-13 18 UTC cycle with 25 fields; 64,579 cells map to 1,060 model points. The imported H28 archive contains 75 overpasses, with 60,154 cells having a latest or previous observation within the source archive's final 72 hours. Re-run `python scripts/audit_public.py` and `python scripts/build_pages.py` before deployment; `node --check src/moisture.js` validates the browser module syntax.
