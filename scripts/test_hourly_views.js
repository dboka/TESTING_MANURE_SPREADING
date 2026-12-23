const assert = require("node:assert/strict");
const rain = require("../src/precipitation.js");
const frost = require("../src/frost.js");
const timeline = require("../src/risk-timeline.js");
const grid = { point_layout_hash: "test", cells: [[1, 0]] };
const data = { parameter: "tp", unit: "0.1 mm", point_layout_hash: "test", point_count: 1,
  hours: ["2026-12-23T01:00:00Z", "2026-12-23T02:00:00Z"], hourly_points: [[0, 24]] };
assert(rain.valid(data, grid));
assert.equal(rain.colorBin(24), 3);
assert.equal(rain.toHour("2026-12-23T01:59:00Z"), "2026-12-23T01:00:00Z");
assert.throws(() => rain.valid({ ...data, hours: [data.hours[0], "2026-12-23T04:00:00Z"] }, grid));
assert.throws(() => rain.valid({ ...data, hourly_points: [[0, -1]] }, grid));
const local = { local_preview: true, data_time_utc: "2026-12-23T01:00:00Z", stale_after_hours: 9 };
assert(frost.fresh(local, Date.parse("2026-12-23T01:59:59Z")));
assert(frost.fresh(local, Date.parse("2026-12-23T02:00:00Z")), "Retain the last valid state while the next hour is being calculated");
assert.equal(frost.freshness(local, Date.parse("2026-12-23T02:03:00Z")).state, "updating");
assert.equal(frost.freshness(local, Date.parse("2026-12-23T02:03:00Z")).carried_forward, true);
assert.equal(local.data_time_utc, "2026-12-23T01:00:00Z", "Keep the real source timestamp");
assert.equal(frost.freshness(local, Date.parse("2026-12-23T03:03:00Z")).state, "delayed");
assert(!frost.fresh(local, Date.parse("2026-12-23T10:00:00Z")), "The configured nine-hour expiry remains enforced");
const entry = { thermal_snapshot: true, reference_time_utc: "2026-12-22T22:35:00Z",
  data_time_utc: "2026-12-22T22:00:00Z", metrics_sha256: "test" };
const normalized = timeline.entries({ entries: { old: entry } })[0];
assert.equal(normalized.reference_time_utc, "2026-12-22T22:00:00Z");
assert.equal(timeline.clockProduct(normalized, entry).reference_time_utc, normalized.reference_time_utc);
assert.equal(timeline.entries({ entries: { bad: { ...entry, data_time_utc: "2026-12-22T22:20:00Z" } } }).length, 0);
assert.throws(() => timeline.clockProduct(normalized, { ...entry, data_time_utc: "2026-12-22T22:20:00Z" }));
console.log("Hourly precipitation, current-hour frost and exact-clock snapshot checks passed");
