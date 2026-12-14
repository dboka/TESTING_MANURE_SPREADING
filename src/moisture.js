(function () {
  const $ = (selector) => document.querySelector(selector);
  const colors = [null, "#e8deaa", "#99cdb1", "#459ba6", "#22589a", "#db3d61"];
  const number = new Intl.NumberFormat("lv-LV", { maximumFractionDigits: 1 });
  const stamp = (value) => value ? new Date(value).toLocaleString("lv-LV", {
    timeZone: "Europe/Riga", day: "2-digit", month: "2-digit", year: "numeric",
    hour: "2-digit", minute: "2-digit",
  }) : "—";
  const landCover = { 0: "nav datu", 111: "atklāts mežs", 121: "slēgts mežs",
    20: "krūmāji", 30: "zālājs", 90: "zālaugu mitrājs", 100: "sūnas un ķērpji",
    60: "reta veģetācija", 40: "aramzeme", 50: "apbūve", 70: "sniegs/ledus",
    80: "pastāvīgs ūdens", 200: "atklāta jūra" };

  function create(map, createLayer, modelStatus, restoreKiri) {
    const controls = $("#moistureControls");
    const label = $("#moistureTimeLabel");
    const meta = $("#moistureMeta");
    const slider = $("#moistureTimeSlider");
    const passes = $("#moisturePassSelect");
    const legend = $("#moistureLegend");
    const note = $("#moistureNote");
    const cellPanel = $("#moistureCell");
    const cellTitle = $("#moistureCellTitle");
    const cellDetails = $("#moistureCellDetails");
    const chart = $("#moistureChart");
    const chartMeta = $("#moistureChartMeta");
    const buttons = Array.from(document.querySelectorAll("[data-moisture-product]"));
    const ascat = KiriAscat625.create(map, modelStatus, restoreKiri);
    let active = false;
    let product = "ifs";
    let ifs, hsaf, geometry, cellLookup, current, passBytes, layer;
    let selectedId, municipalityCode, forecastStep = 0, selectedPass = "current", request = 0;
    const jsonCache = new Map();
    const byteCache = new Map();

    async function fetchJson(path, fresh = false) {
      const response = await fetch(path, { cache: fresh ? "no-store" : "default" });
      if (!response.ok) throw new Error(`${path}: HTTP ${response.status}`);
      return response.json();
    }
    function cached(cache, path, read) {
      if (!cache.has(path)) {
        const pending = read(path).catch((error) => { cache.delete(path); throw error; });
        cache.set(path, pending);
      }
      return cache.get(path);
    }
    async function bytes(path) {
      return cached(byteCache, path, async (url) => {
        const response = await fetch(url);
        if (!response.ok) throw new Error(`${url}: HTTP ${response.status}`);
        return new Uint8Array(await response.arrayBuffer());
      });
    }
    async function loadGeometry(path, hash, count) {
      if (geometry?.point_layout_hash === hash) return;
      const next = await cached(jsonCache, path, fetchJson);
      if (next.point_layout_hash !== hash || next.cells.length !== count) {
        throw new Error("Mitruma dati neatbilst KIRI režģim");
      }
      geometry = next;
      cellLookup = new Map(next.cells.map((cell, index) => [String(cell[0]), index]));
    }
    function setLegend(labels) {
      legend.replaceChildren(...labels.map((text, index) => {
        const row = document.createElement("span");
        const swatch = document.createElement("i");
        swatch.style.background = colors[index + 1];
        row.append(swatch, document.createTextNode(text));
        return row;
      }));
    }
    function replaceLayer(bins) {
      if (layer && map.hasLayer(layer)) map.removeLayer(layer);
      const Layer = createLayer(geometry.cells, [], 0, { mode: "moisture", cellBins: bins });
      layer = new Layer();
      if (active) layer.addTo(map);
    }
    function ifsPoint(cellIndex) {
      return ifs?.points[ifs.cell_point_indices[cellIndex]];
    }
    function renderIFS() {
      const values = ifs.points.map((point) => point[2][forecastStep]).filter((value) => value !== null);
      if (!values.length) throw new Error("Šai prognozes stundai nav derīgu vērtību");
      values.sort((a, b) => a - b);
      const cuts = [0.25, 0.5, 0.75].map((fraction) => values[Math.floor((values.length - 1) * fraction)]);
      const bins = new Uint8Array(ifs.cell_count);
      for (let i = 0; i < bins.length; i++) {
        const value = ifsPoint(i)?.[2][forecastStep];
        if (value !== null && value !== undefined) bins[i] = value <= cuts[0] ? 1
          : value <= cuts[1] ? 2 : value <= cuts[2] ? 3 : 4;
      }
      replaceLayer(bins);
      label.textContent = `IFS ${stamp(ifs.hours[forecastStep])} · +${ifs.steps[forecastStep]} h`;
      meta.textContent = `Cikls ${stamp(ifs.cycle_utc)} · atjaunots ${stamp(ifs.updated_at_utc)} UTC datiem`;
      setLegend([`≤ ${number.format(cuts[0] / 10)} %`,
        `${number.format(cuts[0] / 10)}–${number.format(cuts[1] / 10)} %`,
        `${number.format(cuts[1] / 10)}–${number.format(cuts[2] / 10)} %`,
        `> ${number.format(cuts[2] / 10)} %`]);
      note.textContent = "Volumetriskais mitrums (m³/m³ × 100), 0–7 cm. IFS sākotnējais režģis 0,1°; KIRI 1 × 1 km šūnām piesaistīts tuvākais modeļa punkts. Tā nav fiziska izšķirtspējas paaugstināšana.";
      modelStatus.textContent = `IFS +${ifs.steps[forecastStep]} h`;
      renderCell();
    }
    function record(data, index, slot = 0) {
      if (!data || index === undefined) return null;
      const offset = index * (data === current ? 10 : 5) + slot;
      const passIndex = data[offset + 4];
      if (!passIndex) return null;
      return { value: (data[offset] | (data[offset + 1] << 8)) / 100,
        flag: data[offset + 2], land: data[offset + 3], passIndex };
    }
    function renderHSAF() {
      const bins = new Uint8Array(hsaf.cell_count);
      for (let i = 0; i < bins.length; i++) {
        const obs = record(passBytes, i);
        if (!obs) continue;
        bins[i] = obs.flag !== 0 && obs.flag !== 127 ? 5
          : obs.value < 25 ? 1 : obs.value < 50 ? 2 : obs.value < 75 ? 3 : 4;
      }
      replaceLayer(bins);
      const chosen = hsaf.overpasses.find((item) => item.id === selectedPass);
      label.textContent = chosen ? `H28 ${stamp(chosen.mid_utc)} · ${chosen.satellite}`
        : `H28 pēdējie novērojumi · ${stamp(hsaf.latest_pass_utc)}`;
      meta.textContent = chosen ? `${chosen.cell_count.toLocaleString("lv-LV")} novērotas šūnas · ${chosen.flagged_count} ar kvalitātes karodziņu`
        : `Pēdējais pārlidojums ${stamp(hsaf.latest_pass_utc)} · atjaunots ${stamp(hsaf.updated_at_utc)}`;
      setLegend(["0–24 %", "25–49 %", "50–74 %", "75–100 %", "Kvalitātes karodziņš"]);
      note.textContent = "H SAF H28 relatīvais augsnes piesātinājums, faktiski satelīta novērojumi. 2015–2024 klimatoloģijas joslas H28 produktam nav pieejamas: KIRI arhīva klimatoloģija ir citam produktam (Copernicus SWI010).";
      modelStatus.textContent = "H28 novērojumi";
      renderCell();
    }
    async function loadProduct() {
      const seq = ++request;
      label.textContent = "Ielādē mitruma datus…";
      meta.textContent = "";
      try {
        if (product === "ifs") {
          const next = await fetchJson("data/ifs/forecast.json", true);
          if (next.model !== "ECMWF IFS" || next.parameter !== "vsw" || next.steps.length !== 25 ||
              next.cell_point_indices.length !== next.cell_count || next.points.length !== next.point_count ||
              next.hours.length !== 25) throw new Error("IFS datu formāts nav derīgs");
          await loadGeometry(next.geometry_path, next.point_layout_hash, next.cell_count);
          if (seq !== request || !active) return;
          ifs = next;
          slider.max = String(ifs.steps.length - 1);
          forecastStep = Math.min(forecastStep, ifs.steps.length - 1);
          slider.value = String(forecastStep);
          renderIFS();
        } else {
          const next = await fetchJson("data/hsaf/index.json", true);
          if (next.product !== "H SAF H28") throw new Error("H28 datu formāts nav derīgs");
          await loadGeometry(next.geometry_path, next.point_layout_hash, next.cell_count);
          const nextCurrent = await bytes(`data/hsaf/${next.current_path}`);
          if (nextCurrent.length !== next.cell_count * 10) throw new Error("H28 šūnu datu garums nav derīgs");
          if (seq !== request || !active) return;
          hsaf = next;
          current = nextCurrent;
          passes.replaceChildren(new Option("Pēdējais un iepriekšējais pārlidojums", "current"),
            ...hsaf.overpasses.slice().reverse().map((entry) =>
              new Option(`${stamp(entry.mid_utc)} · ${entry.satellite}`, entry.id)));
          selectedPass = "current";
          passes.value = selectedPass;
          passBytes = current;
          if (seq !== request || !active) return;
          renderHSAF();
        }
      } catch (error) {
        if (seq !== request || !active) return;
        label.textContent = `${layer ? "Atjaunošana neizdevās; rāda pēdējos derīgos datus" : "Mitruma datus neizdevās ielādēt"}: ${error.message}`;
        if (!layer) {
          modelStatus.textContent = "Dati nav pieejami";
          cellPanel.hidden = true;
        }
      }
    }
    function plot(values, maxValue, axisLabel) {
      chart.replaceChildren();
      const valid = values.filter((item) => Number.isFinite(item.value));
      if (!valid.length) { chartMeta.textContent = "Novērojumi šai šūnai nav pieejami."; return; }
      const ns = "http://www.w3.org/2000/svg";
      const element = (name, attributes) => {
        const node = document.createElementNS(ns, name);
        for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
        return node;
      };
      const x = (index) => 25 + index * 265 / Math.max(1, values.length - 1);
      const y = (value) => 107 - Math.min(maxValue, Math.max(0, value)) * 83 / maxValue;
      for (const axis of [0, maxValue]) {
        chart.append(element("line", { x1: 25, x2: 291, y1: y(axis), y2: y(axis),
          stroke: "#d8e3de", "stroke-width": 1 }));
        const text = element("text", { x: 1, y: y(axis) + 3, fill: "#596b60", "font-size": 9 });
        text.textContent = String(axis);
        chart.append(text);
      }
      // Draw only observed values. Missing days remain gaps, not interpolated observations.
      for (let i = 1; i < values.length; i++) {
        if (!Number.isFinite(values[i - 1].value) || !Number.isFinite(values[i].value)) continue;
        chart.append(element("line", { x1: x(i - 1), y1: y(values[i - 1].value),
          x2: x(i), y2: y(values[i].value), stroke: "#267a84", "stroke-width": 1.8 }));
      }
      for (let i = 0; i < values.length; i++) {
        if (!Number.isFinite(values[i].value)) continue;
        chart.append(element("circle", { cx: x(i), cy: y(values[i].value), r: 2,
          fill: "#22589a" }));
      }
      chartMeta.textContent = `${valid.length} ${axisLabel} · ${values[0].date}–${values.at(-1).date}`;
    }
    async function loadHistory(code, cellId) {
      if (!code) return;
      const paths = ["history", "recent_history"].map((name) => `data/hsaf/${name}/${code}.json.gz`);
      try {
        const payloads = await Promise.all(paths.map((path) => cached(jsonCache, path, async (url) => {
          const response = await fetch(url);
          if (!response.ok) throw new Error(`HTTP ${response.status}`);
          if (!window.DecompressionStream) throw new Error("Pārlūks neatbalsta gzip datu lasīšanu");
          const stream = response.body.pipeThrough(new DecompressionStream("gzip"));
          return JSON.parse(await new Response(stream).text());
        })));
        if (!active || product !== "hsaf" || selectedId !== cellId) return;
        const values = [];
        for (const [seriesIndex, history] of payloads.entries()) {
          if (seriesIndex) values.push({ date: "", value: null });
          const row = history.series[cellId];
          if (!row) continue;
          for (let i = 0; i < history.dates.length; i++) {
            const raw = row.v[i];
            const actual = seriesIndex === 0 ? row.a[i] === 0 : raw !== null;
            values.push({ date: history.dates[i], value: actual && raw !== null
              ? seriesIndex === 0 ? raw : raw / 100 : null });
          }
        }
        plot(values, 100, "faktiski H28 novērojumi");
      } catch (error) {
        if (selectedId === cellId) chartMeta.textContent = `Vēsturi neizdevās ielādēt: ${error.message}`;
      }
    }
    function renderCell() {
      cellPanel.hidden = !active || !selectedId;
      if (cellPanel.hidden) return;
      const index = cellLookup?.get(selectedId);
      if (index === undefined) {
        cellTitle.textContent = "Šūna nav mitruma režģī";
        chart.replaceChildren();
        return;
      }
      if (product === "ifs" && ifs) {
        const point = ifsPoint(index);
        const raw = point?.[2][forecastStep];
        cellTitle.textContent = raw === null || raw === undefined ? "IFS: nav datu" : `IFS: ${number.format(raw / 10)} %`;
        cellDetails.textContent = `Volumetriskais mitrums · ${stamp(ifs.hours[forecastStep])} · 0–7 cm · IFS punkts ${point?.[0]}° N, ${point?.[1]}° E`;
        plot(ifs.steps.map((step, i) => ({ date: `+${step} h`, value: point?.[2][i] === null
          ? null : point?.[2][i] / 10 })), 100, "prognozes soļi");
      } else if (product === "hsaf" && hsaf) {
        const latest = record(current, index);
        const previous = record(current, index, 5);
        const shown = record(passBytes, index);
        cellTitle.textContent = shown ? `H28: ${number.format(shown.value)} % piesātinājums`
          : "H28: šajā pārlidojumā šūna nav novērota";
        const pass = shown && (selectedPass === "current"
          ? hsaf.current_passes[shown.passIndex - 1]
          : hsaf.overpasses.find((item) => item.id === selectedPass));
        const quality = shown ? shown.flag === 0 ? "kvalitātes karodziņa nav"
          : shown.flag === 127 ? "karodziņš nav pieejams" : `kvalitātes karodziņš ${shown.flag}` : "";
        const preceding = previous && hsaf.current_passes[previous.passIndex - 1];
        cellDetails.textContent = `${pass ? `${stamp(pass.mid_utc)} · ${pass.satellite} · ` : ""}${quality}` +
          `${shown ? ` · zemes segums: ${landCover[shown.land] || `kods ${shown.land}`}` : ""}` +
          `${latest ? ` · pēdējais: ${number.format(latest.value)} %` : ""}` +
          `${previous ? ` · iepriekšējais: ${number.format(previous.value)} % (${stamp(preceding?.mid_utc)})` : ""}`;
        chartMeta.textContent = "Ielādē H28 vēsturi…";
        loadHistory(municipalityCode, selectedId);
      }
    }
    function activate(visible) {
      active = visible;
      document.documentElement.classList.toggle("moisture-active", visible);
      controls.hidden = !visible;
      if (!visible) {
        ++request;
        ascat.activate(false, !!selectedId);
        cellPanel.hidden = true;
        if (layer && map.hasLayer(layer)) map.removeLayer(layer);
        return;
      }
      slider.hidden = product !== "ifs";
      passes.hidden = product !== "hsaf";
      legend.hidden = product === "ascat";
      note.hidden = product === "ascat";
      buttons.forEach((button) => button.setAttribute("aria-pressed", String(button.dataset.moistureProduct === product)));
      ascat.activate(product === "ascat", !!selectedId);
      if (product === "ascat") {
        cellPanel.hidden = true;
        if (layer && map.hasLayer(layer)) map.removeLayer(layer);
        return;
      }
      if (layer && !map.hasLayer(layer)) layer.addTo(map);
      if (product === "ifs" && ifs && geometry) { renderIFS(); return; }
      if (product === "hsaf" && hsaf && geometry && passBytes) { renderHSAF(); return; }
      loadProduct();
    }
    function selectCell(id, code) {
      selectedId = id === null || id === undefined ? null : String(id);
      municipalityCode = code;
      renderCell();
    }
    for (const button of buttons) button.addEventListener("click", () => {
      product = button.dataset.moistureProduct;
      if (layer && map.hasLayer(layer)) map.removeLayer(layer);
      layer = undefined;
      activate(active);
    });
    slider.addEventListener("input", () => {
      forecastStep = Number(slider.value);
      if (active && product === "ifs" && ifs) renderIFS();
    });
    passes.addEventListener("change", async () => {
      selectedPass = passes.value;
      const seq = ++request;
      label.textContent = "Ielādē H28 pārlidojumu…";
      try {
        const chosen = hsaf.overpasses.find((item) => item.id === selectedPass);
        const data = chosen ? await bytes(`data/hsaf/${chosen.path}`) : current;
        if (seq !== request || !active || product !== "hsaf") return;
        if (data.length !== hsaf.cell_count * 5 && data !== current) throw new Error("Pārlidojuma datu garums nav derīgs");
        passBytes = data;
        renderHSAF();
      } catch (error) {
        if (seq === request) label.textContent = `Pārlidojumu neizdevās ielādēt: ${error.message}`;
      }
    });
    setInterval(() => {
      if (active && product === "ifs") loadProduct();
    }, 15 * 60 * 1000);
    return { activate, selectCell, isAscat: () => product === "ascat" };
  }
  window.KiriMoisture = { create };
})();
