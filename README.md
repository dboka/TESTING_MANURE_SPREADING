# KIRI testing map

Public GitHub Pages map for the existing KIRI 1 × 1 km grid. The risk, snow and frost views retain their existing code and behavior. Soil moisture is a separate view under **Kāpēc? → Mitrums**, with **ECMWF IFS** and **HSAF Soil Moisture** buttons. Neither moisture product is included in the combined spreading risk classification yet.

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

## Data integrity and verification

Both products use the published KIRI geometry hash and cell IDs. Missing observations or model values remain NoData. The browser reports network and schema errors per product. The H28 and IFS layers share the existing canvas/WebGL renderer, map and cell selection, while snow, frost and risk remain independent.

The initial IFS dataset was decoded from a complete 2026-12-13 18 UTC cycle with 25 fields; 64,579 cells map to 1,060 model points. The imported H28 archive contains 75 overpasses, with 60,154 cells having a latest or previous observation within the source archive's final 72 hours. Re-run `python scripts/audit_public.py` and `python scripts/build_pages.py` before deployment; `node --check src/moisture.js` validates the browser module syntax.
