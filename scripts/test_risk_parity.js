// Compare the saved operational bins with the browser's scientific risk rules.
const fs = require("node:fs");
const path = require("node:path");
const zlib = require("node:zlib");
const risk = require("../src/risk.js");
const thermalRules = require("../src/frost.js");

const root = path.resolve(__dirname, "..");
const operationalRoot = process.env.KIRI_PARITY_ARCHIVE || path.join(root, "data/operational");
const index = JSON.parse(fs.readFileSync(path.join(operationalRoot, "index.json")));
if (!index.snapshots.length) throw new Error("No operational snapshot to verify");
const entry = index.snapshots.at(-1);
const manifest = JSON.parse(fs.readFileSync(path.join(operationalRoot, entry.manifest_path)));
const object = (name, binary = false) => {
  const raw = zlib.gunzipSync(fs.readFileSync(path.join(operationalRoot, manifest.objects[name].path)));
  return binary ? raw : JSON.parse(raw);
};
const forecast = object("snow");
const config = object("snow_config");
const frost = object("frost");
const bins = object("risk_bins", true);
const geometry = JSON.parse(fs.readFileSync(path.join(root, "data/snow", forecast.layout_root, "cell_geometry.json")));
const frostIndex = new Map(frost.cell_ids.map((id, i) => [id, i]));
const now = new Date(manifest.captured_at_utc);
const thermal = manifest.objects.thermal ? thermalRules.decode(object("thermal"), geometry) : null;
const hourIndex = forecast.hours.indexOf(manifest.forecast_hour_utc);
if (bins.length !== geometry.cells.length) throw new Error("Risk bin count differs from the KIRI grid");
for (let offset = 0; offset < bins.length; offset++) {
  const cell = geometry.cells[offset];
  const i = frostIndex.get(cell[0]);
  const observation = i === undefined ? null : {
    value_milli: frost.values_milli[i], data_time_utc: frost.data_time_utc,
    stale_after_hours: frost.stale_after_hours, date: frost.date,
    nearest_station_km: frost.nearest_station_km[i],
  };
  const point = forecast.points[cell[1]];
  const base = risk.evaluatePoint(point[2], forecast, config, hourIndex, cell[0], now);
  if ((manifest.risk_method_version || 1) < 2) base.models.moisture.included = true;
  const expected = thermal
    ? risk.withThermal(base, thermalRules.cell(thermal, cell[0], now), thermalRules.labels, now).bin
    : risk.withFrost(base, observation, now).bin;
  if (bins[offset] !== expected) {
    throw new Error(`Risk mismatch for cell ${cell[0]}: ${bins[offset]} versus ${expected}`);
  }
}
console.log(`Risk parity verified for ${bins.length} cells`);
