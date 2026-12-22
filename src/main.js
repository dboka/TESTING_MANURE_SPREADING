const DATA_ROOT = "data";
const LATVIA_BOUNDS = L.latLngBounds([55.55, 20.45], [58.25, 28.35]);
const GRID_ZOOM = 10;

const map = L.map("map", {
  preferCanvas: true,
  zoomControl: false,
  zoomAnimation: false,
  fadeAnimation: false,
  markerZoomAnimation: false,
  minZoom: 6,
  maxZoom: 14,
  maxBounds: LATVIA_BOUNDS.pad(0.18),
  maxBoundsViscosity: 0.9,
});

L.control.zoom({ position: "topright" }).addTo(map);
L.tileLayer(
  "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
  {
    maxZoom: 18,
    updateWhenZooming: false,
    updateInterval: 80,
    keepBuffer: 2,
    attribution: "Tiles © Esri, HERE, Garmin, OpenStreetMap contributors",
  },
).addTo(map);

const renderer = L.canvas({ padding: 0.15 });
map.createPane("snowPane");
map.getPane("snowPane").style.zIndex = 390;
map.getPane("snowPane").style.pointerEvents = "none";
map.createPane("boundaryPane");
map.getPane("boundaryPane").style.zIndex = 410;
map.getPane("boundaryPane").style.pointerEvents = "none";
const boundaryRenderer = L.canvas({ pane: "boundaryPane", padding: 0.15 });
map.createPane("hoverPane");
map.getPane("hoverPane").style.zIndex = 450;
map.getPane("hoverPane").style.pointerEvents = "none";
const hoverRenderer = L.canvas({ pane: "hoverPane", padding: 0.15 });
const backButton = document.querySelector("#backButton");
const snapshotSelect = document.querySelector("#snapshotSelect");
const infoPanel = document.querySelector(".info");
const infoLabel = document.querySelector("#infoLabel");
const infoTitle = document.querySelector("#infoTitle");
const infoDetail = document.querySelector("#infoDetail");
const cellResult = document.querySelector("#cellResult");
const resultStatus = document.querySelector("#resultStatus");
const resultReasons = document.querySelector("#resultReasons");
const resultMeta = document.querySelector("#resultMeta");
const whyCellButton = document.querySelector("#whyCellButton");
const thermalCell = document.querySelector("#thermalCell");
const thermalDate = document.querySelector("#thermalDate");
const toggleSoil = document.querySelector("#toggleSoil");
const soilControls = document.querySelector("#soilControls");
const frostHistoryPanel = document.querySelector("#frostHistory");
const frostChart = document.querySelector("#frostChart");
const frostChartMeta = document.querySelector("#frostChartMeta");
const frostControls = document.querySelector("#frostControls");
const frostDate = document.querySelector("#frostDate");
const frostStations = document.querySelector("#frostStations");
const status = document.querySelector("#status");
const operationsSummary = document.querySelector("#operationsSummary");
const operationsWorkflow = document.querySelector("#operationsWorkflow");
const operationsDatasets = document.querySelector("#operationsDatasets");
const riskView = document.querySelector("#riskView");
const whyView = document.querySelector("#whyView");
const viewButton = document.querySelector("#viewButton");
const riskTimeLabel = document.querySelector("#riskTimeLabel");
const riskHistoryNotice = document.querySelector("#riskHistoryNotice");
const whyHistoryNotice = document.querySelector("#whyHistoryNotice");
const modelNotice = document.querySelector("#modelNotice");
const modelButtons = Array.from(document.querySelectorAll(".model-button"));
const modelStatuses = {
  moisture: document.querySelector("#moistureStatus"),
  snow: document.querySelector("#snowStatus"),
  frost: document.querySelector("#frostStatus"),
};
const moisture = KiriMoisture.create(map, KiriSnowMap.createLayer, modelStatuses.moisture);
const ifs = KiriIFS.create(map, KiriSnowMap.createLayer, modelStatuses.moisture);
const precipitation = KiriPrecipitation.create(map, KiriSnowMap.createLayer);
const toggleLandcover = document.querySelector("#toggleLandcover");
const toggleWater = document.querySelector("#toggleWater");
const snowControls = document.querySelector("#snowControls");
const snowTimeLabel = document.querySelector("#snowTimeLabel");
const snowTimeSlider = document.querySelector("#snowTimeSlider");
const snowTimeExtent = document.querySelector("#snowTimeExtent");
const tooltipContent = document.createElement("span");
const hoverTooltip = L.tooltip({ direction: "top", offset: [0, -8], opacity: 0.94 });
const gridCache = new Map();
const featureBoundsCache = new WeakMap();
const projectedGridCache = new WeakMap();
const snowPointCache = new Map();
const frostHistoryCache = new Map();

let municipalityLayer;
let municipalityIndex;
let municipalityFeatures;
let municipalityByCode;
let gridLayer;
let gridIndex;
let gridCoverage;
let selectedCellLayer;
let selectedMunicipality;
let hoverFeature;
let hoverLayer;
let hoverPosition;
let hoverFrame = 0;
let loadSequence = 0;
let grasslandLayer;
let croplandLayer;
let waterLayer;
let snowDataPromise;
let snowDataLoadedAt = 0;
const snowGeometryCache = new Map();
let snowMapLayer;
let snowForecast;
let snowConfig;
let frostDataPromise;
let frostDataLoadedAt = 0;
let frostLatest;
let thermalLatest;
let thermalHistoryEntries = {};
let thermalRenderSequence = 0;
let frostCellIndex;
let frostStationLayer;
let snowFirstIndex;
let snowHourIndex;
let selectedCellContext;
let snowSequence = 0;
let selectedCellFeature;
let snowDisplayedHour;
let snowClockHour = new Date().toISOString().slice(0, 13);
let snowRefreshCheckedAt = Date.now();
let snowRefreshFailed = false;
let viewMode = "risk";
let activeModel = "snow";
let archiveEntries = [];
let selectedArchive;
let operationalRiskBins;
let mapDataSequence = 0;

const localDateFormatter = new Intl.DateTimeFormat("en-CA", {
  timeZone: "Europe/Riga", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", hourCycle: "h23",
});

function localDateHour(value) {
  const parts = Object.fromEntries(localDateFormatter.formatToParts(new Date(value))
    .filter((part) => part.type !== "literal").map((part) => [part.type, part.value]));
  return { date: `${parts.year}-${parts.month}-${parts.day}`, hour: Number(parts.hour) };
}

function evaluationNow() {
  if (!selectedArchive) return new Date();
  const hour = snowForecast?.hours?.[snowHourIndex];
  return new Date(Math.max(Date.parse(selectedArchive.captured_at_utc), Date.parse(hour) || 0));
}

function showStatus(message) {
  status.textContent = message;
  status.hidden = !message;
}

const operationStamp = new Intl.DateTimeFormat("lv-LV", {
  timeZone: "Europe/Riga", day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit",
});

async function loadOperationalStatus() {
  try {
    const response = await fetch(`${DATA_ROOT}/operational/status.json`, { cache: "no-store" });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const data = await response.json();
    const nextCheck = new Date(data.next_check_utc);
    const checkTiming = Date.now() > nextCheck.getTime() + 30 * 60_000
      ? `plānotā pārbaude ${operationStamp.format(nextCheck)} kavējas`
      : `nākamā plānota ${operationStamp.format(nextCheck)}`;
    operationsSummary.textContent = `Pēdējā publicētā pārbaude ${operationStamp.format(new Date(data.validated_at_utc))} · ${checkTiming} · ${data.workflow_state === "ready" ? "dati pārbaudīti" : "daļai avotu ir problēma"}`;
    const labels = { snow: "Sniegs", precipitation: "Nokrišņi", hsaf_h28: "H28", ifs: "IFS", frost: "Augsnes temperatūra 15 cm", thermal: "Augsnes termiskais stāvoklis" };
    operationsDatasets.replaceChildren(...Object.entries(labels).map(([name, label]) => {
      const state = data.datasets?.[name];
      const row = document.createElement("li");
      const title = document.createElement("span");
      const value = document.createElement("strong");
      title.textContent = label;
      value.textContent = state?.source_time_utc
        ? `${operationStamp.format(new Date(state.source_time_utc))}${state.fresh ? "" : " · novecojis"}${state.ok === false ? " · kļūda" : state.ok === null ? " · nav tiešās piekļuves" : ""}`
        : "Nav datu";
      if (!state?.fresh || state?.ok !== true) value.classList.add("stale");
      row.append(title, value);
      return row;
    }), (() => {
      const row = document.createElement("li");
      const title = document.createElement("span");
      const value = document.createElement("strong");
      title.textContent = "Lauka mitruma sensori";
      value.textContent = "Vēl nav uzstādīti";
      row.append(title, value);
      return row;
    })());
  } catch (error) {
    operationsSummary.textContent = `Atjaunošanas statuss nav pieejams: ${error.message}`;
  }
}

async function loadWorkflowStatus() {
  try {
    const response = await fetch("https://api.github.com/repos/dboka/TESTING_MANURE_SPREADING/actions/workflows/operations.yml/runs?per_page=1", { cache: "no-store" });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const run = (await response.json()).workflow_runs?.[0];
    if (!run) return;
    const state = run.status === "completed"
      ? run.conclusion === "success" ? "veiksmīga" : "neizdevās"
      : "notiek";
    operationsWorkflow.textContent = `GitHub darbplūsma: ${state} · ${operationStamp.format(new Date(run.created_at))}`;
    operationsWorkflow.href = run.html_url;
    operationsWorkflow.classList.toggle("stale", run.status === "completed" && run.conclusion !== "success");
  } catch (_) {
    operationsWorkflow.textContent = "Skatīt GitHub darbplūsmas statusu";
  }
}

function showInfo(label, title, detail) {
  infoPanel.hidden = false;
  infoLabel.textContent = label;
  infoTitle.textContent = title;
  infoDetail.textContent = detail;
}

function municipalityStyle() {
  return { renderer: boundaryRenderer, color: "#256647", weight: 1.4, fillOpacity: 0 };
}

function visitCoordinates(coordinates, visit) {
  if (typeof coordinates[0] === "number") {
    visit(coordinates[0], coordinates[1]);
    return;
  }
  for (const part of coordinates) visitCoordinates(part, visit);
}

function featureBounds(feature) {
  const cached = featureBoundsCache.get(feature);
  if (cached) return cached;
  let minLng = Infinity;
  let minLat = Infinity;
  let maxLng = -Infinity;
  let maxLat = -Infinity;
  visitCoordinates(feature.geometry.coordinates, (lng, lat) => {
    minLng = Math.min(minLng, lng);
    minLat = Math.min(minLat, lat);
    maxLng = Math.max(maxLng, lng);
    maxLat = Math.max(maxLat, lat);
  });
  const bounds = { minLng, minLat, maxLng, maxLat };
  featureBoundsCache.set(feature, bounds);
  return bounds;
}

function pointOnSegment(lng, lat, a, b) {
  const cross = (lng - a[0]) * (b[1] - a[1]) - (lat - a[1]) * (b[0] - a[0]);
  if (Math.abs(cross) > 1e-10) return false;
  return lng >= Math.min(a[0], b[0]) - 1e-10 && lng <= Math.max(a[0], b[0]) + 1e-10 &&
    lat >= Math.min(a[1], b[1]) - 1e-10 && lat <= Math.max(a[1], b[1]) + 1e-10;
}

function pointInRing(lng, lat, ring) {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const a = ring[j];
    const b = ring[i];
    if (pointOnSegment(lng, lat, a, b)) return true;
    if ((a[1] > lat) !== (b[1] > lat) &&
        lng < ((b[0] - a[0]) * (lat - a[1])) / (b[1] - a[1]) + a[0]) {
      inside = !inside;
    }
  }
  return inside;
}

function pointInFeature(lng, lat, feature) {
  const polygons = feature.geometry.type === "MultiPolygon"
    ? feature.geometry.coordinates
    : [feature.geometry.coordinates];
  return polygons.some((rings) =>
    pointInRing(lng, lat, rings[0]) &&
    !rings.slice(1).some((hole) => pointInRing(lng, lat, hole)));
}

// Katrā peles kustībā pārbaudām tikai tuvumā esošos objektus.
function createSpatialIndex(features, lngStep, latStep, preferSmallest = false) {
  const buckets = new Map();
  const key = (x, y) => `${x}:${y}`;

  for (const feature of features) {
    const bounds = featureBounds(feature);
    const boundsArea = (bounds.maxLng - bounds.minLng) * (bounds.maxLat - bounds.minLat);
    for (let x = Math.floor(bounds.minLng / lngStep); x <= Math.floor(bounds.maxLng / lngStep); x++) {
      for (let y = Math.floor(bounds.minLat / latStep); y <= Math.floor(bounds.maxLat / latStep); y++) {
        const bucketKey = key(x, y);
        if (!buckets.has(bucketKey)) buckets.set(bucketKey, []);
        buckets.get(bucketKey).push({ feature, bounds, boundsArea });
      }
    }
  }

  // Avota novadu poligoni dažviet pārklāj valstspilsētas. Pilsētas ir
  // mazākas, tāpēc pārbaudei tām jābūt pirms apkārtējā novada.
  if (preferSmallest) {
    for (const candidates of buckets.values()) {
      candidates.sort((a, b) => a.boundsArea - b.boundsArea);
    }
  }

  return {
    find(latlng) {
      const { lng, lat } = latlng;
      const candidates = buckets.get(key(Math.floor(lng / lngStep), Math.floor(lat / latStep))) || [];
      for (const { feature, bounds } of candidates) {
        if (lng >= bounds.minLng && lng <= bounds.maxLng &&
            lat >= bounds.minLat && lat <= bounds.maxLat &&
            pointInFeature(lng, lat, feature)) return feature;
      }
      return null;
    },
  };
}

function clearHover() {
  hoverFeature = undefined;
  if (hoverLayer) map.removeLayer(hoverLayer);
  hoverLayer = undefined;
  map.removeLayer(hoverTooltip);
  map.getContainer().style.cursor = "";
}

function updateHover() {
  hoverFrame = 0;
  if (!hoverPosition || map.dragging.moving()) return;
  const gridVisible = map.getZoom() >= GRID_ZOOM;
  const index = gridVisible ? gridIndex : municipalityIndex;
  const feature = index?.find(hoverPosition);
  if (!feature) {
    if (hoverFeature) clearHover();
    return;
  }
  map.getContainer().style.cursor = gridVisible ? "pointer" : "";
  if (feature !== hoverFeature) {
    if (hoverLayer) map.removeLayer(hoverLayer);
    hoverFeature = feature;
    hoverLayer = L.geoJSON(feature, {
      interactive: false,
      style: gridVisible
        ? { renderer: hoverRenderer, color: "#b36a00", weight: 2.2, fillColor: "#ffd35a", fillOpacity: 0.42 }
        : { renderer: hoverRenderer, color: "#12683f", weight: 2.8, fillColor: "#67bb8d", fillOpacity: 0.32 },
    }).addTo(map);
    tooltipContent.textContent = gridVisible
      ? `Šūna ${feature.properties.grid_id}`
      : feature.properties.municipality_name;
    hoverTooltip.setContent(tooltipContent);
    hoverTooltip.setLatLng(hoverPosition).addTo(map);
  } else {
    hoverTooltip.setLatLng(hoverPosition);
  }
}

map.on("mousemove", (event) => {
  hoverPosition = event.latlng;
  if (!hoverFrame) hoverFrame = requestAnimationFrame(updateHover);
});
map.getContainer().addEventListener("mouseleave", () => {
  hoverPosition = undefined;
  clearHover();
});
map.on("movestart", clearHover);

function clearSelection() {
  snowSequence += 1;
  if (selectedCellLayer) map.removeLayer(selectedCellLayer);
  selectedCellLayer = undefined;
  selectedCellFeature = undefined;
  selectedCellContext = undefined;
  moisture.selectCell(null);
  ifs.selectCell(null);
  precipitation.selectCell(null);
  snowDisplayedHour = undefined;
  selectedMunicipality = undefined;
  clearHover();
  backButton.hidden = map.getZoom() < GRID_ZOOM;
  infoPanel.hidden = true;
  cellResult.hidden = true;
  frostHistoryPanel.hidden = true;
  renderThermalCell();
  if (viewMode !== "why" || activeModel !== "moisture") {
    modelStatuses.moisture.textContent = "Vēl nav novērtēts";
  }
  modelStatuses.snow.textContent = selectedArchive?.reconstructed
    ? "Nav saglabātas prognozes" : snowForecast ? "Izvēlieties šūnu" : "Nav datu";
  modelStatuses.frost.textContent = KiriFrost.fresh(thermalLatest, evaluationNow())
    ? "Izvēlieties šūnu" : KiriFrost.labels[KiriFrost.unknown];
  showStatus("");
}

function selectCell(feature) {
  precipitation.selectCell(feature.properties.grid_id);
  ifs.selectCell(feature.properties.grid_id);
  const sequence = ++snowSequence;
  selectedMunicipality = municipalityByCode?.get(String(feature.properties.municipality_code));
  if (!selectedMunicipality) throw new Error("Šūnas pašvaldība nav atrasta");
  selectedCellFeature = feature;
  moisture.selectCell(feature.properties.grid_id, feature.properties.municipality_code);
  selectedCellContext = undefined;
  frostHistoryPanel.hidden = true;
  snowDisplayedHour = new Date().toISOString().slice(0, 13);
  if (selectedCellLayer) map.removeLayer(selectedCellLayer);
  selectedCellLayer = L.geoJSON(feature, {
    interactive: false,
    style: { renderer, color: "#163e2e", weight: 2.2, opacity: 1, fillColor: "#f5d274", fillOpacity: 0.2 },
  }).addTo(map);
  renderThermalCell();
  showInfo("1 × 1 km šūna", `Šūna ${feature.properties.grid_id} · ${selectedMunicipality.properties.municipality_name}`, "");
  cellResult.hidden = false;
  cellResult.className = "cell-result";
  resultStatus.textContent = "Ielādē šūnas rezultātu…";
  resultReasons.textContent = "";
  resultMeta.textContent = "";
  whyCellButton.hidden = viewMode !== "risk";
  const code = String(selectedMunicipality.properties.municipality_code);
  (snowForecast ? Promise.resolve({ forecast: snowForecast, config: snowConfig }) : loadSnowData())
    .then(async ({ forecast, config }) => ({
    forecast, config, cells: await loadSnowPoints(code, forecast),
  })).then(({ forecast, config, cells }) => {
    if (sequence !== snowSequence) return;
    if (cells.point_layout_hash && cells.point_layout_hash !== forecast.point_layout_hash) {
      throw new Error("Nesakrīt šūnu un prognozes punktu versijas");
    }
    const match = (cells.cells || cells)[String(feature.properties.grid_id)];
    const point = match && forecast.points[match[0]];
    if (!point) throw new Error("Šūnai nav piesaistīta prognozes punkta");
    selectedCellContext = { point, forecast, config, match, cellId: feature.properties.grid_id };
    renderSelectedCell();
  }).catch((error) => {
    if (sequence !== snowSequence) return;
    cellResult.className = "cell-result insufficient";
    resultStatus.textContent = "Nepietiek datu";
    resultReasons.textContent = error.message;
  });
}

function renderSelectedCell() {
  if (!selectedCellContext || !selectedCellFeature) return;
  const { point, forecast, config, match, cellId } = selectedCellContext;
  const now = evaluationNow();
  const snowResult = KiriRisk.evaluatePoint(point[2], forecast, config, snowHourIndex, cellId, now);
  const result = withFrostModel(snowResult, cellId, now);
  selectedCellContext.result = result;
  cellResult.className = `cell-result ${result.status}`;
  resultStatus.textContent = result.reasons.length
    ? `${result.label} · ${result.reasons[0].title.toLowerCase()}` : result.label;
  resultReasons.replaceChildren();
  if (result.reasons.length) {
    for (const reason of result.reasons) {
      const paragraph = document.createElement("p");
      paragraph.textContent = reason.detail;
      resultReasons.append(paragraph);
    }
  } else {
    const paragraph = document.createElement("p");
    paragraph.textContent = result.status === "insufficient"
      ? result.models.snow.status === "unavailable"
        ? `Sniega prognoze šai stundai nav pieejama. Mitrums vēl nav novērtēts.${result.models.frost.status === "unavailable" ? " Augsnes termiskā stāvokļa aplēse nav pieejama." : ""}`
        : `Sniega prognoze šai stundai rāda 0 cm. Mitrums vēl nav novērtēts.${result.models.frost.status === "unavailable" ? " Augsnes termiskā stāvokļa aplēse nav pieejama." : ""}`
      : "Izvēlētajā laikā nevienā modelī ierobežojums nav konstatēts.";
    resultReasons.append(paragraph);
  }
  const time = selectedArchive?.reconstructed ? `Diena ${selectedArchive.date} · `
    : result.forecast_hour_utc ? `Stunda ${KiriSnow.timeLabel(result.forecast_hour_utc)} · ` : "Šai stundai nav prognozes · ";
  const frostMeta = result.models.frost.value !== null
    ? ` · Augsne ${result.models.frost.observed_date} · Tuvākā stacija ${result.models.frost.nearest_station_km.toLocaleString("lv-LV", { maximumFractionDigits: 1 })} km`
    : "";
  if (selectedArchive?.riskTimeline) {
    resultMeta.textContent = `V4 sasaluma pārrēķins · ${KiriSnow.timeLabel(selectedArchive.captured_at_utc)} · ${selectedArchive.snowMissing ? "Sniega prognoze nav saglabāta. Pelēks statuss nozīmē nepilnīgu kopējā riska novērtējumu." : "Tobrīd pieejamā sniega prognoze."}`;
  } else if (selectedArchive?.reconstructed) {
    resultMeta.textContent = selectedArchive.thermalOnly
      ? `${time}Sasaluma modeļa vēsturisks pārrēķins plkst. 12.00 Rīgā no tā laika stundu novērojumiem. Kopējā riska prognozes arhīva nav.`
      : `${time}Sniega prognozes arhīva nav; šis ir no 15 cm temperatūras atjaunots skats${frostMeta}.`;
  } else {
    const age = Math.max(0, (now - Date.parse(forecast.source_updated_at_utc || forecast.downloaded_at_utc)) / 3600000);
    resultMeta.textContent = `${time}Prognozes vecums ${age.toLocaleString("lv-LV", { maximumFractionDigits: 1 })} h · Sniega punkts ${(match[1] / 1000).toLocaleString("lv-LV", { maximumFractionDigits: 1 })} km attālumā${frostMeta}.`;
  }
  for (const [model, element] of Object.entries(modelStatuses)) {
    if (model === "moisture" && viewMode === "why" && activeModel === "moisture") continue;
    const item = result.models[model];
    element.textContent = item.data_time_utc
      ? `${item.label} · ${KiriSnow.timeLabel(item.data_time_utc)}` : item.label;
  }
  whyCellButton.hidden = viewMode !== "risk";
  frostHistoryPanel.hidden = viewMode !== "why" || activeModel !== "frost" || !toggleSoil.checked;
  renderThermalCell();
  if (!frostHistoryPanel.hidden) renderFrostHistory();
}

function withFrostModel(snowResult, cellId, now) {
  if (selectedArchive && !thermalLatest) return KiriRisk.withFrost(snowResult, frostObservation(cellId), now);
  return KiriRisk.withThermal(snowResult, KiriFrost.cell(thermalLatest, cellId, now), KiriFrost.labels, now);
}

function renderThermalCell() {
  const sequence = ++thermalRenderSequence;
  thermalCell.hidden = !selectedCellFeature || viewMode !== "why" || activeModel !== "frost" || toggleSoil.checked;
  if (thermalCell.hidden) return;
  const data = thermalLatest;
  const assessment = KiriFrost.cell(data, selectedCellFeature.properties.grid_id, evaluationNow());
  thermalCell.replaceChildren();
  const title = document.createElement("strong");
  title.textContent = KiriFrost.labels[assessment.category];
  const reason = document.createElement("p");
  reason.textContent = KiriFrost.reasons[assessment.category];
  const soilState = document.createElement("p");
  soilState.textContent = `Neatkarīgais sasaluma stāvoklis · ${KiriFrost.labels[assessment.independent]}`;
  thermalCell.append(title, reason, soilState);
  if (!data) return;
  const stamp = document.createElement("p");
  stamp.textContent = `${data.reconstructed ? "Vēsturisks pārrēķins · " : ""}Novērojumi līdz ${KiriSnow.timeLabel(data.data_time_utc)} · aprēķināts ${KiriSnow.timeLabel(data.generated_at_utc)}`;
  thermalCell.append(stamp);
  const detail = document.createElement("div");
  thermalCell.append(detail);
  if (!data.metrics_sha256 || assessment.index === undefined) {
    detail.textContent = "Šajā arhīva ierakstā ir saglabātas klasifikācijas kategorijas.";
    return;
  }
  detail.textContent = "Ielādē šūnas aprēķinus…";
  KiriFrost.metrics(data.metrics_root || `${DATA_ROOT}/thermal`, data).then(view => {
    if (sequence !== thermalRenderSequence) return;
    detail.replaceChildren();
    KiriFrost.metricDetails(detail, data, view, assessment.index);
  }).catch(error => {
    if (sequence === thermalRenderSequence) detail.textContent = `Aprēķini nav pieejami. ${error.message}`;
  });
}

function renderFrostHistory() {
  if (!selectedMunicipality || !selectedCellFeature) return;
  const cellId = String(selectedCellFeature.properties.grid_id);
  const code = String(selectedMunicipality.properties.municipality_code);
  const sequence = snowSequence;
  frostChartMeta.textContent = "Ielādē šūnas vēsturi…";
  loadFrostHistory(code).then((history) => {
    if (sequence !== snowSequence || viewMode !== "why" || activeModel !== "frost") return;
    const allValues = history.cells[cellId];
    if (!allValues || allValues.length !== history.dates.length) throw new Error("Šūnas vēsture nav pieejama");
    const end = selectedArchive
      ? history.dates.findLastIndex((day) => day <= selectedArchive.frost_observed_date) + 1
      : history.dates.length;
    if (!end) throw new Error("Šajā dienā sasaluma vēsture vēl nav pieejama");
    const values = allValues.slice(0, end);
    const min = Math.min(0, ...values) / 1000;
    const max = Math.max(0, ...values) / 1000;
    const span = Math.max(1, max - min);
    const x = (index) => 24 + index * 266 / Math.max(1, values.length - 1);
    const y = (value) => 98 - ((value / 1000 - min) / span) * 82;
    const ns = "http://www.w3.org/2000/svg";
    const line = document.createElementNS(ns, "polyline");
    line.setAttribute("points", values.map((value, index) => `${x(index).toFixed(1)},${y(value).toFixed(1)}`).join(" "));
    line.setAttribute("fill", "none");
    line.setAttribute("stroke", "#296681");
    line.setAttribute("stroke-width", "2.2");
    const zero = document.createElementNS(ns, "line");
    zero.setAttribute("x1", "24"); zero.setAttribute("x2", "290");
    zero.setAttribute("y1", String(y(0))); zero.setAttribute("y2", String(y(0)));
    zero.setAttribute("stroke", "#b35858"); zero.setAttribute("stroke-dasharray", "4 4");
    const last = document.createElementNS(ns, "circle");
    last.setAttribute("cx", String(x(values.length - 1)));
    last.setAttribute("cy", String(y(values.at(-1))));
    last.setAttribute("r", "4"); last.setAttribute("fill", "#173f57");
    const label = (content, xPos, yPos) => {
      const element = document.createElementNS(ns, "text");
      element.textContent = content;
      element.setAttribute("x", String(xPos)); element.setAttribute("y", String(yPos));
      element.setAttribute("fill", "#53665b"); element.setAttribute("font-size", "10");
      return element;
    };
    const [month, day] = history.dates[end - 1].slice(5).split("-");
    frostChart.replaceChildren(zero, line, last,
      label(`${temperatureLabel(max)}°`, 1, 16), label(`${temperatureLabel(min)}°`, 1, 100),
      label("1.09.", 24, 120), label(`${Number(day)}.${Number(month)}.`, 252, 120));
    const fewer = history.station_counts.slice(0, end).filter((count) => count < 6).length;
    frostChartMeta.textContent = `${end} dienas · pēdējais novērtējums ${temperatureLabel(values.at(-1) / 1000)} °C` +
      (fewer ? ` · ${fewer} dienās izmantotas 5 stacijas` : "");
  }).catch((error) => {
    if (sequence === snowSequence) frostChartMeta.textContent = error.message;
  });
}

function loadSnowData() {
  if (snowDataPromise && Date.now() - snowDataLoadedAt > 10 * 60 * 1000) {
    snowDataPromise = undefined;
    snowPointCache.clear();
  }
  if (!snowDataPromise) {
    snowDataLoadedAt = Date.now();
    snowDataPromise = Promise.all([
      fetch(`${DATA_ROOT}/snow/forecast.json`, { cache: "no-store" }).then((response) => {
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        return response.json();
      }),
      fetch(`${DATA_ROOT}/snow/config.json`).then((response) => {
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        return response.json();
      }),
    ]).then(([forecast, config]) => ({ forecast, config })).catch((error) => {
      snowDataPromise = undefined;
      throw error;
    });
  }
  return snowDataPromise;
}

const temperatureNumber = new Intl.NumberFormat("lv-LV", { maximumFractionDigits: 2 });
function temperatureLabel(value) {
  return temperatureNumber.format(value);
}

function frostObservation(cellId) {
  const index = frostCellIndex?.get(Number(cellId));
  if (index === undefined || !frostLatest) return null;
  return {
    value_milli: frostLatest.values_milli[index],
    nearest_station_km: frostLatest.nearest_station_km[index],
    date: frostLatest.date,
    data_time_utc: frostLatest.data_time_utc,
    stale_after_hours: frostLatest.stale_after_hours,
  };
}

function showFrostStations(stations) {
  if (frostStationLayer) map.removeLayer(frostStationLayer);
  frostStationLayer = L.layerGroup();
  frostStations.replaceChildren();
  for (const station of stations) {
    const marker = L.marker([station.lat, station.lon], {
      icon: L.divIcon({ className: "", html: `<span class="frost-station-label">${temperatureLabel(station.value_c)} °C</span>`,
        iconSize: [74, 22], iconAnchor: [37, 11] }),
    });
    const popup = document.createElement("div");
    popup.textContent = `${station.name} · ${temperatureLabel(station.value_c)} °C · ${frostLatest.date}`;
    marker.bindPopup(popup);
    marker.addTo(frostStationLayer);
    const row = document.createElement("div");
    const name = document.createElement("span");
    name.textContent = station.name;
    const value = document.createElement("b");
    value.textContent = `${temperatureLabel(station.value_c)} °C`;
    row.append(name, value);
    frostStations.append(row);
  }
  if (viewMode === "why" && activeModel === "frost") frostStationLayer.addTo(map);
}

function applyFrostData(latest, stations) {
  if (latest.cell_ids.length !== latest.cell_count || latest.values_milli.length !== latest.cell_count ||
      latest.date !== stations.date || stations.stations.length !== 6) {
    throw new Error("Nesaderīgi sasaluma dati");
  }
  frostLatest = latest;
  frostCellIndex = new Map(latest.cell_ids.map((id, index) => [id, index]));
  const errorText = Number.isFinite(latest.loo_rmse_c)
    ? ` · pārbaudes kļūda ${latest.loo_rmse_c.toLocaleString("lv-LV")} °C` : "";
  frostDate.textContent = `${selectedArchive?.reconstructed ? "Šai dienai izmantotais" : selectedArchive ? "Izvēlētajā dienā pieejamais" : "Pēdējais pilnais"} mērījums: ${latest.date} · ${latest.station_count} stacijas${errorText}`;
  showFrostStations(stations.stations);
}

function loadFrostData() {
  if (frostDataPromise && Date.now() - frostDataLoadedAt > 10 * 60 * 1000) {
    frostDataPromise = undefined;
    frostHistoryCache.clear();
  }
  if (!frostDataPromise) {
    frostDataLoadedAt = Date.now();
    frostDataPromise = Promise.all(["latest", "stations"].map((name) =>
      fetch(`${DATA_ROOT}/frost/${name}.json`).then((response) => {
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        return response.json();
      }))).then(([latest, stations]) => ({ latest, stations })).catch((error) => {
      frostDataPromise = undefined;
      throw error;
    });
  }
  return frostDataPromise;
}

function loadFrostHistory(code) {
  if (!frostHistoryCache.has(code)) {
    frostHistoryCache.set(code, fetch(`${DATA_ROOT}/frost/history/${code}.json`).then((response) => {
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      return response.json();
    }).catch((error) => {
      frostHistoryCache.delete(code);
      throw error;
    }));
  }
  return frostHistoryCache.get(code);
}

function loadSnowPoints(code, forecast) {
  const path = `${forecast.layout_root || ""}/cell_points/${code}.json`.replace(/^\//, "");
  if (!snowPointCache.has(path)) {
    snowPointCache.set(path, fetch(`${DATA_ROOT}/snow/${path}`).then((response) => {
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      return response.json();
    }).catch((error) => {
      snowPointCache.delete(path);
      throw error;
    }));
  }
  return snowPointCache.get(path);
}

function loadGrid(code) {
  if (gridCache.has(code)) {
    const cached = gridCache.get(code);
    gridCache.delete(code);
    gridCache.set(code, cached);
    return cached;
  }
  if (!gridCache.has(code)) {
    gridCache.set(code, fetch(`${DATA_ROOT}/grid_static/${code}.geojson`).then((response) => {
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      return response.json();
    }).then((data) => {
      const municipality = municipalityByCode.get(code);
      if (!municipality) throw new Error(`Nav pašvaldības datu: ${code}`);
      for (const cell of data.features) {
        cell.properties.municipality_code = code;
        cell.properties.municipality_name = municipality.properties.municipality_name;
      }
      return data;
    }).catch((error) => {
      gridCache.delete(code);
      throw error;
    }));
  }
  return gridCache.get(code);
}

function intersectsView(feature, bounds) {
  const box = featureBounds(feature);
  return box.maxLng >= bounds.getWest() && box.minLng <= bounds.getEast() &&
    box.maxLat >= bounds.getSouth() && box.minLat <= bounds.getNorth();
}

function projectedGridPolygons(feature) {
  let polygons = projectedGridCache.get(feature);
  if (polygons) return polygons;
  const raw = feature.geometry.type === "MultiPolygon"
    ? feature.geometry.coordinates : [feature.geometry.coordinates];
  polygons = raw.map((rings) => rings.map((ring) => ring.map(([lng, lat]) => {
    const point = map.project([lat, lng], 0);
    return [point.x, point.y];
  })));
  projectedGridCache.set(feature, polygons);
  return polygons;
}

function gridShader(gl, type, source) {
  const shader = gl.createShader(type);
  gl.shaderSource(shader, source);
  gl.compileShader(shader);
  if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
    const message = gl.getShaderInfoLog(shader);
    gl.deleteShader(shader);
    throw new Error(message);
  }
  return shader;
}

const GridCanvasLayer = L.Layer.extend({
  initialize(features) {
    this.features = features;
    this.frame = 0;
  },
  onAdd(currentMap) {
    this.map = currentMap;
    this.canvas = L.DomUtil.create("canvas", "grid-canvas", currentMap.getPane("overlayPane"));
    try {
      this.gl = this.canvas.getContext("webgl", { alpha: true, antialias: false });
      if (!this.gl) throw new Error("WebGL nav pieejams");
      const gl = this.gl;
      const vertex = gridShader(gl, gl.VERTEX_SHADER, `
        attribute vec2 a_position;
        uniform vec4 u_view;
        void main() {
          vec2 normalized = (a_position - u_view.xy) / (u_view.zw - u_view.xy);
          gl_Position = vec4(normalized.x * 2.0 - 1.0, 1.0 - normalized.y * 2.0, 0.0, 1.0);
        }
      `);
      const fragment = gridShader(gl, gl.FRAGMENT_SHADER, `
        precision mediump float;
        void main() { gl_FragColor = vec4(0.20, 0.42, 0.29, 0.70); }
      `);
      this.program = gl.createProgram();
      gl.attachShader(this.program, vertex);
      gl.attachShader(this.program, fragment);
      gl.linkProgram(this.program);
      gl.deleteShader(vertex);
      gl.deleteShader(fragment);
      if (!gl.getProgramParameter(this.program, gl.LINK_STATUS)) {
        throw new Error(gl.getProgramInfoLog(this.program));
      }
      this.positionLocation = gl.getAttribLocation(this.program, "a_position");
      this.viewLocation = gl.getUniformLocation(this.program, "u_view");
      this.buffer = gl.createBuffer();
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
      this.uploadFeatures();
      this.canvas.dataset.renderMode = "webgl";
    } catch (error) {
      this.gl = undefined;
      this.canvas.remove();
      this.canvas = L.DomUtil.create("canvas", "grid-canvas", currentMap.getPane("overlayPane"));
      this.canvas.dataset.renderMode = "canvas";
      console.warn("Režģim lieto 2D canvas rezervi.", error);
    }
    currentMap.on("moveend zoomend resize", this.redraw, this);
    if (this.gl) currentMap.on("move", this.redraw, this);
    this.redraw();
  },
  onRemove(currentMap) {
    currentMap.off("moveend zoomend resize", this.redraw, this);
    currentMap.off("move", this.redraw, this);
    if (this.frame) cancelAnimationFrame(this.frame);
    this.frame = 0;
    if (this.gl) {
      this.gl.deleteBuffer(this.buffer);
      this.gl.deleteProgram(this.program);
    }
    this.canvas.remove();
    this.canvas = undefined;
    this.map = undefined;
  },
  setFeatures(features) {
    this.features = features;
    if (this.gl) this.uploadFeatures();
    this.redraw();
  },
  uploadFeatures() {
    const started = performance.now();
    const positions = [];
    for (const feature of this.features) {
      for (const polygon of projectedGridPolygons(feature)) {
        for (const ring of polygon) {
          for (let i = 1; i < ring.length; i++) {
            positions.push(ring[i - 1][0], ring[i - 1][1], ring[i][0], ring[i][1]);
          }
          if (ring.length > 1 && (ring.at(-1)[0] !== ring[0][0] || ring.at(-1)[1] !== ring[0][1])) {
            positions.push(ring.at(-1)[0], ring.at(-1)[1], ring[0][0], ring[0][1]);
          }
        }
      }
    }
    this.vertexCount = positions.length / 2;
    this.gl.bindBuffer(this.gl.ARRAY_BUFFER, this.buffer);
    this.gl.bufferData(this.gl.ARRAY_BUFFER, new Float32Array(positions), this.gl.STATIC_DRAW);
    this.canvas.dataset.uploadMs = (performance.now() - started).toFixed(1);
    this.canvas.dataset.featureCount = String(this.features.length);
  },
  redraw() {
    if (this.frame) return;
    this.frame = requestAnimationFrame(() => {
      this.frame = 0;
      this.draw();
    });
  },
  draw() {
    if (!this.map || !this.canvas) return;
    const started = performance.now();
    const size = this.map.getSize();
    const padding = Math.ceil(Math.max(size.x, size.y) * 0.2);
    const width = size.x + 2 * padding;
    const height = size.y + 2 * padding;
    const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
    if (this.canvas.width !== Math.ceil(width * dpr) ||
        this.canvas.height !== Math.ceil(height * dpr)) {
      this.canvas.width = Math.ceil(width * dpr);
      this.canvas.height = Math.ceil(height * dpr);
      this.canvas.style.width = `${width}px`;
      this.canvas.style.height = `${height}px`;
    }
    L.DomUtil.setPosition(this.canvas, this.map.containerPointToLayerPoint([-padding, -padding]));
    if (this.gl) {
      const gl = this.gl;
      const scale = 2 ** this.map.getZoom();
      const origin = this.map.getPixelBounds().min;
      gl.viewport(0, 0, this.canvas.width, this.canvas.height);
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.useProgram(this.program);
      gl.uniform4f(this.viewLocation,
        (origin.x - padding) / scale, (origin.y - padding) / scale,
        (origin.x + size.x + padding) / scale, (origin.y + size.y + padding) / scale);
      gl.bindBuffer(gl.ARRAY_BUFFER, this.buffer);
      gl.enableVertexAttribArray(this.positionLocation);
      gl.vertexAttribPointer(this.positionLocation, 2, gl.FLOAT, false, 0, 0);
      gl.drawArrays(gl.LINES, 0, this.vertexCount);
      this.canvas.dataset.renderMs = (performance.now() - started).toFixed(1);
      return;
    }
    const context = this.canvas.getContext("2d", { alpha: true });
    context.setTransform(dpr, 0, 0, dpr, 0, 0);
    context.clearRect(0, 0, width, height);
    context.beginPath();
    const scale = 2 ** this.map.getZoom();
    const origin = this.map.getPixelBounds().min;
    for (const feature of this.features) {
      for (const polygon of projectedGridPolygons(feature)) {
        for (const ring of polygon) {
          if (!ring.length) continue;
          context.moveTo(ring[0][0] * scale - origin.x + padding,
            ring[0][1] * scale - origin.y + padding);
          for (let i = 1; i < ring.length; i++) {
            context.lineTo(ring[i][0] * scale - origin.x + padding,
              ring[i][1] * scale - origin.y + padding);
          }
          context.closePath();
        }
      }
    }
    context.strokeStyle = "rgba(52,107,74,.7)";
    context.lineWidth = 0.55;
    context.stroke();
    this.canvas.dataset.renderMs = (performance.now() - started).toFixed(1);
    this.canvas.dataset.featureCount = String(this.features.length);
  },
});

async function refreshVisibleGrid() {
  const started = performance.now();
  const sequence = ++loadSequence;
  const showGrid = map.getZoom() >= GRID_ZOOM;
  backButton.hidden = !showGrid && !selectedCellFeature;
  if (!showGrid) {
    if (gridLayer) map.removeLayer(gridLayer);
    gridLayer = undefined;
    gridIndex = undefined;
    gridCoverage = undefined;
    clearHover();
    return;
  }
  if (!municipalityFeatures) return;
  const view = map.getBounds();
  if (gridLayer && gridCoverage?.contains(view)) return;
  const viewport = view.pad(0.25);
  const visibleMunicipalities = municipalityFeatures.filter((feature) => intersectsView(feature, viewport));
  const visibleCodes = new Set(visibleMunicipalities.map((feature) =>
    String(feature.properties.municipality_code)));
  try {
    const datasets = await Promise.all(visibleMunicipalities.map((feature) =>
      loadGrid(String(feature.properties.municipality_code))));
    if (sequence !== loadSequence || map.getZoom() < GRID_ZOOM) return;
    const features = datasets.flatMap((data) => data.features.filter((cell) => intersectsView(cell, viewport)));
    clearHover();
    gridIndex = createSpatialIndex(features, 0.02, 0.01);
    if (gridLayer) gridLayer.setFeatures(features);
    else gridLayer = new GridCanvasLayer(features).addTo(map);
    gridCoverage = viewport;
    while (gridCache.size > Math.max(16, visibleCodes.size)) {
      const oldestUnused = [...gridCache.keys()].find((code) => !visibleCodes.has(code));
      if (!oldestUnused) break;
      gridCache.delete(oldestUnused);
    }
    gridLayer.canvas.dataset.refreshMs = (performance.now() - started).toFixed(1);
    if (status.textContent.startsWith("Režģa datus")) showStatus("");
  } catch (error) {
    if (sequence !== loadSequence) return;
    showStatus(`Režģa datus neizdevās ielādēt: ${error.message}`);
  }
}

map.on("click", (event) => {
  if (map.getZoom() < GRID_ZOOM) return;
  const cell = gridIndex?.find(event.latlng);
  if (cell) selectCell(cell);
});

map.on("moveend", refreshVisibleGrid);

backButton.addEventListener("click", () => {
  clearSelection();
  map.fitBounds(municipalityLayer.getBounds(), { padding: [24, 24], maxZoom: 7, animate: false });
});

const SparseTileLayer = L.TileLayer.extend({
  initialize(url, options) {
    this.available = options.available;
    L.TileLayer.prototype.initialize.call(this, url, options);
  },
  getTileUrl(coords) {
    if (!this.available.has(`${coords.z}/${coords.x}/${coords.y}`)) {
      return `${DATA_ROOT}/tiles/blank.png`;
    }
    return L.TileLayer.prototype.getTileUrl.call(this, coords);
  },
});

async function loadRasterLayers() {
  try {
    const response = await fetch(`${DATA_ROOT}/tiles/manifest.json`);
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const manifest = await response.json();
    const options = { minZoom: manifest.min_zoom, maxNativeZoom: manifest.max_native_zoom, maxZoom: 14, updateWhenZooming: false };
    croplandLayer = new SparseTileLayer(`${DATA_ROOT}/tiles/cropland/{z}/{x}/{y}.png`, {
      ...options, available: new Set(manifest.layers.cropland), zIndex: 220,
    });
    grasslandLayer = new SparseTileLayer(`${DATA_ROOT}/tiles/grassland/{z}/{x}/{y}.png`, {
      ...options, available: new Set(manifest.layers.grassland), zIndex: 230,
    });
    toggleLandcover.disabled = false;
    if (viewMode === "why" && toggleLandcover.checked) {
      croplandLayer.addTo(map);
      grasslandLayer.addTo(map);
    }
  } catch (error) {
    showStatus(`Rastru flīzes nav pieejamas: ${error.message}`);
  }
}

toggleLandcover.addEventListener("change", () => {
  if (toggleLandcover.checked) {
    croplandLayer.addTo(map);
    grasslandLayer.addTo(map);
  } else {
    map.removeLayer(croplandLayer);
    map.removeLayer(grasslandLayer);
  }
});

async function loadWaterLayer() {
  try {
    const response = await fetch(`${DATA_ROOT}/tiles/water_manifest.json`);
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const manifest = await response.json();
    waterLayer = new SparseTileLayer(`${DATA_ROOT}/tiles/water/{z}/{x}/{y}.png?v=lv-clip-1`, {
      minZoom: manifest.min_zoom,
      maxNativeZoom: manifest.max_native_zoom,
      maxZoom: 14,
      updateWhenZooming: false,
      available: new Set(manifest.tiles),
      zIndex: 240,
      attribution: "Ūdeņu dati © OpenStreetMap contributors",
    });
    toggleWater.disabled = false;
    if (viewMode === "why" && toggleWater.checked) waterLayer.addTo(map);
  } catch (error) {
    showStatus(`Ūdeņu flīzes nav pieejamas: ${error.message}`);
  }
}

toggleWater.addEventListener("change", () => {
  if (!waterLayer) return;
  if (toggleWater.checked) waterLayer.addTo(map);
  else map.removeLayer(waterLayer);
});

function loadSnowGeometry(forecast) {
  const path = forecast.layout_root ? `${forecast.layout_root}/cell_geometry.json` : "cell_geometry.json";
  if (!snowGeometryCache.has(path)) {
    snowGeometryCache.set(path, fetch(`${DATA_ROOT}/snow/${path}`).then((response) => {
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      return response.json();
    }).then((data) => {
      if (data.crs !== "EPSG:3857" || !Array.isArray(data.cells) || !data.cells.length) {
        throw new Error("Nesaderīga sniega šūnu ģeometrija");
      }
      return data;
    }).catch((error) => {
      snowGeometryCache.delete(path);
      throw error;
    }));
  }
  return snowGeometryCache.get(path);
}

function updateSnowTimeLabel() {
  if (!snowForecast || snowHourIndex === undefined) return;
  if (selectedArchive?.riskTimeline) {
    riskTimeLabel.textContent = `Riska laiks: ${KiriSnow.timeLabel(selectedArchive.captured_at_utc)}`;
    snowTimeLabel.textContent = selectedArchive.snowMissing ? "Sniega prognozes arhīva nav" : riskTimeLabel.textContent;
    snowTimeExtent.textContent = `Sasaluma modelis V4 · novērojumi līdz ${KiriSnow.timeLabel(thermalLatest.data_time_utc)}`;
    return;
  }
  if (selectedArchive?.reconstructed) {
    snowTimeLabel.textContent = "Sniega prognozes arhīva nav";
    snowTimeExtent.textContent = selectedArchive.thermalOnly
      ? "Pieejams sasaluma modeļa pārrēķins no stundu novērojumiem"
      : `Pieejams ${selectedArchive.frost_observed_date} sasaluma mērījums`;
    riskTimeLabel.textContent = `Atjaunots skats: ${selectedArchive.date} · ${selectedArchive.thermalOnly ? "sasaluma modelis plkst. 12.00 Rīgā" : "sasaluma dienas vērtība"}`;
    return;
  }
  const sourceAge = (evaluationNow() - Date.parse(snowForecast.source_updated_at_utc || snowForecast.downloaded_at_utc)) / 3600000;
  const age = Number.isFinite(sourceAge)
    ? ` · Prognozes vecums ${Math.max(0, sourceAge).toLocaleString("lv-LV", { maximumFractionDigits: 1 })} h`
    : "";
  const lastHourEnd = new Date(Date.parse(snowForecast.last_hour_utc) + 3600000).toISOString();
  snowTimeExtent.textContent = selectedArchive
    ? `${selectedArchive.operational ? "Operatīvais arhīvs" : "Dienas arhīvs"} · prognozes versija ${KiriSnow.timeLabel(selectedArchive.snow_version_time_utc)} · augsne ${selectedArchive.frost_observed_date}${age}`
    : `Prognoze līdz ${KiriSnow.timeLabel(lastHourEnd)}${age}`;
  if (snowHourIndex < 0) {
    snowTimeLabel.textContent = "Nav datu šai stundai";
    riskTimeLabel.textContent = `${selectedArchive ? "Arhīvs · " : ""}Nav datu šai stundai${age}`;
    return;
  }
  const offset = snowHourIndex - snowFirstIndex;
  const label = KiriSnow.timeLabel(snowForecast.hours[snowHourIndex]).replace(/:(\d{2})$/, ".$1");
  snowTimeLabel.textContent = selectedArchive ? `Arhīvs · ${label}` : `${label} (+${offset} h)`;
  riskTimeLabel.textContent = `${selectedArchive ? selectedArchive.operational ? "Operatīvais arhīvs" : "Dienas arhīvs" : "Izvēlētais laiks"}: ${label}`;
}

function layerMode() {
  return viewMode === "risk" ? "risk" : activeModel === "snow" ? "snow"
    : activeModel === "frost" ? toggleSoil.checked && frostLatest ? "frost" : "thermal" : null;
}

function layerOptions(mode, cells, forecast, config) {
  const options = { mode, forecast, config };
  if (mode === "snow") return options;
  if (mode === "risk" && selectedArchive?.operational && operationalRiskBins?.length === cells.length) {
    options.cellBins = operationalRiskBins;
    return options;
  }
  const bins = new Uint8Array(cells.length);
  if (mode === "thermal") {
    options.cellBins = KiriFrost.fresh(thermalLatest, evaluationNow()) ? thermalLatest.categories : bins.fill(KiriFrost.unknown);
    return options;
  }
  if (mode === "frost") {
    for (let i = 0; i < cells.length; i++) {
      const index = frostCellIndex?.get(cells[i][0]);
      bins[i] = index === undefined ? 0 : KiriRisk.frostColorBin(frostLatest.values_milli[index]);
    }
  } else {
    const now = evaluationNow();
    const snowResults = forecast.points.map((point) =>
      KiriRisk.evaluatePoint(point[2], forecast, config, snowHourIndex, null, now));
    for (let i = 0; i < cells.length; i++) {
      const cell = cells[i];
      bins[i] = withFrostModel(snowResults[cell[1]], cell[0], now).bin;
    }
  }
  options.cellBins = bins;
  return options;
}

function showForecastLayer() {
  const desired = layerMode();
  if (!desired || !snowForecast || !snowMapLayer) {
    if (snowMapLayer && map.hasLayer(snowMapLayer)) map.removeLayer(snowMapLayer);
    return;
  }
  if (snowMapLayer.mode !== desired) {
    const cells = snowMapLayer.cells;
    if (map.hasLayer(snowMapLayer)) map.removeLayer(snowMapLayer);
    const Layer = KiriSnowMap.createLayer(cells, snowForecast.points, snowHourIndex,
      layerOptions(desired, cells, snowForecast, snowConfig));
    snowMapLayer = new Layer();
  }
  if (!map.hasLayer(snowMapLayer)) snowMapLayer.addTo(map);
}

function syncView() {
  document.querySelector(".topbar h1").textContent = "Izkliedes risks";
  viewButton.hidden = false;
  snapshotSelect.disabled = archiveEntries.length === 0;
  riskView.hidden = viewMode !== "risk";
  whyView.hidden = viewMode !== "why";
  viewButton.textContent = viewMode === "risk" ? "Kāpēc?" : "Atpakaļ uz risku";
  whyCellButton.hidden = viewMode !== "risk";
  const historyNotice = selectedArchive?.riskTimeline
    ? `V4 sasaluma pārrēķins uz ${operationStamp.format(new Date(selectedArchive.captured_at_utc))}. ${selectedArchive.snowMissing ? "Sniega prognoze nav saglabāta; sasaluma risks ir novērtēts atsevišķi." : "Pievienota tajā laikā pieejamā sniega prognoze."}`
    : selectedArchive?.reconstructed
    ? selectedArchive.thermalOnly
      ? "Sasaluma modeļa vēsturisks pārrēķins · plkst. 12.00 Rīgā. Izmantoti tikai novērojumi līdz šim laikam; iesildīšana no 1. augusta. Tā nav tolaik izdotā prognoze."
      : `Atjaunots no ${selectedArchive.frost_observed_date} 15 cm temperatūras. Sniega prognozes arhīva nav; pelēkās šūnās trūkst datu kopējam riskam.`
    : selectedArchive
      ? `Saglabāts kartes stāvoklis ${KiriSnow.timeLabel(selectedArchive.captured_at_utc)}. Rādīti tobrīd pieejamie dati.`
      : "";
  for (const notice of [riskHistoryNotice, whyHistoryNotice]) {
    notice.hidden = !historyNotice;
    notice.textContent = historyNotice;
  }
  for (const button of modelButtons) {
    button.classList.toggle("active", button.dataset.model === activeModel);
    button.setAttribute("aria-pressed", String(button.dataset.model === activeModel));
  }
  snowControls.hidden = viewMode !== "why" || activeModel !== "snow" || !snowForecast || !!selectedArchive?.reconstructed;
  const frostActive = viewMode === "why" && activeModel === "frost";
  document.body.classList.toggle("thermal-active", frostActive);
  toggleSoil.disabled = !frostLatest;
  if (!frostLatest) toggleSoil.checked = false;
  frostControls.hidden = !frostActive || toggleSoil.checked;
  soilControls.hidden = !frostActive || !toggleSoil.checked;
  const current = KiriFrost.fresh(thermalLatest, evaluationNow());
  thermalDate.textContent = thermalLatest
    ? `${thermalLatest.reconstructed ? "Vēsturisks pārrēķins · " : ""}Novērojumi līdz ${KiriSnow.timeLabel(thermalLatest.data_time_utc)}${current ? "" : " · novecojuši"}`
    : selectedArchive ? "Šim laikam termiskā klasifikācija nav saglabāta." : "Novērtējums nav pieejams.";
  if (!selectedCellFeature && frostActive) {
    modelStatuses.frost.textContent = current ? "Izvēlieties šūnu" : KiriFrost.labels[KiriFrost.unknown];
  }
  modelNotice.hidden = true;
  if (selectedArchive?.reconstructed && activeModel === "snow") {
    modelNotice.hidden = viewMode !== "why";
    modelNotice.textContent = "Šīs dienas sniega prognozes versija nav saglabāta.";
  }
  if (croplandLayer) {
    if (viewMode === "why" && toggleLandcover.checked) {
      croplandLayer.addTo(map); grasslandLayer.addTo(map);
    } else {
      map.removeLayer(croplandLayer); map.removeLayer(grasslandLayer);
    }
  }
  if (waterLayer) {
    if (viewMode === "why" && toggleWater.checked) waterLayer.addTo(map);
    else map.removeLayer(waterLayer);
  }
  if (frostStationLayer) {
    if (frostActive && toggleSoil.checked) frostStationLayer.addTo(map);
    else map.removeLayer(frostStationLayer);
  }
  frostHistoryPanel.hidden = !frostActive || !toggleSoil.checked || !selectedCellFeature;
  renderThermalCell();
  if (!frostHistoryPanel.hidden) renderFrostHistory();
  showForecastLayer();
  const moistureAvailable = !selectedArchive || selectedArchive.operational;
  moisture.activate(viewMode === "why" && activeModel === "moisture" && moistureAvailable);
  ifs.activate(viewMode === "why" && activeModel === "moisture" && moistureAvailable);
  precipitation.activate(viewMode === "why" && activeModel === "moisture" && moistureAvailable);
}

function advanceExistingSnowHour() {
  if (!snowForecast) return false;
  const nowHour = new Date(Math.floor(Date.now() / 3600000) * 3600000).toISOString().slice(0, 19) + "Z";
  snowFirstIndex = snowForecast.hours.indexOf(nowHour);
  snowHourIndex = snowFirstIndex;
  snowTimeSlider.max = String(snowFirstIndex < 0 ? 0 : Math.min(59, snowForecast.hours.length - snowFirstIndex - 1));
  snowTimeSlider.value = "0";
  snowTimeSlider.disabled = snowFirstIndex < 0;
  if (snowMapLayer?.options?.cellBins) {
    snowMapLayer.options = layerOptions(snowMapLayer.mode, snowMapLayer.cells, snowForecast, snowConfig);
    if (snowMapLayer.fallback) snowMapLayer.fallback.options = snowMapLayer.options;
  }
  snowMapLayer?.setHour(snowHourIndex);
  updateSnowTimeLabel();
  renderSelectedCell();
  return true;
}

async function loadSnowMap(snapshot) {
  const sequence = ++mapDataSequence;
  const wasArchive = !!selectedArchive;
  const previouslySelected = snowForecast?.hours[snowHourIndex];
  let forecast;
  let config;
  let frostData;
  let thermal;
  if (snapshot) {
    ({ forecast, config } = snapshot);
    frostData = snapshot.frost ? { latest: snapshot.frost, stations: snapshot.stations } : null;
    thermal = snapshot.thermal;
  } else {
    [{ forecast, config }, frostData, thermal] = await Promise.all([
      loadSnowData(), loadFrostData().catch((error) => {
        frostDate.textContent = `Sasaluma dati nav pieejami: ${error.message}`;
        return null;
      }),
      fetch(`${DATA_ROOT}/thermal/latest.json`, { cache: "no-cache" })
        .then(response => response.ok ? response.json() : null).catch(() => null),
    ]);
  }
  const geometry = await loadSnowGeometry(forecast);
  if (sequence !== mapDataSequence) return;
  if (geometry.cells.length !== forecast.audit.cell_count ||
      geometry.point_layout_hash !== forecast.point_layout_hash) {
    throw new Error("Nesakrīt sniega šūnu un prognozes datu skaits");
  }
  if (frostData && frostData.latest.geometry_layout_hash !== geometry.point_layout_hash) {
    throw new Error("Sasaluma un sniega režģa versijas nesakrīt");
  }
  if (snapshot?.entry.operational) {
    await Promise.all([
      ifs.setArchive({ forecast: snapshot.ifsForecast, grid: snapshot.ifsGrid,
        capturedAt: snapshot.entry.captured_at_utc }),
      precipitation.setArchive({ forecast: snapshot.precipitationForecast, geometry,
        capturedAt: snapshot.entry.captured_at_utc }),
      moisture.setArchive({ index: snapshot.hsafIndex, current: snapshot.hsafCurrent,
        capturedAt: snapshot.entry.captured_at_utc }),
    ]);
  } else if (selectedArchive?.operational) {
    await Promise.all([ifs.setArchive(null), precipitation.setArchive(null), moisture.setArchive(null)]);
  }
  if (sequence !== mapDataSequence) return;
  selectedArchive = snapshot?.entry;
  if (selectedArchive?.thermalOnly) {
    viewMode = "why";
    activeModel = "frost";
    toggleSoil.checked = false;
  }
  operationalRiskBins = snapshot?.riskBins;
  try {
    thermalLatest = KiriFrost.decode(thermal, geometry);
  } catch {
    thermalLatest = null;
  }
  if (frostData) applyFrostData(frostData.latest, frostData.stations);
  else {
    frostLatest = undefined;
    frostCellIndex = undefined;
    if (frostStationLayer) map.removeLayer(frostStationLayer);
  }
  const cells = geometry.cells;
  snowForecast = forecast;
  snowConfig = config;
  let first;
  let last;
  if (snapshot?.entry.riskTimeline) {
    const target = new Date(Math.floor(Date.parse(snapshot.entry.captured_at_utc) / 3600000) * 3600000).toISOString().replace(".000Z", "Z");
    first = forecast.hours.indexOf(target);
    if (first < 0 && snapshot.entry.snowMissing) first = 0;
    last = first;
  } else if (snapshot?.entry.operational) {
    first = forecast.hours.indexOf(snapshot.entry.forecast_hour_utc);
    last = first;
  } else if (snapshot) {
    const indices = forecast.hours.map((hour, index) => localDateHour(hour).date === snapshot.entry.date ? index : -1)
      .filter((index) => index >= 0);
    first = indices[0] ?? -1;
    last = indices.at(-1) ?? -1;
  } else {
    const nowHour = new Date(Math.floor(Date.now() / 3600000) * 3600000).toISOString().slice(0, 19) + "Z";
    first = forecast.hours.indexOf(nowHour);
    last = first < 0 ? -1 : Math.min(forecast.hours.length - 1, first + 59);
  }
  snowFirstIndex = first;
  const maxOffset = first < 0 ? 0 : last - first;
  const previousIndex = previouslySelected && wasArchive === !!snapshot
    ? forecast.hours.indexOf(previouslySelected) : -1;
  if (first < 0) snowHourIndex = -1;
  else if (previousIndex >= first && previousIndex <= last) snowHourIndex = previousIndex;
  else if (snapshot) {
    // Open a saved map at the hour it was captured. A later hour can make
    // its forecast stale even though it was valid when the map was saved.
    const targetHour = snapshot.entry.reconstructed ? 12
      : localDateHour(snapshot.entry.captured_at_utc).hour;
    snowHourIndex = Array.from({ length: last - first + 1 }, (_, offset) => first + offset)
      .reduce((best, index) => Math.abs(localDateHour(forecast.hours[index]).hour - targetHour) <
        Math.abs(localDateHour(forecast.hours[best]).hour - targetHour) ? index : best, first);
  } else snowHourIndex = first;
  snowTimeSlider.max = String(maxOffset);
  snowTimeSlider.value = String(Math.max(0, snowHourIndex - first));
  snowTimeSlider.disabled = first < 0 || !!snapshot?.entry.operational || !!snapshot?.entry.riskTimeline;
  updateSnowTimeLabel();
  const desired = layerMode() || "snow";
  if (!snowMapLayer || snowMapLayer.cells !== cells || snowMapLayer.points !== forecast.points ||
      snowMapLayer.mode !== desired || desired !== "snow") {
    if (snowMapLayer && map.hasLayer(snowMapLayer)) map.removeLayer(snowMapLayer);
    const SnowCanvasLayer = KiriSnowMap.createLayer(cells, forecast.points, snowHourIndex,
      layerOptions(desired, cells, forecast, config));
    snowMapLayer = new SnowCanvasLayer();
  } else {
    snowMapLayer.setHour(snowHourIndex);
  }
  syncView();
  if (!selectedCellFeature) modelStatuses.snow.textContent = selectedArchive?.reconstructed
    ? "Nav saglabātas prognozes" : "Izvēlieties šūnu";
  if (!selectedCellFeature) modelStatuses.frost.textContent = KiriFrost.fresh(thermalLatest, evaluationNow())
    ? "Izvēlieties šūnu" : KiriFrost.labels[KiriFrost.unknown];
  if (selectedCellFeature && selectedCellContext?.forecast !== forecast) {
    selectCell(selectedCellFeature);
  } else {
    renderSelectedCell();
  }
}

snowTimeSlider.addEventListener("input", () => {
  if (snowFirstIndex < 0) return;
  snowHourIndex = snowFirstIndex + Number(snowTimeSlider.value);
  updateSnowTimeLabel();
  if (snowMapLayer?.mode === "risk") {
    snowMapLayer.options = layerOptions("risk", snowMapLayer.cells, snowForecast, snowConfig);
    if (snowMapLayer.fallback) snowMapLayer.fallback.options = snowMapLayer.options;
  }
  snowMapLayer?.setHour(snowHourIndex);
  renderSelectedCell();
});

async function loadArchiveIndex() {
  const [response, historyResponse, operationalResponse, thermalHistoryResponse] = await Promise.all([
    fetch(`${DATA_ROOT}/archive/index.json`, { cache: "no-store" }),
    fetch(`${DATA_ROOT}/risk_history/index.json`, { cache: "no-store" }),
    fetch(`${DATA_ROOT}/operational/index.json`, { cache: "no-store" }),
    fetch(`${DATA_ROOT}/thermal/history/index.json`, { cache: "no-store" }),
  ]);
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  const data = await response.json();
  thermalHistoryEntries = thermalHistoryResponse.ok ? (await thermalHistoryResponse.json()).entries : {};
  const latestByDay = new Map();
  if (historyResponse.ok) {
    const history = await historyResponse.json();
    for (const entry of history.entries || []) {
      latestByDay.set(entry.date, { ...entry, reconstructed: true });
    }
  }
  for (const entry of data.snapshots || []) {
    if (entry.config_path) latestByDay.set(entry.date, entry);
  }
  for (const [key, history] of Object.entries(thermalHistoryEntries)) {
    if (history.daily_model && !latestByDay.has(key)) latestByDay.set(key, {
      date: key, captured_at_utc: history.reference_time_utc,
      reconstructed: true, thermalOnly: true,
    });
  }
  const operational = operationalResponse.ok ? await operationalResponse.json() : { snapshots: [] };
  archiveEntries = [...(operational.snapshots || []).map((entry) => ({
    ...entry, operational: true, optionValue: `operational:${entry.id}`,
  })), ...[...latestByDay.values()].map((entry) => ({ ...entry, optionValue: entry.date,
    captured_at_utc: entry.captured_at_utc || entry.display_end_utc || `${entry.date}T12:00:00Z` }))]
    .sort((a, b) => b.captured_at_utc.localeCompare(a.captured_at_utc));
  const chosen = snapshotSelect.value;
  const dateLabel = new Intl.DateTimeFormat("lv-LV", {
    timeZone: "Europe/Riga", year: "numeric", month: "short", day: "numeric",
  });
  snapshotSelect.replaceChildren(new Option("Aktuāli", "latest"));
  for (const entry of archiveEntries) {
    const label = dateLabel.format(new Date(`${entry.date}T12:00:00Z`));
    const suffix = entry.operational ? operationStamp.format(new Date(entry.slot_local))
      : entry.thermalOnly ? "sasaluma modelis · 12.00" : entry.reconstructed ? "tikai sasalums" : "dienas arhīvs";
    snapshotSelect.add(new Option(`${label} · ${suffix}`, entry.optionValue));
  }
  snapshotSelect.value = archiveEntries.some((entry) => entry.optionValue === chosen) ? chosen : "latest";
  snapshotSelect.disabled = archiveEntries.length === 0;
}

async function loadOperationalObject(info, binary = false) {
  const response = await fetch(`${DATA_ROOT}/operational/${info.path}`);
  if (!response.ok) throw new Error(`HTTP ${response.status}: ${info.path}`);
  if (!window.DecompressionStream) throw new Error("Pārlūks neatbalsta gzip arhīvu");
  const stream = response.body.pipeThrough(new DecompressionStream("gzip"));
  const bytes = new Uint8Array(await new Response(stream).arrayBuffer());
  if (bytes.length !== info.bytes) throw new Error(`Arhīva datnes garums nesakrīt: ${info.path}`);
  const hash = [...new Uint8Array(await crypto.subtle.digest("SHA-256", bytes))]
    .map((value) => value.toString(16).padStart(2, "0")).join("");
  if (hash !== info.sha256) throw new Error(`Arhīva kontrolsumma nesakrīt: ${info.path}`);
  return binary ? bytes : JSON.parse(new TextDecoder().decode(bytes));
}

async function loadOperationalSnapshot(entry) {
  const response = await fetch(`${DATA_ROOT}/operational/${entry.manifest_path}`);
  if (!response.ok) throw new Error(`HTTP ${response.status}: ${entry.manifest_path}`);
  const manifest = await response.json();
  if (manifest.id !== entry.id || manifest.cell_count !== 64579) {
    throw new Error("Operatīvā arhīva manifestā ir nesakritība");
  }
  const [forecast, config, frost, stations, riskBins, ifsForecast, ifsGrid,
    precipitationForecast, hsafIndex, hsafCurrent, thermal, thermalMetrics] = await Promise.all([
    loadOperationalObject(manifest.objects.snow),
    loadOperationalObject(manifest.objects.snow_config),
    loadOperationalObject(manifest.objects.frost),
    loadOperationalObject(manifest.objects.stations),
    loadOperationalObject(manifest.objects.risk_bins, true),
    loadOperationalObject(manifest.objects.ifs),
    loadOperationalObject(manifest.objects.ifs_grid),
    loadOperationalObject(manifest.objects.precipitation),
    loadOperationalObject(manifest.objects.hsaf_h28),
    loadOperationalObject(manifest.objects.hsaf_current, true),
    manifest.objects.thermal ? loadOperationalObject(manifest.objects.thermal) : null,
    manifest.objects.thermal_metrics ? loadOperationalObject(manifest.objects.thermal_metrics, true) : null,
  ]);
  if (riskBins.length !== manifest.cell_count ||
      forecast.point_layout_hash !== manifest.grid_layout_hash ||
      frost.geometry_layout_hash !== manifest.grid_layout_hash) {
    throw new Error("Operatīvā arhīva režģis nesakrīt");
  }
  if (thermal && thermalMetrics) thermal.archived_metrics = thermalMetrics;
  return { entry: { ...entry, forecast_hour_utc: manifest.forecast_hour_utc,
      snow_version_time_utc: forecast.version_time_utc,
      frost_observed_date: frost.date },
    forecast, config, frost, stations, riskBins, ifsForecast, ifsGrid,
    precipitationForecast, hsafIndex, hsafCurrent, thermal };
}

async function loadDailySnapshot(entry) {
  if (entry.thermalOnly) {
    // Reuse only the layout and cell/point lookup. Contemporary weather values
    // must never appear as historical snow or soil observations.
    const snow = await loadSnowData();
    const hours = [entry.captured_at_utc];
    const forecast = { ...snow.forecast, hours, first_hour_utc: hours[0], last_hour_utc: hours[0],
      points: snow.forecast.points.map(point => [point[0], point[1], [-1]]) };
    return { entry, forecast, config: snow.config, frost: null, stations: null };
  }
  if (entry.reconstructed) {
    const [dayResponse, snow, frostData] = await Promise.all([
      fetch(`${DATA_ROOT}/risk_history/${entry.path}`), loadSnowData(), loadFrostData(),
    ]);
    if (!dayResponse.ok) throw new Error(`HTTP ${dayResponse.status}: ${entry.path}`);
    const day = await dayResponse.json();
    const reference = frostData.latest;
    if (day.date !== entry.date || day.source_hash !== entry.source_hash ||
        day.grid_layout_hash !== reference.geometry_layout_hash ||
        day.values_milli.length !== reference.cell_count || day.stations.length !== 6) {
      throw new Error("Atjaunotās dienas dati nesakrīt ar režģi");
    }
    const forecast = { ...snow.forecast,
      hours: day.hours_utc,
      first_hour_utc: day.hours_utc[0],
      last_hour_utc: day.hours_utc.at(-1),
      points: snow.forecast.points.map((point) => [point[0], point[1], Array(day.hours_utc.length).fill(-1)]),
    };
    const frost = { ...reference, date: day.observed_date, data_time_utc: day.data_time_utc,
      values_milli: day.values_milli, generated_at_utc: day.display_end_utc, loo_rmse_c: null };
    const stations = { date: day.observed_date, stations: day.stations };
    return { entry: { ...entry, captured_at_utc: day.display_end_utc,
      frost_observed_date: day.observed_date }, forecast, config: snow.config, frost, stations };
  }
  const paths = [entry.forecast_path, entry.config_path, entry.frost_path, entry.stations_path];
  const [forecast, config, frost, stations] = await Promise.all(paths.map(async (path) => {
    const response = await fetch(`${DATA_ROOT}/archive/${path}`);
    if (!response.ok) throw new Error(`HTTP ${response.status}: ${path}`);
    return response.json();
  }));
  if (forecast.source_sha256 !== entry.snow_source_sha256 ||
      forecast.point_layout_hash !== entry.point_layout_hash ||
      frost.date !== entry.frost_observed_date || stations.date !== frost.date) {
    throw new Error("Arhīva datnes nesakrīt");
  }
  return { entry, forecast, config, frost, stations };
}

snapshotSelect.addEventListener("change", async () => {
  const chosen = snapshotSelect.value;
  ++mapDataSequence;
  snapshotSelect.disabled = true;
  showStatus("Ielādē dienas arhīvu…");
  try {
    if (chosen === "latest") {
      snowDataPromise = undefined;
      frostDataPromise = undefined;
      await loadSnowMap();
    } else {
      const entry = archiveEntries.find((item) => item.optionValue === chosen);
      if (!entry) throw new Error("Dienas arhīvs nav atrasts");
      const snapshot = await (entry.operational ? loadOperationalSnapshot(entry) : loadDailySnapshot(entry));
      const history = thermalHistoryEntries[chosen];
      if (history) {
        const root = `${DATA_ROOT}/thermal/history/${history.path}`;
        const response = await fetch(`${root}/latest.json`);
        if (!response.ok) throw new Error("Termiskā modeļa vēsture nav pieejama");
        snapshot.thermal = { ...await response.json(), metrics_root: root };
      }
      await loadSnowMap(snapshot);
    }
    showStatus("");
  } catch (error) {
    console.error("Archive selection failed", error);
    snapshotSelect.value = selectedArchive?.optionValue || "latest";
    showStatus(`Dienas arhīvu neizdevās atvērt: ${error.message}`);
  } finally {
    snapshotSelect.disabled = archiveEntries.length === 0;
  }
});

viewButton.addEventListener("click", () => {
  viewMode = viewMode === "risk" ? "why" : "risk";
  if (viewMode === "why" && selectedCellContext?.result?.reasons.length) {
    activeModel = selectedCellContext.result.reasons[0].model;
  }
  syncView();
});
whyCellButton.addEventListener("click", () => {
  viewMode = "why";
  activeModel = selectedCellContext?.result?.reasons[0]?.model || "snow";
  syncView();
});
toggleSoil.addEventListener("change", () => {
  if (toggleSoil.checked) activeModel = "frost";
  syncView();
});
for (const button of modelButtons) {
  button.addEventListener("click", () => {
    activeModel = button.dataset.model;
    syncView();
  });
}

async function start() {
  try {
    const response = await fetch(`${DATA_ROOT}/municipalities.geojson`);
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const data = await response.json();
    municipalityFeatures = data.features;
    municipalityByCode = new Map(data.features.map((feature) =>
      [String(feature.properties.municipality_code), feature]));
    municipalityIndex = createSpatialIndex(data.features, 0.1, 0.1, true);
    municipalityLayer = L.geoJSON(data, { style: municipalityStyle, interactive: false });
    municipalityLayer.addTo(map);
    map.fitBounds(municipalityLayer.getBounds(), { padding: [24, 24], maxZoom: 7, animate: false });
    refreshVisibleGrid();
    showStatus("");
  } catch (error) {
    showStatus(`Kartes dati nav pieejami: ${error.message}`);
  }
}

start();
loadOperationalStatus();
loadWorkflowStatus();
setInterval(loadOperationalStatus, 10 * 60_000);
setInterval(loadWorkflowStatus, 10 * 60_000);
loadArchiveIndex().catch(() => { snapshotSelect.disabled = true; });
loadRasterLayers();
loadWaterLayer();
loadSnowMap().catch((error) => {
  riskTimeLabel.textContent = "Prognozes dati nav pieejami";
  modelStatuses.snow.textContent = "Nav datu";
  showStatus(`Prognozes dati nav pieejami: ${error.message}`);
});

let riskSnowSourcesPromise;
const riskSnowCache = new Map();
async function loadRiskTimelineSnow(at, layout) {
  try {
    if (!riskSnowSourcesPromise) riskSnowSourcesPromise = Promise.all([
      fetch(`${DATA_ROOT}/archive/index.json`).then(r => r.ok ? r.json() : { snapshots: [] }),
      fetch(`${DATA_ROOT}/forecast_history/index.json`).then(r => r.ok ? r.json() : { snapshots: [] }),
    ]).then(([daily, versions]) => [
      ...daily.snapshots.filter(e => e.config_path).map(e => ({ at: e.captured_at_utc,
        forecast: `${DATA_ROOT}/archive/${e.forecast_path}`, config: `${DATA_ROOT}/archive/${e.config_path}` })),
      ...versions.snapshots.map(e => ({ at: e.captured_at_utc,
        forecast: `${DATA_ROOT}/forecast_history/${e.forecasts.snow.path}`, compressed: true,
        config: `${DATA_ROOT}/snow/config.json` })),
    ].sort((a, b) => Date.parse(b.at) - Date.parse(a.at))).catch(error => {
      riskSnowSourcesPromise = undefined; throw error;
    });
    const sources = await riskSnowSourcesPromise;
    const hour = new Date(Math.floor(Date.parse(at) / 3600000) * 3600000).toISOString().replace(".000Z", "Z");
    for (const source of sources.filter(e => Date.parse(e.at) <= Date.parse(at) && Date.parse(at) - Date.parse(e.at) < 48 * 3600000)) {
      if (!riskSnowCache.has(source.forecast)) riskSnowCache.set(source.forecast, Promise.all([
        fetch(source.forecast).then(async response => {
          if (!response.ok) throw new Error("Sniega arhīvs nav pieejams");
          return source.compressed ? new Response(response.body.pipeThrough(new DecompressionStream("gzip"))).json() : response.json();
        }),
        fetch(source.config).then(r => { if (!r.ok) throw new Error("Sniega konfigurācija nav pieejama"); return r.json(); }),
      ]).then(([forecast, config]) => ({ forecast, config })).catch(error => {
        riskSnowCache.delete(source.forecast); throw error;
      }));
      const data = await riskSnowCache.get(source.forecast);
      const age = (Date.parse(at) - Date.parse(data.forecast.source_updated_at_utc || data.forecast.downloaded_at_utc)) / 3600000;
      if (data.forecast.point_layout_hash === layout && data.forecast.hours.includes(hour) && age >= 0 && age <= data.config.stale_after_hours) return data;
    }
  } catch (error) { console.warn("Sniega vēsture nav pieejama", error); }
  return null;
}

const riskTimeline = KiriRiskTimeline.create({
  begin() { ++mapDataSequence; ++snowSequence; },
  async openSnapshot(item, thermal, isCurrent) {
    const geometry = await loadSnowGeometry({ layout_root: `layouts/${thermal.layout}` });
    if (!isCurrent()) return;
    const at = item.reference_time_utc;
    const historicalSnow = await loadRiskTimelineSnow(at, thermal.layout);
    if (!isCurrent()) return;
    const entry = { date: localDateHour(at).date, captured_at_utc: at,
      riskTimeline: true, snowMissing: !historicalSnow };
    if (!KiriFrost.decode(thermal, geometry)) throw new Error("Modeļa kategorijas neatbilst režģim");
    const data = KiriRiskTimeline.mapData(item, thermal, geometry);
    if (historicalSnow) Object.assign(data, historicalSnow);
    await loadSnowMap({ entry, ...data });
    return historicalSnow
      ? "V4 sasaluma pārrēķins un tobrīd pieejamā sniega prognoze."
      : "V4 sasaluma pārrēķins. Sniega prognoze nav saglabāta; kopējam riskam trūkst datu.";
  },
  async openLatest(isCurrent) {
    snowDataPromise = undefined;
    frostDataPromise = undefined;
    if (!isCurrent()) return;
    snapshotSelect.value = "latest";
    await loadSnowMap();
  },
});

setInterval(() => {
  const hour = new Date().toISOString().slice(0, 13);
  if (hour !== snowClockHour) {
    snowClockHour = hour;
    snowRefreshCheckedAt = Date.now();
    loadArchiveIndex().catch(() => {});
    if (!selectedArchive) {
      loadSnowMap().catch((error) => {
        advanceExistingSnowHour();
        showStatus(`Neizdevās atjaunot sniega prognozi; rāda pēdējo veiksmīgo versiju. ${error.message}`);
      });
    }
  }
  if (!selectedArchive && !document.hidden && Date.now() - snowRefreshCheckedAt >= 11 * 60_000) {
    snowRefreshCheckedAt = Date.now();
    Promise.all([loadSnowData(), fetch(`${DATA_ROOT}/thermal/latest.json`, { cache: "no-cache" })
      .then(response => response.ok ? response.json() : null).catch(() => null)]).then(async ([{ forecast }, thermal]) => {
      if (forecast.source_sha256 !== snowForecast?.source_sha256 ||
          thermal?.metrics_sha256 !== thermalLatest?.metrics_sha256 ||
          thermal?.generated_at_utc !== thermalLatest?.generated_at_utc) await loadSnowMap();
      if (snowRefreshFailed) {
        snowRefreshFailed = false;
        showStatus("");
      }
    }).catch((error) => {
      snowRefreshFailed = true;
      showStatus(`Neizdevās pārbaudīt jaunāku sniega prognozi; rāda pēdējo veiksmīgo versiju. ${error.message}`);
    });
  }
  if (!selectedArchive && selectedCellFeature && selectedMunicipality && hour !== snowDisplayedHour) {
    selectCell(selectedCellFeature);
  }
}, 60_000);
