/* Exercise hourly handover using both the real map path and cell-detail rules. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const risk = require("../src/risk.js");
const frost = require("../src/frost.js");
const summary = require("../src/risk-summary.js");
const source = fs.readFileSync(path.join(__dirname, "../src/main.js"), "utf8");
const mapFunction = source.slice(source.indexOf("function layerOptions("), source.indexOf("\nfunction showForecastLayer("));
const baseTime = Date.parse("2026-12-23T08:00:00Z");
const hourMs = 3600000;
const original = {
  layout: "test", local_preview: true, data_time_utc: "2026-12-23T08:00:00Z", stale_after_hours: 9,
  categories: Uint8Array.from([1, 3]), independent: Uint8Array.from([1, 3]), index: new Map([[1, 0], [2, 1]]),
};
const cells = [[1, 0], [2, 0]];
function verify(data, at, selectedOffset = 0, snowTenths = 0) {
  const now = new Date(at);
  const selected = Math.floor(at / hourMs) * hourMs + selectedOffset * hourMs;
  const forecast = { source_updated_at_utc: new Date(at - hourMs).toISOString(),
    hours: [new Date(selected).toISOString().replace(".000Z", "Z")], points: [[0, 0, [snowTenths]]] };
  const config = { warning_threshold_cm: 2, stale_after_hours: 24 };
  const results = cells.map(cell => risk.withThermal(risk.evaluatePoint(forecast.points[0][2], forecast, config, 0, cell[0], now),
    frost.cell(data, cell[0], now), frost.labels, now));
  const context = vm.createContext({ KiriRisk: risk, KiriFrost: frost, thermalLatest: data, selectedArchive: undefined,
    snowHourIndex: 0, evaluationNow: () => now, Uint8Array, Date, Math });
  const mapOptions = vm.runInContext(`(${mapFunction})`, context)("risk", cells, forecast, config);
  assert.deepEqual([...mapOptions.cellBins], results.map(result => result.bin));
  return results;
}
let results = verify(original, baseTime + hourMs - 1);
assert.deepEqual(results.map(result => result.status), ["clear", "restriction"]);
assert(!results[0].models.frost.carried_forward);

for (const minutes of [0, 3, 19, 20, 59]) {
  results = verify(original, baseTime + hourMs + minutes * 60000);
  assert.deepEqual(results.map(result => result.status), ["clear", "restriction"], `No artificial gap at minute ${minutes}`);
  assert(results[0].models.frost.carried_forward);
  assert.equal(results[0].models.frost.data_time_utc, original.data_time_utc);
  assert.equal(results[0].forecast_hour_utc, "2026-12-23T09:00:00Z");
  assert.match(summary.describe(results[0]).conditions[1].detail, /10.00 novērojumiem/);
}
const next = { ...original, data_time_utc: "2026-12-23T09:00:00Z" };
results = verify(next, baseTime + hourMs + 20 * 60000);
assert(!results[0].models.frost.carried_forward, "The waiting label clears when the new product arrives");
assert.equal(results[0].models.frost.data_time_utc, next.data_time_utc);

results = verify({ ...original, update_failed: true }, baseTime + hourMs + 3 * 60000);
assert.deepEqual(results.map(result => result.status), ["clear", "restriction"]);
assert.equal(results[0].models.frost.data_state, "delayed");
assert.match(summary.describe(results[0]).conditions[1].detail, /Atjaunošana kavējas/);

results = verify(original, baseTime + hourMs + 3 * 60000, 1);
assert(results.every(result => result.models.frost.status === "unavailable"), "Do not turn the last state into a future forecast");
results = verify(original, baseTime + 9 * hourMs);
assert(results.every(result => result.status === "insufficient"), "Do not continue clear or restrictive claims past the configured expiry");
results = verify(original, baseTime + 9 * hourMs, 0, 30);
assert(results.every(result => result.status === "restriction"), "A known snow restriction still wins over missing frost");
assert(!frost.fresh({ ...original, data_time_utc: "2026-12-23T11:00:00Z" }, baseTime));
assert(!frost.fresh({ ...original, generated_at_utc: "2026-12-23T17:00:00Z" }, baseTime + 9 * hourMs), "Regenerating a file does not renew old observations");
assert(frost.fresh({ ...original, thermal_snapshot: true, reference_time_utc: original.data_time_utc }, Date.parse("2099-01-01")));
console.log("Hourly handover verified: no 00–20 minute gap, true source time, recovery, failed refresh, expiry, future-hour isolation and map/detail parity");
