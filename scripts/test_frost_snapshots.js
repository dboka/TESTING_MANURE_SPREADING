/* Verify V4 history, total-risk mapping, as-of snow and timeline races. */
const fs = require('node:fs');
const path = require('node:path');
const zlib = require('node:zlib');
const crypto = require('node:crypto');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const { entries, mapData, clockProduct, create } = require('../src/risk-timeline.js');
const frost = require('../src/frost.js');
const risk = require('../src/risk.js');
const root = path.resolve(__dirname, '..');
const read = p => JSON.parse(fs.readFileSync(path.join(root,p),'utf8'));
const history = read('data/thermal/history/index.json');
const terms = entries(history);
assert.equal(history.model_version,4);
assert.equal(terms[0].reference_time_utc,'2026-10-31T22:00:00Z');
assert(terms.length>=207);
const config = read('data/thermal/config.json');
assert.equal(config.thaw_rate,3);
assert.equal(config.frost_cap_degree_hours,436);
for(let i=1;i<terms.length;i++) {
 const gap=Date.parse(terms[i].reference_time_utc)-Date.parse(terms[i-1].reference_time_utc);
 assert(gap>0 && gap%(6*3600000)===0);
 if(i<207)assert.equal(gap,6*3600000,'The initial November-to-December replay must be complete');
}
for(const entry of terms) {
 const prefix='data/thermal/history/'+entry.path;
 const meta=clockProduct(entry,read(prefix+'/latest.json'));
 assert.equal(meta.version,4);
 assert.equal(meta.reference_time_utc,entry.reference_time_utc);
 assert(Date.parse(meta.data_time_utc)<=Date.parse(meta.reference_time_utc));
 assert.equal(Buffer.from(meta.classes,'base64').length,2*64579);
 assert.equal(meta.counts.reduce((a,b)=>a+b,0),64579);
 const compressed=fs.readFileSync(path.join(root,prefix,'metrics.bin.gz'));
 assert.equal(crypto.createHash('sha256').update(compressed).digest('hex'),meta.metrics_sha256);
 assert.equal(zlib.gunzipSync(compressed).length,Object.keys(meta.metrics).length*64579*4);
 assert(frost.fresh(meta,Date.parse('2099-01-01')));
}
const elements=new Map();
function element(id) {
 if(!elements.has(id))elements.set(id,{value:'',disabled:true,events:{},attributes:{},
  addEventListener(name,fn){this.events[name]=fn;},setAttribute(name,value){this.attributes[name]=value;}});
 return elements.get(id);
}
global.document={hidden:false,getElementById:element};
global.setInterval=()=>0;
global.fetch=async url=> {
 const relative=url.split('?')[0];
 if(relative.startsWith('data/local/'))return new Response('',{status:404});
 if(relative.includes(terms[0].path)) await new Promise(resolve=>setTimeout(resolve,20));
 try{return new Response(fs.readFileSync(path.join(root,relative)));}catch{return new Response('',{status:404});}
};
(async()=> {
 const applied=[];let latest=false;
 const ui=create({begin(){},async openSnapshot(entry,data,isCurrent){
  assert.equal(data.reference_time_utc,entry.reference_time_utc);
  if(isCurrent())applied.push(entry.key);
 },async openLatest(isCurrent){if(isCurrent())latest=true;}});
 await ui.refresh();
 assert.equal(element('riskTimelineSlider').max,String(terms.length));
 assert.equal(element('riskTimelineTime').textContent,'Aktuāli');
 await Promise.all([ui.choose(0),ui.choose(terms.length-1)]);
 assert.equal(applied.length,1);
 assert.equal(applied.at(-1),terms.at(-1).key);
 await element('riskTimelinePrevious').events.click();
 assert.equal(element('riskTimelineSlider').value,String(terms.length-2));
 await element('riskTimelineLatest').events.click();assert(latest);
 assert.equal(element('riskTimelineTime').textContent,'Aktuāli');
 const source=fs.readFileSync(path.join(root,'src/main.js'),'utf8');
 let callbacks;const opened=[];
 const sandbox={DATA_ROOT:'data',fetch:global.fetch,console,Response,DecompressionStream,Date,Map,
  KiriRiskTimeline:{entries,mapData,create(value){callbacks=value;}},KiriFrost:frost,
  loadSnowGeometry:async({layout_root})=>read(`data/snow/${layout_root}/cell_geometry.json`),
  localDateHour:at=>({date:at.slice(0,10)}),
  async loadSnowMap(snapshot){opened.push(snapshot);},
 };
 vm.createContext(sandbox);
 const start=source.indexOf('let riskSnowSourcesPromise;');
 vm.runInContext(source.slice(start,source.indexOf('\nsetInterval(',start)),sandbox);
 // Fixed historical fixtures must remain testable during future forecast outages.
 for(const entry of [terms[0],terms[206]]) {
  const meta=clockProduct(entry,read('data/thermal/history/'+entry.path+'/latest.json'));
  await callbacks.openSnapshot(entry,meta,()=>true);
  const data=opened.at(-1);
  assert(data.entry.riskTimeline);
  const geometry=await sandbox.loadSnowGeometry(data.forecast);
  const decoded=frost.decode(data.thermal,geometry);assert(decoded);
  const now=new Date(entry.reference_time_utc);
  const hour=data.entry.snowMissing ? 0 : data.forecast.hours.indexOf(new Date(Math.floor(+now/3600000)*3600000).toISOString().replace('.000Z','Z'));
  assert(hour>=0);
  if(data.entry.snowMissing)assert(data.forecast.points.every(point=>point[2][0]===-1));
  else assert(Date.parse(data.forecast.source_updated_at_utc)<=+now);
  const cold=decoded.independent.findIndex(value=>value===3);
  if(cold>=0){
   const cell=geometry.cells[cold];
   const base=risk.evaluatePoint(data.forecast.points[cell[1]][2],data.forecast,data.config,hour,cell[0],now);
   assert.equal(risk.withThermal(base,frost.cell(decoded,cell[0],now),frost.labels,now).status,'restriction');
  }
 }
 assert(opened[0].entry.snowMissing);
 assert(!opened.at(-1).entry.snowMissing,'The retained December fixture includes a historical snow forecast');
 const missing=risk.evaluatePoint([-1],{hours:['2026-10-31T22:00:00Z']}, {},0,1,new Date(terms[0].reference_time_utc));
 assert.equal(risk.withThermal(missing,{category:3,independent:3,data_time_utc:terms[0].data_time_utc},frost.labels,new Date(terms[0].reference_time_utc)).status,'restriction');
 assert.equal(risk.withThermal(missing,{category:1,independent:1,data_time_utc:terms[0].data_time_utc},frost.labels,new Date(terms[0].reference_time_utc)).status,'insufficient');
 console.log(`Verified ${terms.length} V4 risk terms, all grid assets, no future snow, missing snow, known restrictions and slider races`);
})().catch(error=>{console.error(error);process.exitCode=1;});
