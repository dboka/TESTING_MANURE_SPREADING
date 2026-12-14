# KIRI testing map

Public GitHub Pages map for the existing KIRI 1 × 1 km grid. The risk, snow and frost views retain their existing code and behavior. Soil moisture is a separate view under **Kāpēc? → Mitrums**, with **ECMWF IFS**, **HSAF Soil Moisture** (H28) and **HSAF ASCAT 6,25 km** (H122) buttons. None of the moisture products is included in the combined spreading risk classification yet.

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

## H SAF ASCAT 6.25 km: H122 observations

Source: [H122 product user manual](https://hsaf.meteoam.it/service/pdf/ASCAT_SSM_NRT_6_25km_H122_PUM_v0_2.pdf) and [H SAF FTP access](https://hsaf.meteoam.it/support/faqs). H122 reports relative surface soil saturation (0–100%) on native ASCAT Fibonacci `location_id` points with 6.25 km sampling. This is not IFS volumetric soil moisture; the approximate effective footprint is 15 km. The map clips native points to Latvia and draws each as a 3.125 km radius circle without changing the source resolution or assigning values to KIRI 1 km cells.

`scripts/update_ascat625.py` retrieves actual H122 NetCDF swaths from H SAF FTP, groups observations into satellite passes, deduplicates point/time overlaps, and writes compressed UTC-day archives under `data/ascat625/days/` with `points.json` and `index.json`. The archive starts on **2026-12-03**. Date and pass selectors show previous observations. The default map shows the latest raw observation per point for the selected UTC day. A magenta border marks a value excluded by the quality filter; missing or unobserved points remain NoData. Clicking a native point shows its actual pass history and quality reasons. The map displays the latest update time.

The quality predicate requires decoded moisture within 0–100%, processing flag zero; surface-flag water, frozen-soil and snow bits clear; snow-cover and frozen-soil probabilities below 50%; subsurface-scattering probability below 10%; and moisture sensitivity at least 1 dB. Missing quality fields fail the predicate. Raw flagged observations remain visible with a magenta outline so the user can see and inspect the satellite measurement. `scripts/validate_ascat625.py` checks the published days, pass deduplication, point IDs, quality reasons and UTC daily means.

The hourly `.github/workflows/ascat625.yml` requires repository secrets `HSAF_USER` and `HSAF_PASSWORD`. It checks H122 FTP every hour, atomically checkpoints each UTC day, and commits only derived changes. A failed transfer leaves previously published days unchanged. The Pages workflow deploys a successful update. Source NetCDF files and FTP credentials stay outside the repository.

## Data integrity and verification

IFS and H28 use the published KIRI geometry hash and cell IDs; H122 uses its native `location_id` grid. Missing observations or model values remain NoData. The browser reports network and schema errors per product. IFS and H28 share the existing canvas/WebGL renderer and KIRI selection; ASCAT uses a separate native-point Leaflet layer and selection. Snow, frost and risk remain independent.

The initial IFS dataset was decoded from a complete 2026-12-13 18 UTC cycle with 25 fields; 64,579 cells map to 1,060 model points. The imported H28 archive contains 75 overpasses, with 60,154 cells having a latest or previous observation within the source archive's final 72 hours. Re-run `python scripts/audit_public.py` and `python scripts/build_pages.py` before deployment; `node --check src/moisture.js` validates the browser module syntax.

# LVĢMC nokrišņu prognoze

Mitruma sadaļā var ieslēgt atsevišķu [LVĢMC “Nokrišņi, 1 st.”](https://dati.gov.lv/dati/dataset/telpiskas-meteorologiskas-prognozes/resource/26130597-5c83-4e9c-a75a-ef448ea1e9fe) slāni. Izvēle rāda 24, 48, 72 vai 120 stundu kumulatīvo daudzumu milimetros no norādītā pilnās stundas sākuma. Šis slānis neietekmē H28, IFS, in situ vai izkliedes riska aprēķinus.

`scripts/update_precipitation.py` lejupielādē vienu pilnu `tp.csv` versiju, pārbauda parametru, punktus, laika rindas un vērtības, tad publicē tikai aptuveni 75 KB lielu četru periodu datni `data/precipitation/forecast.json`. KIRI 1 × 1 km šūnas tiek sasaistītas ar tuvāko LVĢMC punktu, izmantojot `scripts/update_snow.py` jau saglabāto punktu izkārtojumu un ģeometriju `data/snow/layouts/<hash>`. Ja punktu izkārtojums mainās, izveido jaunu sasaisti. Neapstrādātais CSV netiek publicēts.

LVĢMC pirmajām aptuveni 60 stundām dod stundas vērtības, vēlāk tikai vienu vērtību ik pēc trīs stundām. Parametrs joprojām ir nosaukts par **vienas stundas nokrišņu daudzumu**. 24/48/72/120 stundu aprēķinā katras pieejamās vērtības intervāls tiek ņemts vērā pēc pārklāšanās ar izvēlēto periodu; trīs stundu posmā pieņem nemainīgu intensitāti starp prognozes laikiem. Tādēļ garāko periodu summas ir aplēses, nevis precīzi zināms trīs stundu uzkrājums. Avots nedod atsevišķu meteoroloģiskā cikla identifikatoru: katrs CSV un tā SHA-256 tiek apstrādāts atomāri, sniega un nokrišņu versijas netiek matemātiski apvienotas. UI “izdošanas” laiks ir avota datnes `Last-Modified` publicēšanas laiks, nevis atsevišķi pieejams meteorologa izdošanas brīdis.

`.github/workflows/lvgmc-forecasts.yml` ik pēc trim stundām vienā darbplūsmā atjaunina sniegu un nokrišņus; Pages publicēšana seko veiksmīgam darbplūsmas noslēgumam. Ja viena avota pārbaude neizdodas, tā pēdējais derīgais fails paliek publicēts. `data/precipitation/status.json` nodod atjaunošanas kļūdas brīdinājumu kartei, kas arī parāda prognozes vecumu. Aprēķinu pārbaude: `python scripts/test_update_precipitation.py`.
