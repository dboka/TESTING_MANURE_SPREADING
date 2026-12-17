(function () {
  const $ = (id) => document.getElementById(id);
  const fmt = new Intl.NumberFormat("lv-LV", { maximumFractionDigits: 1 });
  const stamp = (day) => new Date(day + "T12:00:00Z").toLocaleDateString("lv-LV");
  const ns = "http://www.w3.org/2000/svg";
  const svg = (name, attrs = {}, text) => {
    const node = document.createElementNS(ns, name);
    for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
    if (text !== undefined) node.textContent = text;
    return node;
  };
  const doy = (day) => {
    const d = new Date(day + "T12:00:00Z");
    return Math.round((Date.UTC(2000, d.getUTCMonth(), d.getUTCDate()) - Date.UTC(2000, 0, 1)) / 86400000);
  };
  const cache = new Map();
  async function bytes(path) {
    if (!cache.has(path)) cache.set(path, (async () => {
      const r = await fetch("data/ssm/" + path);
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      if (!window.DecompressionStream) throw new Error("Pārlūks neatbalsta gzip");
      return new Uint8Array(await new Response(r.body.pipeThrough(new DecompressionStream("gzip"))).arrayBuffer());
    })().catch((e) => { cache.delete(path); throw e; }));
    return cache.get(path);
  }

  function create(map, createLayer, modelStatus) {
    let active = false, index, geometry, lookup, passData, shownPass, layer, selected, municipality, loading;
    let cellRequest = 0, passRequest = 0, requestedDate;
    const toggle = $("moistureToggle"), chart = $("moistureChart"), meta = $("moistureChartMeta");
    const panel = $("moistureCell"), title = $("moistureCellTitle"), details = $("moistureCellDetails");
    const label = $("moistureTimeLabel"), note = $("moistureNote");
    const passes = $("moisturePassSelect");
    function observation(position) {
      if (position === undefined || !passData || passData[position] > 200) return null;
      return { value: passData[position] * 0.5, day: shownPass.date,
        dayIndex: index.history_dates.indexOf(shownPass.date) };
    }
    function passOptions() {
      passes.replaceChildren(...index.overpasses.slice().reverse().map(entry => new Option(
        `${stamp(entry.date)} · ${entry.platform || "Sentinel-1"} · ${entry.cell_count.toLocaleString("lv-LV")} šūnas${entry.cell_count ? "" : " (nav derīgu novērojumu)"}`, entry.date)));
      passes.disabled = false;
      if (shownPass || requestedDate) passes.value = shownPass?.date || requestedDate;
    }
    async function choosePass(day) {
      const entry = index.overpasses.find(p => p.date === day);
      if (!entry) return;
      const seq = ++passRequest;
      requestedDate = entry.date;
      passData = shownPass = undefined;
      ++cellRequest;
      panel.hidden = true;
      if (layer && map.hasLayer(layer)) map.removeLayer(layer);
      label.textContent = `Ielādē SSM novērojumu ${stamp(entry.date)}…`;
      $("moistureMeta").textContent = "";
      try {
        const raw = await bytes(entry.path);
        if (seq !== passRequest || !active) return;
        if (raw.length !== index.cell_count) throw new Error("SSM novērojuma režģis nesakrīt");
        passData = raw;
        shownPass = entry;
        drawMap();
      } catch (e) {
        if (seq !== passRequest || !active) return;
        passData = shownPass = undefined;
        label.textContent = `Novērojumu neizdevās ielādēt: ${e.message}`;
        modelStatus.textContent = "SSM nav pieejams";
      }
    }
    function drawMap() {
      const bins = new Uint8Array(index.cell_count);
      let observed = 0;
      for (let i = 0; i < bins.length; i++) {
        const raw = passData[i];
        if (raw > 200) continue;
        bins[i] = raw < 50 ? 1 : raw < 100 ? 2 : raw < 150 ? 3 : 4;
        observed++;
      }
      if (layer && map.hasLayer(layer)) map.removeLayer(layer);
      const Layer = createLayer(geometry.cells, [], 0, { mode: "moisture", cellBins: bins });
      layer = new Layer();
      if (active && toggle.checked) layer.addTo(map);
      label.textContent = `SSM · izvēlētais novērojums ${stamp(shownPass.date)}`;
      const stale = Date.now() - Date.parse(index.latest_product_date + "T23:59:59Z") > 4 * 86400000;
      $("moistureMeta").textContent = `${shownPass.platform || "Sentinel-1"} · ${observed.toLocaleString("lv-LV")} novērotas šūnas · tikai ${stamp(shownPass.date)} pārklājums${stale ? " · ⚠ jaunākie SSM dati var būt novecojuši" : ""}`;
      passOptions();
      const colors = ["#e8deaa", "#99cdb1", "#459ba6", "#22589a"];
      $("moistureLegend").replaceChildren(...["0–24,5 %", "25–49,5 %", "50–74,5 %", "75–100 %"].map((text, i) => {
        const span = document.createElement("span"), swatch = document.createElement("i");
        swatch.style.background = colors[i]; span.append(swatch, document.createTextNode(text)); return span;
      }));
      note.textContent = "Kartē redzami tikai izvēlētās dienas Sentinel-1 SSM novērojumi. Tukšās šūnas šajā novērojumā nav pieejamas. Klikšķini uz grida, lai izvēlēto vērtību salīdzinātu ar 2016–2025 klimatoloģiju. SSM dienas produkts nenorāda precīzu pārlidojuma laiku.";
      modelStatus.textContent = `SSM · ${stamp(shownPass.date)}`;
      renderCell();
    }
    async function load() {
      if (loading) return loading;
      label.textContent = "Ielādē Copernicus SSM…";
      loading = (async () => {
        const r = await fetch("data/ssm/index.json", { cache: "no-store" });
        if (!r.ok) throw new Error(`SSM indekss: HTTP ${r.status}`);
        const next = await r.json();
        if (next.dataset !== "ssm_europe_1km_daily_v1" || next.reference.start !== "2016-01-01" || next.reference.end !== "2025-12-31") throw new Error("Nederīgs SSM produkts vai atsauces periods");
        const g = await fetch(next.geometry_path).then((response) => { if (!response.ok) throw new Error("Režģis nav pieejams"); return response.json(); });
        if (g.point_layout_hash !== next.point_layout_hash || g.cells.length !== next.cell_count) throw new Error("SSM režģis nesakrīt");
        if (!next.overpasses?.length) throw new Error("SSM novērojumu izvēlne nav pieejama");
        index = next; geometry = g;
        lookup = new Map(g.cells.map((c, i) => [String(c[0]), i]));
        if (active) {
          passOptions();
          const entry = index.overpasses.slice().reverse().find(p => p.cell_count > 0) || index.overpasses.at(-1);
          passes.value = entry.date;
          await choosePass(entry.date);
        }
      })().catch((e) => {
        if (active) { label.textContent = `SSM nav pieejams: ${e.message}`; modelStatus.textContent = "SSM nav pieejams"; }
      }).finally(() => { loading = null; });
      return loading;
    }
    function plot(climate, history, localPosition, obs, passDate) {
      chart.replaceChildren();
      chart.setAttribute("viewBox", "0 0 760 280");
      chart.setAttribute("aria-label", "SSM 2016–2025 P10–P90 un P25–P75 klimatoloģija, mediāna un šā gada faktiskie novērojumi");
      const x = (n) => 38 + n * 690 / 365, y = (v) => 237 - v * 2.03;
      const reference = (day) => {
        const offset = (localPosition * 366 + day) * 9;
        const raw = climate.slice(offset, offset + 9);
        return { q: [...raw.slice(0, 5)].map(v => v <= 200 ? v * 0.5 : null), n: raw[5] | (raw[6] << 8), years: raw[7] };
      };
      const runs = (valid, length) => {
        const groups = []; let row = [];
        for (let n = 0; n < length; n++) {
          if (valid(n)) row.push(n); else if (row.length) { groups.push(row); row = []; }
        }
        if (row.length) groups.push(row); return groups;
      };
      for (const [low, high, color] of [[0, 4, "#e0edf5"], [1, 3, "#afcfe2"]]) {
        for (const row of runs(d => reference(d).q[low] !== null, 366)) {
          const points = [...row.map(d => `${x(d)},${y(reference(d).q[high])}`), ...row.slice().reverse().map(d => `${x(d)},${y(reference(d).q[low])}`)];
          chart.append(svg("polygon", { points: points.join(" "), fill: color }));
        }
      }
      for (const v of [0, 25, 50, 75, 100]) {
        chart.append(svg("line", { x1: 38, x2: 728, y1: y(v), y2: y(v), stroke: "#d8e3de" }));
        chart.append(svg("text", { x: 30, y: y(v) + 4, "text-anchor": "end", fill: "#596b60", "font-size": 12 }, v + "%"));
      }
      for (const row of runs(d => reference(d).q[2] !== null, 366)) chart.append(svg("polyline", {
        points: row.map(d => `${x(d)},${y(reference(d).q[2])}`).join(" "), fill: "none", stroke: "#3e779b", "stroke-width": 2, "stroke-dasharray": "4 4",
      }));
      chart.append(svg("line", { x1: x(doy(passDate)), x2: x(doy(passDate)), y1: y(100), y2: y(0), stroke: "#ae1542", "stroke-dasharray": "3 4", opacity: .5 }));
      const dates = index.history_dates, count = dates.length, offset = localPosition * count;
      let previous;
      for (let n = 0; n < count; n++) {
        if (dates[n].slice(0, 4) !== passDate.slice(0, 4)) continue;
        const raw = history[offset + n];
        if (raw > 200) continue;
        const point = { d: doy(dates[n]), value: raw * 0.5 };
        // Sparse actual satellite acquisitions: connect at most 12 days apart.
        if (previous && point.d - previous.d <= 12) chart.append(svg("line", { x1: x(previous.d), y1: y(previous.value), x2: x(point.d), y2: y(point.value), stroke: "#ae1542", "stroke-width": 2 }));
        const circle = svg("circle", { cx: x(point.d), cy: y(point.value), r: 2.5, fill: "#ae1542" });
        const ref = reference(point.d);
        circle.append(svg("title", {}, `${stamp(dates[n])}: ${fmt.format(point.value)} % · P50 ${ref.q[2] === null ? "nav pietiekamu datu" : fmt.format(ref.q[2]) + " %"} · n=${ref.n}, ${ref.years} gadi`));
        chart.append(circle); previous = point;
      }
      if (obs) {
        const highlight = svg("circle", { cx: x(doy(passDate)), cy: y(obs.value), r: 5, fill: "#ae1542", stroke: "white", "stroke-width": 2 });
        highlight.append(svg("title", {}, `Izvēlētais novērojums ${stamp(passDate)}: ${fmt.format(obs.value)} %`));
        chart.append(highlight);
      }
      for (let month = 0; month < 12; month++) {
        const day = `2000-${String(month+1).padStart(2,"0")}-01`;
        chart.append(svg("text", { x: x(doy(day)), y: 257, "font-size": 12, fill: "#596b60" }, new Date(day + "T12:00:00Z").toLocaleDateString("lv-LV", { month: "short" })));
      }
      if (obs) {
        const r = reference(doy(obs.day));
        const band = r.q[2] === null ? "" : obs.value < r.q[0] ? "zem P10" : obs.value > r.q[4] ? "virs P90"
          : obs.value < r.q[1] ? "P10–P25" : obs.value < r.q[2] ? "P25–P50" : obs.value < r.q[3] ? "P50–P75" : "P75–P90";
        meta.textContent = r.q[2] === null ? `Šai dienai klimatoloģijas nepietiek: ${r.n} novērojumi no ${r.years} gadiem. Vajag vismaz 20 novērojumus no 5 gadiem.`
          : `${stamp(obs.day)}: ${fmt.format(obs.value)} % · ${band} · P50 ${fmt.format(r.q[2])} % · novirze ${obs.value-r.q[2] > 0 ? "+" : ""}${fmt.format(obs.value-r.q[2])} procentpunkti · ${r.n} atsauces novērojumi, ${r.years} gadi.`;
      } else {
        const r = reference(doy(passDate));
        meta.textContent = `${stamp(passDate)}: šajā novērojumā šūnai derīga SSM mērījuma nav. ` +
          (r.q[2] === null ? "Šai dienai klimatoloģijas nepietiek." : `Sezonālā mediāna P50 ${fmt.format(r.q[2])} % · ${r.n} atsauces novērojumi, ${r.years} gadi.`);
      }
      const legend = svg("text", { x: 38, y: 278, "font-size": 12, fill: "#416176" }, `2016–2025: P10–P90 · P25–P75 · raustīti P50 · sarkani ${passDate.slice(0,4)} · izcelts ${stamp(passDate)}`);
      chart.append(legend);
      chart.parentElement.scrollLeft = chart.parentElement.scrollWidth - chart.parentElement.clientWidth;
    }
    async function renderCell() {
      const seq = ++cellRequest;
      panel.hidden = !active || !toggle.checked || !selected || !shownPass || !passData;
      if (panel.hidden || !index || !shownPass || !passData) return;
      const position = lookup.get(selected);
      chart.replaceChildren();
      chart.setAttribute("viewBox", "0 0 760 280");
      const passDate = shownPass.date;
      const obs = observation(position);
      title.textContent = obs ? `SSM ${fmt.format(obs.value)} % · ${stamp(obs.day)}` : `${stamp(passDate)} · šūnai derīga novērojuma nav`;
      details.textContent = `Šūna ${selected} · Sentinel-1 · klimatoloģija 2016–2025 · kalendāra diena ±15 dienas`;
      const group = index.municipalities[String(municipality)];
      const localPosition = group?.cell_ids.indexOf(selected) ?? -1;
      if (localPosition < 0) { meta.textContent = "Šūnas klimatoloģija nav pieejama."; return; }
      meta.textContent = "Ielādē šūnas klimatoloģiju…";
      try {
        const [climate, chunks] = await Promise.all([bytes(group.climatology), Promise.all(group.history.map(async (month) => ({ month, data: await bytes(month.path) })))]);
        if (!active || seq !== cellRequest) return;
        const history = new Uint8Array(group.cell_ids.length * index.history_dates.length).fill(255);
        const positions = new Map(index.history_dates.map((day, i) => [day, i]));
        for (const { month, data } of chunks) {
          if (data.length !== group.cell_ids.length * month.dates.length) throw new Error("SSM mēneša datu garums nesakrīt");
          for (let cell = 0; cell < group.cell_ids.length; cell++) for (let day = 0; day < month.dates.length; day++) history[cell * index.history_dates.length + positions.get(month.dates[day])] = data[cell * month.dates.length + day];
        }
        if (climate.length !== group.cell_ids.length * 366 * 9) throw new Error("SSM datu garums nesakrīt");
        plot(climate, history, localPosition, obs, passDate);
      } catch (e) { if (seq === cellRequest && active) meta.textContent = `Klimatoloģiju neizdevās ielādēt: ${e.message}`; }
    }
    function activate(visible) {
      active = visible;
      document.documentElement.classList.toggle("ssm-active", visible && toggle.checked);
      if (!visible) {
        cellRequest++;
        passRequest++;
        panel.hidden = true;
        if (layer && map.hasLayer(layer)) map.removeLayer(layer);
        return;
      }
      document.documentElement.classList.add("moisture-active");
      $("moistureControls").hidden = false;
      if (index && shownPass && passData) drawMap();
      else if (index) {
        passOptions();
        const entry = index.overpasses.find(p => p.date === requestedDate) || index.overpasses.slice().reverse().find(p => p.cell_count > 0) || index.overpasses.at(-1);
        choosePass(entry.date);
      } else load();
    }
    toggle.addEventListener("change", () => {
      if (!active) return;
      document.documentElement.classList.toggle("ssm-active", toggle.checked);
      if (toggle.checked) {
        for (const id of ["ifsToggle", "precipitationToggle"]) {
          const other = $(id);
          if (other?.checked) { other.checked = false; other.dispatchEvent(new Event("change")); }
        }
        if (layer && shownPass && passData) layer.addTo(map); else if (!loading) activate(true);
      } else if (layer && map.hasLayer(layer)) map.removeLayer(layer);
      renderCell();
    });
    passes.addEventListener("change", () => {
      if (active && $("moistureProduct").value === "ssm") choosePass(passes.value);
    });
    return { activate, selectCell(id, code) { selected = id == null ? null : String(id); municipality = code; renderCell(); } };
  }
  window.KiriSSM = { create };
})();
