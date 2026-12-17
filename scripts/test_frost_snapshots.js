/* Check complete slot assets and slider ordering, racing requests and return to current view. */
const fs = require('node:fs');
const path = require('node:path');
const zlib = require('node:zlib');
const crypto = require('node:crypto');
const assert = require('node:assert/strict');
const { entries, create } = require('../src/frost-snapshots.js');
const frost = require('../src/frost.js');
const root = path.resolve(__dirname, '..');
const read = p => JSON.parse(fs.readFileSync(path.join(root, p), 'utf8'));
const history = read('data/thermal/history/index.json');
const snapshots = entries(history);
const range = snapshots.filter(e => e.reference_time_utc >= '2026-12-12T22:35:00Z' &&
  e.reference_time_utc <= '2026-12-17T10:35:00Z');
assert.equal(range.length, 19);
for (let i = 0; i < range.length; i++) {
  const entry = range[i];
  if (i) assert.equal(Date.parse(entry.reference_time_utc)-Date.parse(range[i-1].reference_time_utc), 6*3600000);
  const prefix = 'data/thermal/history/' + entry.path;
  const meta = read(prefix + '/latest.json');
  assert(meta.thermal_snapshot);
  assert.equal(meta.reference_time_utc, entry.reference_time_utc);
  assert(Date.parse(meta.data_time_utc) <= Date.parse(meta.reference_time_utc));
  assert.equal(Buffer.from(meta.classes, 'base64').length, 2*64579);
  assert.equal(meta.counts.reduce((a,b) => a+b, 0), 64579);
  const compressed = fs.readFileSync(path.join(root,prefix,'metrics.bin.gz'));
  assert.equal(crypto.createHash('sha256').update(compressed).digest('hex'), meta.metrics_sha256);
  assert.equal(zlib.gunzipSync(compressed).length, Object.keys(meta.metrics).length * 64579 * 4);
  assert(frost.fresh({...meta, reconstructed:false}, Date.parse('2099-01-01')), 'Captured snapshots must stay anchored to their historical reference');
  for (const key of ['risk_bins', 'snow_forecast', 'ifs', 'moisture']) assert(!(key in meta));
}

const elements = new Map();
function element(id) {
  if (!elements.has(id)) elements.set(id, { hidden:id==='frostSnapshotsPanel', value:'', disabled:true,
    events:{}, classes:new Set(), attributes:{},
    addEventListener(name,fn) { this.events[name]=fn; },
    setAttribute(name,value) { this.attributes[name]=value; },
    replaceChildren(...options) { this.options=options; }, focus() {},
    classList:{ add() {}, remove() {} },
  });
  return elements.get(id);
}
global.document = { hidden:false, getElementById:element };
global.Option = function(text,value) { this.text=text; this.value=value; };
global.setInterval = () => 0;
global.fetch = async url => {
  const relative = url.split('?')[0];
  if (relative.endsWith('latest.json')) await new Promise(resolve => setTimeout(resolve, relative.includes(range[0].path) ? 25 : 0));
  try { return new Response(fs.readFileSync(path.join(root,relative))); }
  catch { return new Response('',{status:404}); }
};

(async () => {
  const applied=[];
  let latest=false;
  const ui=create({ begin() {}, async openSnapshot(entry,data,isCurrent) {
    assert.equal(data.reference_time_utc,entry.reference_time_utc);
    if(isCurrent()) applied.push(entry.key);
  }, async openLatest(isCurrent) { if(isCurrent()) latest=true; } });
  await element('frostSnapshotsButton').events.click();
  assert.equal(element('frostSnapshotsPanel').hidden,false);
  assert.equal(element('frostSnapshotsCount').textContent,`${snapshots.length} / ${snapshots.length}`);
  assert.equal(applied.at(-1),snapshots.at(-1).key);
  await Promise.all([ui.choose(0),ui.choose(snapshots.length-1)]);
  assert.equal(applied.at(-1),snapshots.at(-1).key);
  assert.equal(applied.length,2,'A stale slider response must not replace the chosen snapshot');
  await element('frostSnapshotsPrevious').events.click();
  assert.equal(element('frostSnapshotsSlider').value,String(snapshots.length-2));
  await element('frostSnapshotsLatest').events.click();
  assert(latest);
  assert.equal(element('frostSnapshotsPanel').hidden,true);
  console.log('Verified 19 six-hour thermal-only snapshots, checksums, historical freshness, slider races and return to current view');
})().catch(error => { console.error(error); process.exitCode=1; });
