/* Compare the lightweight map path with the full cell-detail path on real data. */
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const risk = require("../src/risk.js");
const frost = require("../src/frost.js");
const root = path.resolve(__dirname, "..");
const read = file => JSON.parse(fs.readFileSync(path.join(root, "data", file)));
const forecast = read("snow/forecast.json"), config = read("snow/config.json");
const geometry = read(`snow/${forecast.layout_root}/cell_geometry.json`);
const thermal = frost.decode(read(fs.existsSync(path.join(root, "data/local/thermal/latest.json")) ? "local/thermal/latest.json" : "thermal/latest.json"), geometry);
const now = new Date(thermal.data_time_utc);
const hour = new Date(Math.floor(now / 3600000) * 3600000).toISOString().replace(".000Z", "Z");
const hourIndex = forecast.hours.indexOf(hour);
if (hourIndex < 0) throw new Error("Choose matching snow and thermal data for this benchmark");
const withFrostModel = (base, id, at) => risk.withThermal(base, frost.cell(thermal, id, at), frost.labels, at);
const source = fs.readFileSync(path.join(root, "src/main.js"), "utf8");
const functionBody = source.slice(source.indexOf("function layerOptions("), source.indexOf("\nfunction showForecastLayer("));
const context = vm.createContext({ KiriRisk: risk, KiriFrost: frost, thermalLatest: thermal,
  selectedArchive: undefined, snowHourIndex: hourIndex, evaluationNow: () => now, withFrostModel,
  Uint8Array, Date, Math });
const optimized = vm.runInContext(`(${functionBody})`, context);
function detailed() {
  const snow = forecast.points.map(point => risk.evaluatePoint(point[2], forecast, config, hourIndex, null, now));
  return Uint8Array.from(geometry.cells, cell => withFrostModel(snow[cell[1]], cell[0], now).bin);
}
const fast = () => optimized("risk", geometry.cells, forecast, config).cellBins;
assert.deepEqual([...fast()], [...detailed()], "Map colors must match the full detail evaluation in every cell");
function median(run) {
  const times = Array.from({ length: 5 }, () => { const start = performance.now(); run(); return performance.now() - start; }).sort((a, b) => a - b);
  return times[2];
}
const baseline = median(detailed), updated = median(fast);
console.log(JSON.stringify({ cells: geometry.cells.length, detailed_ms: +baseline.toFixed(2), map_ms: +updated.toFixed(2), speedup: +(baseline / updated).toFixed(2), parity: true }));
