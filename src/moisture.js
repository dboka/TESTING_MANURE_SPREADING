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

  function create(map, createLayer, modelStatus) {
    const product = $("#moistureProduct");
    const ssm = window.KiriSSM.create(map, createLayer, modelStatus);
    let panelActive = false;
    const controls = $("#moistureControls");
    const toggle = $("#moistureToggle");
    const label = $("#moistureTimeLabel");
    const meta = $("#moistureMeta");
    const passes = $("#moisturePassSelect");
    const legend = $("#moistureLegend");
    const note = $("#moistureNote");
    const cellPanel = $("#moistureCell");
    const cellTitle = $("#moistureCellTitle");
    const cellDetails = $("#moistureCellDetails");
    const chart = $("#moistureChart");
    const chartMeta = $("#moistureChartMeta");
    let active = false;
    let hsaf, hsafStatus, geometry, cellLookup, current, passBytes, layer;
    let selectedId, municipalityCode, selectedPass = "current", request = 0;
    let archivedAt = null;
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
        if (url.endsWith(".gz")) {
          if (!window.DecompressionStream) throw new Error("Pārlūks neatbalsta gzip datu lasīšanu");
          return new Uint8Array(await new Response(response.body.pipeThrough(new DecompressionStream("gzip"))).arrayBuffer());
        }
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
      if (active && toggle.checked) layer.addTo(map);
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
      passes.disabled = false;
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
      const ageHours = ((archivedAt ? Date.parse(archivedAt) : Date.now()) - Date.parse(hsaf.latest_pass_utc)) / 3600000;
      if (hsafStatus?.ok === false || ageHours > 72) {
        meta.textContent += ` · ⚠ H28 dati var būt novecojuši${hsafStatus?.attempted_at_utc ? `; pēdējais mēģinājums ${stamp(hsafStatus.attempted_at_utc)}` : ""}`;
      }
      setLegend(["0–24 %", "25–49 %", "50–74 %", "75–100 %", "Kvalitātes karodziņš"]);
      note.textContent = "H SAF H28 relatīvais augsnes piesātinājums, faktiski ASCAT novērojumi. Sentinel-1 SSM klimatoloģija ir pieejama atsevišķajā Copernicus SSM izvēlē; H28 tai netiek pielīdzināts.";
      modelStatus.textContent = "H28 novērojumi";
      renderCell();
    }
    async function loadProduct() {
      if (archivedAt) return;
      const seq = ++request;
      label.textContent = "Ielādē mitruma datus…";
      meta.textContent = "";
      try {
        const [next, nightly] = await Promise.all([
          fetchJson("data/hsaf/index.json", true),
          fetchJson("data/nightly/status.json", true).catch(() => null),
        ]);
        if (next.product !== "H SAF H28") throw new Error("H28 datu formāts nav derīgs");
        await loadGeometry(next.geometry_path, next.point_layout_hash, next.cell_count);
        const nextCurrent = await bytes(`data/hsaf/${next.current_path}`);
        if (nextCurrent.length !== next.cell_count * 10) throw new Error("H28 šūnu datu garums nav derīgs");
        if (seq !== request || !active) return;
        hsaf = next;
        hsafStatus = nightly?.products?.hsaf_h28;
        current = nextCurrent;
        passes.replaceChildren(new Option("Pēdējais un iepriekšējais pārlidojums", "current"),
          ...hsaf.overpasses.slice().reverse().map((entry) =>
            new Option(`${stamp(entry.mid_utc)} · ${entry.satellite}`, entry.id)));
        selectedPass = "current";
        passes.value = selectedPass;
        passBytes = current;
        renderHSAF();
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
      chart.setAttribute("viewBox", "0 0 300 130");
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
        if (!active || selectedId !== cellId) return;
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
      cellPanel.hidden = !active || !toggle.checked || !selectedId;
      if (cellPanel.hidden) return;
      const index = cellLookup?.get(selectedId);
      if (index === undefined) {
        cellTitle.textContent = "Šūna nav mitruma režģī";
        chart.replaceChildren();
        return;
      }
      if (hsaf) {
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
        chartMeta.textContent = archivedAt ? "Pārlidojuma vēsture nav iekļauta šajā momentuzņēmumā." : "Ielādē H28 vēsturi…";
        if (!archivedAt) loadHistory(municipalityCode, selectedId);
      }
    }
    function activate(visible) {
      panelActive = visible;
      const useSSM = product.value === "ssm";
      if (!visible || !useSSM) ssm.activate(false);
      visible = visible && !useSSM;
      active = visible;
      document.documentElement.classList.toggle("moisture-active", visible);
      controls.hidden = !visible;
      if (!visible) {
        ++request;
        cellPanel.hidden = true;
        if (layer && map.hasLayer(layer)) map.removeLayer(layer);
        if (panelActive && useSSM) ssm.activate(true);
        return;
      }
      if (toggle.checked && layer && !map.hasLayer(layer)) layer.addTo(map);
      if (!toggle.checked && layer && map.hasLayer(layer)) map.removeLayer(layer);
      if (!toggle.checked) {
        if (hsaf && geometry && passBytes) renderHSAF();
        else { label.textContent = "H28 slānis izslēgts"; renderCell(); }
        return;
      }
      if (hsaf && geometry && passBytes) { renderHSAF(); return; }
      loadProduct();
    }
    function selectCell(id, code) {
      ssm.selectCell(id, code);
      selectedId = id === null || id === undefined ? null : String(id);
      municipalityCode = code;
      if (product.value === "hsaf") renderCell();
    }
    toggle.addEventListener("change", () => {
      if (product.value === "ssm") return;
      if (toggle.checked) {
        const ifs = $("#ifsToggle");
        if (ifs.checked) {
          ifs.checked = false;
          ifs.dispatchEvent(new Event("change"));
        }
        const precipitation = $("#precipitationToggle");
        if (precipitation.checked) {
          precipitation.checked = false;
          precipitation.dispatchEvent(new Event("change"));
        }
        if (active && !hsaf) loadProduct();
        else if (active && layer && !map.hasLayer(layer)) layer.addTo(map);
      } else if (layer && map.hasLayer(layer)) map.removeLayer(layer);
      renderCell();
    });
    passes.addEventListener("change", async () => {
      if (product.value === "ssm") return;
      selectedPass = passes.value;
      const seq = ++request;
      label.textContent = "Ielādē H28 pārlidojumu…";
      try {
        const chosen = hsaf.overpasses.find((item) => item.id === selectedPass);
        const data = chosen ? await bytes(`data/hsaf/${chosen.path}`) : current;
        if (seq !== request || !active) return;
        if (data.length !== hsaf.cell_count * 5 && data !== current) throw new Error("Pārlidojuma datu garums nav derīgs");
        passBytes = data;
        renderHSAF();
      } catch (error) {
        if (seq === request) label.textContent = `Pārlidojumu neizdevās ielādēt: ${error.message}`;
      }
    });
    product.addEventListener("change", () => activate(panelActive));
    return {
      async setArchive(bundle) {
        // Existing operational snapshots contain H28 only. Never display today's
        // SSM observations inside a historical snapshot.
        product.disabled = Boolean(bundle);
        product.value = bundle ? "hsaf" : "ssm";
        ssm.activate(false);
        ++request;
        archivedAt = bundle?.capturedAt || null;
        if (bundle) {
          const next = bundle.index;
          await loadGeometry(next.geometry_path, next.point_layout_hash, next.cell_count);
          if (bundle.current.length !== next.cell_count * 10) throw new Error("H28 arhīva garums nesakrīt");
          hsaf = next;
          hsafStatus = { ok: true };
          current = bundle.current;
          passBytes = current;
          selectedPass = "current";
          passes.replaceChildren(new Option("Pēdējais un iepriekšējais pārlidojums", "current"),
            ...hsaf.overpasses.slice().reverse().map((entry) =>
              new Option(`${stamp(entry.mid_utc)} · ${entry.satellite}`, entry.id)));
          passes.value = selectedPass;
          if (active && toggle.checked) renderHSAF();
        } else {
          hsaf = undefined;
          current = undefined;
          passBytes = undefined;
          if (active && toggle.checked) await loadProduct();
        }
        activate(panelActive);
      },
      activate, selectCell,
    };
  }
  window.KiriMoisture = { create };
})();
