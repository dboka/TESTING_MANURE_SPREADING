const assert = require("node:assert/strict");
const risk = require("../src/risk.js");
const summary = require("../src/risk-summary.js");
const now = new Date("2026-12-23T08:00:00Z");
const forecast = { source_updated_at_utc: "2026-12-23T07:00:00Z",
  hours: Array.from({ length: 60 }, (_, i) => new Date(+now + i * 3600000).toISOString().replace(".000Z", "Z")) };
const config = { warning_threshold_cm: 2, stale_after_hours: 24 };
const labels = ["", "Nesasalusi augsne", "Augsne sasalst", "Sasalusi augsne", "Daļēji atkususi augsne", "Atkusnis", "Nepietiek datu"];
const withState = (values, state) => risk.withThermal(risk.evaluatePoint(values, forecast, config, 0, 1, now),
  { independent: state, category: state, data_time_utc: now.toISOString() }, labels, now);
const zero = () => Array(60).fill(0);

let result = withState(zero(), 1), view = summary.describe(result);
assert.equal(view.title, "Ierobežojums nav konstatēts");
assert.equal(view.conditions[0].title, "Sniegs nav prognozēts");
assert.equal(view.conditions[1].title, "Sasalums nav konstatēts");
assert(!JSON.stringify(view).includes("Izkliede ir atļauta"));

view = summary.describe(withState(zero(), 3));
assert.equal(view.title, "Izkliede ir ierobežota");
assert.match(view.explanation, /sasalušu augsni/);
assert.equal(view.conditions[0].title, "Sniegs nav prognozēts");

let values = zero(); values[0] = 26;
view = summary.describe(withState(values, 6));
assert.equal(view.status, "restriction");
assert.match(view.explanation, /2,6 cm/);
assert.equal(view.conditions[1].title, "Sasalumu nevar novērtēt");

values = zero(); values[32] = 20;
result = withState(values, 1); view = summary.describe(result);
assert.equal(view.title, "Brīdinājums pirms izkliedes");
assert.equal(view.conditions[0].title, "Sniegs nav prognozēts");
assert.match(view.explanation, /pēc 32 h/);
assert.match(view.conditions[0].detail, /0 cm.*32 h/);

values = zero(); values[0] = 1;
view = summary.describe(withState(values, 1));
assert.match(view.explanation, /0,1 cm/);

view = summary.describe(withState(zero(), 4));
assert.equal(view.conditions[1].title, "Augsne ir daļēji atkususi");
assert.match(view.explanation, /nav pilnībā atkususi/);
view = summary.describe(withState(zero(), 2));
assert.match(view.explanation, /sāk sasalt/);

view = summary.describe(withState(zero(), 6));
assert.equal(view.title, "Risku nevar pilnībā novērtēt");
assert.match(view.explanation, /sasaluma datu/);
assert.equal(view.conditions[1].status, "unavailable");

result = withState(zero(), 1);
result.models.moisture.included = true;
result = risk.combine(1, forecast.hours[0], result.models, []);
assert.match(summary.describe(result).explanation, /arhīva versijā mitruma risks/);
view = summary.describe({ status: "restriction", models: { snow: { status: "clear", value: 0 }, frost: { status: "restriction", value: -.001 } } });
assert.match(view.conditions[1].detail, /−?\-?0,001 °C/);
view = summary.describe({ status: "clear", models: { snow: { status: "clear", value: 0 }, frost: {
  status: "clear", data_time_utc: "2026-12-23T08:00:00Z", carried_forward: true, data_state: "updating" } } });
assert.equal(view.conditions[1].title, "Sasalums nav konstatēts");
assert.match(view.conditions[1].detail, /10.00 novērojumiem/);
assert.match(view.conditions[1].detail, /Gaida jaunāko aprēķinu/);
console.log("Plain-language risk explanations verified: clear, frost/snow restrictions, future snow, thin snow, freezing/thawing, missing data and legacy archives");
