# KIRI operational publication

## Architecture

`.github/workflows/operations.yml` is the only operational workflow. It runs
at 00:35, 06:35, 12:35 and 18:35 in `Europe/Riga`, including daylight saving
changes, and supports manual dispatch. UTC backup ticks at :50 cover a missed
local slot; a short gate skips duplicates and ticks outside the active slot.
One concurrency group serializes all runs. A run checks the reachable sources,
validates the combined
display data, captures the local time slot, audits public files, builds one
Pages artifact, commits validated data, and deploys that artifact once.

The static site remains available at its previous deployment if acquisition,
validation, build or deployment fails. A source failure retains that source's
last complete product and marks it failed or stale. GitHub Pages switches to a
complete artifact at deployment; the workflow never publishes intermediate
source files to Pages. The repository commit is the durable source of the
artifact and the immutable archive.

| Source | Acquirer | Validation and display unit |
| --- | --- | --- |
| LVĢMC snow | `scripts/update_snow.py` | Complete hourly section, 0.1 cm; `-1` means no data |
| LVĢMC precipitation | `scripts/update_precipitation.py` | Complete 24/48/72/120 h totals, 0.1 mm |
| H SAF H28 | `scripts/update_hsaf_h28.py` | Complete NetCDF passes, flags and land cover; relative saturation % |
| ECMWF IFS | `scripts/update_ifs.py` | Complete 25 step 0–72 h cycle; 0.1 volumetric % |
| Soil thermal state | `scripts/publish_thermal_local.py` on the authorized workstation | Hourly CLIDATA, empirical six-category classification and durable checkpoint |
| 15 cm soil temperature | `scripts/update_frost.py` on the same workstation | Six station daily observation, IDW power 2, 0.001 °C |
| In situ moisture | None yet | No sensors installed; explicitly unavailable |

Snow, precipitation and frost use the existing 64,579 cell KIRI decision grid.
H28 is sampled at cell centres with its original processing flags. IFS keeps
the original 0.1° forecast values and only uses the 1 km cells for display;
its extra boundary cells have separate negative IDs. The operational risk
snapshot uses the same snow and frost classification as `src/risk.js`. Moisture
has no risk threshold and remains unassessed. Missing snow or frost never
becomes a clear risk classification. A source timestamp, age, threshold and
success state appear in `data/operational/status.json` and on the map.

## Secrets and dependencies

The workflow uses repository secrets `HSAF_USER` and `HSAF_PASSWORD`. Secrets
are injected into the runner environment; they are absent from this repository
and from clones. A workstation task reads CLIDATA and pushes only derived files to `main` at
00:25, 06:25, 12:25 and 18:25 Riga time, ten minutes before the four publication slots. It reads access settings from the existing local configuration.
The GitHub runner refreshes the derived files from `main` before capturing a
slot. It retains the last valid product and reports stale or missing data if
the workstation is offline. The workstation uses the existing local interpolation
files associated with `kartes_funkcija_2_0.R`. See [Frost methodology](../FROST_METHODOLOGY.md).

Python packages are pinned by compatible major ranges in
`requirements-public.txt`; Python 3.12 and the GitHub hosted Ubuntu runner
provide the runtime. No raw CLIDATA records, database credentials, GRIB,
NetCDF or downloaded CSV are published. `scripts/audit_public.py` enforces the
allowlist before deployment.

## Archive and storage

Every Riga slot has one immutable manifest at
`data/operational/snapshots/YYYY-MM-DD/HH35.json`. A retry retains that
manifest and does not create another snapshot. The manifest includes the
capture and source times, freshness, outcome, grid layout, station flags, H28
processing flags, method and cell risk counts. It references gzip objects in
`data/operational/objects/` by SHA-256 of their uncompressed bytes. Identical
input layers are stored once across slots. Frost's generation timestamp is
kept in the manifest while its unchanged surface can reuse an object.

The archived objects contain snow, precipitation, IFS and frost display data,
the IFS grid, H28 index and current flag bytes, station observations, the snow
configuration, and one byte per cell for the captured risk class. The existing
daily archive and forecast history remain available for earlier dates. The
map selector lists the four operational slots and the older daily entries.
Archived moisture and precipitation layers are read from the same slot as
the risk map.

## Monitoring and recovery

The map shows the latest validated publication, next scheduled check (or a
missed-check warning after 30 minutes), each
source time and stale or failed state, plus the latest GitHub workflow run.
The workflow logs each source attempt as a JSON line with duration and outcome.
Each available source gets one retry after a short delay. A failed run or an
unexpected source failure opens or updates the GitHub issue
`KIRI operational update needs attention`; recovery closes it. A delayed workstation frost feed is shown in operational status and participates
in the existing backup-slot gate.

To retry, dispatch **KIRI operational update** from GitHub Actions. The same
slot will not duplicate its snapshot. Inspect `data/operational/status.json`
and the run log for the failed source. If a secret expires, rotate that
repository secret and dispatch the workflow again. If a bad deployment must
be rolled back, restore the previous validated data commit on `main` and
dispatch the workflow; Pages will be rebuilt from that state. Keep the
snapshot objects referenced by the archive index when pruning old data.

The operational schedule was enabled after local tests, a public-source run,
the public audit, a Pages build, and a successful manual GitHub Actions pilot.
GitHub scheduled events can be delayed; the map's timestamps are the
authoritative record of what was actually checked and published.

Thermal reconstructions for the existing map selector entries are built with
`scripts/build_thermal_history.py`. They retain categories and cell metrics under
`data/thermal/history/`, with an explicit reconstruction label in the map.
Future operational manifests store full thermal metrics as a content-addressed object.

The separate **Sasaluma snapshoti** button opens thermal-only publication slots
with a selector, a time slider and previous/next controls. It displays the six
thermal categories and cell metrics, without calculating or displaying total risk.
Both captured and reconstructed slots use their own reference time and retained
grid layout. Opening a slot does not load the current snow forecast or require
its forecast version timestamp; archived slots remain available across dates.
The workstation archives each prepared :25 product for its :35 Riga publication
slot in `data/thermal/history/slots/<UTC-slot>/`. The index marks these entries
with `thermal_snapshot`; their historical freshness uses the slot reference time.
Each slot stores only derived `latest.json` and `metrics.bin.gz`, independently
of forecast acquisition and combined-risk snapshots.

The 19 slots from 2026-12-13 00:35 to 2026-12-17 12:35 Riga time were replayed
with `scripts/build_frost_snapshots.py`. These are explicitly marked historical
reconstructions, not captures of the original publication. The replay initializes
from August and advances the same hourly equations once, emitting each slot
using only observations up to that slot and previously completed soil-temperature
days. Current source records can include later corrections. A captured slot takes
precedence over a reconstruction and is retained on retries.

The workstation now requests the publication workflow directly after a successful
push of its derived assessment. A product prepared at :25 waits until :35 before
requesting publication. The request uses the workstation's existing Git credential
and retries transient failures. The scheduled GitHub triggers remain additional
checks. The slot gate permits delayed triggers to recover an unpublished Riga slot.
Parity validation evaluates the new thermal model for snapshots containing it and
retains legacy evaluation for older snapshots, comparing every KIRI grid cell.
