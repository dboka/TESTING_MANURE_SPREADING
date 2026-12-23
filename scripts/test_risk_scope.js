const assert = require("node:assert/strict");
const risk = require("../src/risk.js");
const now = new Date("2026-12-23T06:00:00Z");
const forecast = { source_updated_at_utc: "2026-12-23T05:00:00Z", hours: ["2026-12-23T06:00:00Z", "2026-12-23T07:00:00Z"] };
const config = { warning_threshold_cm: 2, stale_after_hours: 24 };
const labels = ["", "clear", "freezing", "frozen", "thaw", "snowmelt", "unknown"];
const base = values => risk.evaluatePoint(values, forecast, config, 0, 1, now);
const thermal = (values, state) => risk.withThermal(base(values), { independent: state, category: state, data_time_utc: now.toISOString() }, labels, now);

assert.equal(thermal([0, 0], 1).status, "clear", "Unimplemented moisture must not suppress a clear snow/frost result");
assert.equal(thermal([0, 0], 1).models.moisture.included, false);
assert.equal(thermal([-1, -1], 1).status, "insufficient", "Missing snow must remain visible");
assert.equal(thermal([0, 0], 6).status, "insufficient", "Missing thermal data must remain visible");
assert.equal(thermal([30, 0], 6).status, "restriction", "Known restriction wins over missing data");
assert.equal(thermal([0, 0], 3).status, "restriction");
assert.equal(thermal([0, 0], 2).status, "warning");
assert.equal(thermal([0, 0], 4).status, "warning");
assert.equal(thermal([0, 0], 5).status, "insufficient");
assert.equal(thermal([0, 5], 1).status, "warning", "A future thin snow cover still triggers a warning");
const future = risk.evaluatePoint([0, 0], forecast, config, 1, 1, now);
assert.equal(risk.withThermal(future, { independent: 1, category: 1 }, labels, now).status, "insufficient");
const stale = risk.evaluatePoint([0, 0], { ...forecast, source_updated_at_utc: "2026-12-20T05:00:00Z" }, config, 0, 1, now);
assert.equal(stale.models.snow.status, "unavailable");
const legacy = base([0, 0]);
legacy.models.moisture.included = true;
assert.equal(risk.withThermal(legacy, { independent: 1, category: 1 }, labels, now).status, "insufficient", "Saved v1 archive semantics are preserved");
for (const snow of ["clear", "warning", "restriction", "unavailable"]) {
  for (const frost of ["clear", "warning", "restriction", "unavailable"]) {
    const models = { snow: { status: snow }, frost: { status: frost }, moisture: { status: "unassessed", included: false } };
    assert.equal(risk.combinedStatus(snow, frost), risk.combine(1, null, models, []).status);
  }
}
console.log("Risk coverage, priorities, missing/future/stale data, and legacy archive cases passed");
