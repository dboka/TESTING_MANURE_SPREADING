/* Exercise real archive selection and cell decoding without a browser. */
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const { webcrypto } = require('node:crypto');
const root = path.resolve(__dirname, '..');
const read = p => JSON.parse(fs.readFileSync(path.join(root, p), 'utf8'));
const source = fs.readFileSync(path.join(root, 'src/main.js'), 'utf8');
const options = [];
const selector = { value: 'latest', disabled: true,
  replaceChildren(...items) { options.splice(0, options.length, ...items); },
  add(item) { options.push(item); } };
const forecast = read('data/snow/forecast.json');
const config = read('data/snow/config.json');
const fetched = [];
const sandbox = {
  DATA_ROOT: 'data', snapshotSelect: selector, thermalHistoryEntries: {}, archiveEntries: [],
  Option: function(text, value) { this.text = text; this.value = value; },
  Intl, Date, Map, Uint8Array, DataView, Blob, Response, DecompressionStream,
  crypto: webcrypto, atob: text => Buffer.from(text, 'base64').toString('binary'),
  operationStamp: new Intl.DateTimeFormat('lv-LV', { timeZone: 'Europe/Riga' }),
  loadSnowData: async () => ({ forecast, config }),
  fetch: async url => {
    const relative = url.split('?')[0]; fetched.push(relative);
    try { return new Response(fs.readFileSync(path.join(root, relative))); }
    catch { return new Response('', { status: 404 }); }
  },
  window: {},
};
vm.createContext(sandbox);
vm.runInContext(source.slice(source.indexOf('async function loadArchiveIndex()'), source.indexOf('async function loadOperationalObject(')), sandbox);
vm.runInContext(source.slice(source.indexOf('async function loadDailySnapshot('), source.indexOf('snapshotSelect.addEventListener("change"')), sandbox);
vm.runInContext(fs.readFileSync(path.join(root, 'src/frost.js'), 'utf8'), sandbox);

(async () => {
  await sandbox.loadArchiveIndex();
  const entries = sandbox.archiveEntries.filter(e => e.thermalOnly && e.date >= '2026-11-01' && e.date <= '2026-12-02');
  assert.equal(entries.length, 32);
  for (let d = 1; d <= 30; d++) assert(entries.some(e => e.date === `2026-11-${String(d).padStart(2, '0')}`));
  assert(options.some(o => o.value === '2026-11-27' && o.text.includes('12.00')));
  const geometry = read('data/snow/' + forecast.layout_root + '/cell_geometry.json');
  for (const entry of entries) {
    const snapshot = await sandbox.loadDailySnapshot(entry);
    assert.equal(snapshot.frost, null);
    assert.equal(snapshot.stations, null);
    assert.equal(snapshot.forecast.hours.length, 1);
    assert.equal(snapshot.forecast.hours[0], entry.captured_at_utc);
    assert.equal(snapshot.forecast.point_layout_hash, geometry.point_layout_hash);
    assert(snapshot.forecast.points.every(point => point[2].length === 1 && point[2][0] === -1));
    const history = sandbox.thermalHistoryEntries[entry.date];
    const prefix = 'data/thermal/history/' + history.path;
    const raw = read(prefix + '/latest.json');
    const decoded = sandbox.window.KiriFrost.decode(raw, geometry);
    assert(decoded, `Cannot decode ${entry.date}`);
    assert(sandbox.window.KiriFrost.fresh(decoded, Date.parse('2099-01-01')), 'Historical freshness must use its reference');
    assert.equal(raw.reference_time_utc, entry.captured_at_utc);
    const view = await sandbox.window.KiriFrost.metrics(prefix, decoded);
    assert.equal(view.byteLength, Object.keys(raw.metrics).length * geometry.cells.length * 4);
    const cell = sandbox.window.KiriFrost.cell(decoded, geometry.cells[0][0], new Date());
    assert.equal(cell.category, decoded.categories[0]);
  }
  assert(!fetched.some(p => p === 'data/frost/latest.json' || p === 'data/frost/stations.json'));
  console.log('Verified 32 daily archive choices, historical time, missing forecast isolation, grid classes and metric checksums');
})().catch(error => { console.error(error); process.exitCode = 1; });
