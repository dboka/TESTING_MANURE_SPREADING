(function () {
  const $ = (selector) => document.querySelector(selector);
  const number = new Intl.NumberFormat("lv-LV", { maximumFractionDigits: 1 });
  const stamp = (seconds) => new Date(seconds * 1000).toLocaleString("lv-LV", {
    timeZone: "Europe/Riga", day: "2-digit", month: "2-digit", year: "numeric",
    hour: "2-digit", minute: "2-digit",
  });
  const moistureColors = ["#e8deaa", "#99cdb1", "#459ba6", "#22589a", "#db3d61"];
  const ns = "http://www.w3.org/2000/svg";

  function node(name, attributes) {
    const result = document.createElementNS(ns, name);
    for (const [key, value] of Object.entries(attributes)) result.setAttribute(key, value);
    return result;
  }
  async function zippedJson(path) {
    const response = await fetch(path);
    if (!response.ok) throw new Error(`${path}: HTTP ${response.status}`);
    if (!window.DecompressionStream) throw new Error("Pārlūks neatbalsta gzip datu lasīšanu");
    return JSON.parse(await new Response(response.body.pipeThrough(new DecompressionStream("gzip"))).text());
  }

  function create(map, modelStatus, restoreKiri) {
    const controls = $("#ascatControls"), dateSelect = $("#ascatDate");
    const passSelect = $("#ascatPass");
    const legend = $("#ascatLegend"), note = $("#ascatNote");
    const timeLabel = $("#moistureTimeLabel"), meta = $("#moistureMeta");
    const info = $(".info"), infoLabel = $("#infoLabel"), infoTitle = $("#infoTitle");
    const infoDetail = $("#infoDetail"), kiriResult = $("#cellResult");
    const panel = $("#ascatCell"), title = $("#ascatCellTitle");
    const cellMeta = $("#ascatCellMeta"), chart = $("#ascatChart");
    const chartMeta = $("#ascatChartMeta");
    map.createPane("ascatPane");
    map.getPane("ascatPane").style.zIndex = 395;
    const canvas = L.canvas({ pane: "ascatPane", padding: 0.1 });
    let active = false, index, points, day, selectedPoint, circles;
    let lastCacheAt = 0, loadSequence = 0;
    const dayCache = new Map(), pointCircles = new Map();

    async function dayData(entry) {
      const path = `data/ascat625/${entry.path}`;
      if (!dayCache.has(path)) {
        dayCache.set(path, zippedJson(path).catch((error) => {
          dayCache.delete(path);
          throw error;
        }));
      }
      return dayCache.get(path);
    }
    function currentEntry() {
      return index.days.find((entry) => entry.date === dateSelect.value);
    }
    async function loadDay() {
      const sequence = ++loadSequence;
      timeLabel.textContent = "Ielādē ASCAT novērojumus…";
      try {
        const entry = currentEntry();
        if (!entry) throw new Error("Izvēlētā diena nav arhīvā");
        const next = await dayData(entry);
        if (sequence !== loadSequence || !active) return;
        if (next.product !== "H122" || next.date_utc !== entry.date) throw new Error("H122 dienas datu formāts nav derīgs");
        day = next;
        passSelect.replaceChildren(new Option("Dienas pēdējie novērojumi", "latest"),
          ...next.passes.map((item) => new Option(`${item.satellite} · ${stamp(Date.parse(item.start_utc) / 1000)}`, item.id)));
        passSelect.value = "latest";
        render();
        renderChart();
      } catch (error) {
        if (sequence === loadSequence && active) {
          timeLabel.textContent = `H122 dienas datus neizdevās ielādēt: ${error.message}`;
          modelStatus.textContent = "H122 dati nav pieejami";
        }
      }
    }
    function displayed() {
      const values = new Map();
      const chosen = passSelect.value === "latest" ? day.passes
        : day.passes.filter((item) => item.id === passSelect.value);
      for (const pass of chosen) {
        for (const row of pass.observations) {
          const [location, seconds, value, processing, surface, valid, reason] = row;
          const old = values.get(location);
          if (!old || seconds >= old.seconds) values.set(location, { seconds, value, processing, surface, valid, reason });
        }
      }
      return values;
    }
    function swatches(labels, colors) {
      legend.replaceChildren(...labels.map((text, i) => {
        const span = document.createElement("span");
        const swatch = document.createElement("i");
        swatch.style.background = colors[i];
        span.append(swatch, document.createTextNode(text));
        return span;
      }));
    }
    function classify(observation) {
      if (observation?.value === null || !observation) return null;
      return observation.value < 25 ? 0 : observation.value < 50 ? 1
        : observation.value < 75 ? 2 : 3;
    }
    function render() {
      if (!active || !day || !points) return;
      const selected = displayed();
      for (const row of points.points) {
        const location = row[0], obs = selected.get(location);
        const bin = classify(obs);
        const flagged = obs && !obs.valid && obs.value !== null;
        pointCircles.get(location)?.setStyle({ fillColor: bin === null ? "#ffffff" : moistureColors[bin],
          fillOpacity: bin === null ? 0 : .78, color: flagged ? "#db3d61" : bin === null ? "#bac9be" : moistureColors[bin],
          weight: flagged ? 1.8 : .65, opacity: flagged ? 1 : bin === null ? .32 : .65 });
      }
      swatches(["0–24 %", "25–49 %", "50–74 %", "75–100 %", "Karodziņš: magenta apmale"], moistureColors);
      const pass = day.passes.find((item) => item.id === passSelect.value);
      timeLabel.textContent = pass ? `${pass.satellite} · ${stamp(Date.parse(pass.start_utc) / 1000)}`
        : `H122 · ${day.date_utc} UTC · dienas pēdējie pārlidojumi`;
      const readings = [...selected.values()].filter((observation) => observation.value !== null);
      const rejected = readings.filter((observation) => !observation.valid);
      const snow = rejected.filter((observation) => observation.reason & (16 | 32)).length;
      const frozen = rejected.filter((observation) => observation.reason & (8 | 64)).length;
      meta.textContent = `Atjaunots ${index.updated_at_utc.replace("T", " ").replace("Z", " UTC")} · ${selected.size.toLocaleString("lv-LV")} apsekoti punkti · ${readings.length.toLocaleString("lv-LV")} mitruma vērtības: ${(readings.length - rejected.length).toLocaleString("lv-LV")} derīgas, ${rejected.length.toLocaleString("lv-LV")} karogotas`;
      note.textContent = "H122 sākotnējie Fibonacci režģa punkti ar 6,25 km paraugošanas soli (faktiskā telpiskā izšķirtspēja ap 15 km). Magenta apmale: mērījums neatbilst kvalitātes filtram. Tukšs punkts: NoData." +
        (rejected.length ? ` Šajā atlasē ${snow} mērījumiem ir sniega, ${frozen} — sasaluma pazīme; pazīmes var pārklāties.` : "");
      modelStatus.textContent = `H122 · ${day.date_utc}`;
      renderSelected(selected);
    }
    function createCircles() {
      if (circles) map.removeLayer(circles);
      pointCircles.clear();
      circles = L.layerGroup();
      for (const [location, latitude, longitude] of points.points) {
        const circle = L.circle([latitude, longitude], { radius: 3125, renderer: canvas,
          pane: "ascatPane", weight: .65, color: "#bac9be", opacity: .32,
          fillColor: "#ffffff", fillOpacity: 0 });
        circle.on("click", (event) => {
          L.DomEvent.stopPropagation(event);
          selectedPoint = location;
          info.hidden = false;
          infoLabel.textContent = "H SAF ASCAT 6,25 km";
          infoTitle.textContent = `Punkts ${location}`;
          infoDetail.textContent = `Sākotnējais Fibonacci režģis · ${number.format(latitude)}° N, ${number.format(longitude)}° E`;
          kiriResult.hidden = true;
          panel.hidden = false;
          renderSelected(displayed());
          renderChart();
        });
        circles.addLayer(circle);
        pointCircles.set(location, circle);
      }
      if (active) circles.addTo(map);
    }
    function renderSelected(selected) {
      if (!selectedPoint || !active) return;
      const observation = selected.get(selectedPoint);
      title.textContent = observation?.value === null || !observation ? "H122: NoData"
        : `H122: ${number.format(observation.value)} % piesātinājums`;
      const causes = [[1, "trūkst derīga mitruma"], [2, "apstrādes karodziņš"],
        [4, "ūdens"], [8, "sasalusi augsne"], [16, "sniega sega"],
        [32, "sniega varbūtība ≥50 %"], [64, "sasaluma varbūtība ≥50 %"],
        [128, "pazemes izkliede"], [256, "zema jutība"]];
      const quality = !observation ? "Punktu šajā dienā neapsekoja" : observation.valid
        ? "Kvalitātes filtrs: derīgs" : `Kvalitātes filtrs: nederīgs (${causes.filter(([bit]) => observation.reason & bit).map(([, text]) => text).join(", ")})`;
      cellMeta.textContent = `${observation ? stamp(observation.seconds) + " · " : ""}${quality}`;
    }
    async function renderChart() {
      if (!selectedPoint || !active || !index) return;
      const location = selectedPoint;
      chartMeta.textContent = "Ielādē novērojumu laika rindu…";
      try {
        const all = await Promise.all(index.days.map(dayData));
        if (!active || selectedPoint !== location) return;
        const observed = [];
        for (const archive of all) for (const pass of archive.passes) {
          for (const row of pass.observations) if (row[0] === location && row[2] !== null) {
            observed.push({ seconds: row[1], value: row[2], valid: row[5] });
          }
        }
        observed.sort((a, b) => a.seconds - b.seconds);
        chart.replaceChildren();
        const first = Date.parse(index.first_date + "T00:00:00Z") / 1000;
        const last = Date.parse(index.latest_date + "T23:59:59Z") / 1000;
        const x = (seconds) => 25 + (seconds - first) * 265 / Math.max(1, last - first);
        const y = (value) => 108 - Math.min(100, Math.max(0, value)) * .9;
        for (const value of [0, 50, 100]) {
          chart.append(node("line", { x1: 25, x2: 291, y1: y(value), y2: y(value), stroke: "#d8e3de" }));
          const text = node("text", { x: 1, y: y(value) + 3, "font-size": 9, fill: "#596b60" });
          text.textContent = String(value);
          chart.append(text);
        }
        for (const obs of observed) chart.append(node("circle", {
          cx: x(obs.seconds), cy: y(obs.value), r: obs.valid ? 2.4 : 2,
          fill: obs.valid ? "#22589a" : "#db3d61",
        }));
        chartMeta.textContent = `${observed.length} īsti novērojumi kopš ${index.first_date} · zilie derīgi, sarkanie ar kvalitātes karodziņu`;
      } catch (error) {
        if (selectedPoint === location) chartMeta.textContent = `Laika rindu neizdevās ielādēt: ${error.message}`;
      }
    }
    async function load() {
      const sequence = ++loadSequence;
      timeLabel.textContent = "Ielādē ASCAT H122…";
      try {
        const response = await fetch("data/ascat625/index.json", { cache: "no-store" });
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const next = await response.json();
        const pointResponse = await fetch("data/ascat625/points.json", { cache: "no-store" });
        if (!pointResponse.ok) throw new Error(`Punktu režģis: HTTP ${pointResponse.status}`);
        const newPoints = await pointResponse.json();
        if (next.product !== "H122" || newPoints.product !== "H122" || !newPoints.points.length) {
          throw new Error("H122 punktu datu formāts nav derīgs");
        }
        if (sequence !== loadSequence || !active) return;
        index = next;
        points = newPoints;
        createCircles();
        dateSelect.replaceChildren(...index.days.slice().reverse().map((entry) => new Option(entry.date, entry.date)));
        dateSelect.value = index.latest_date;
        lastCacheAt = Date.now();
        await loadDay();
      } catch (error) {
        if (sequence === loadSequence && active) {
          timeLabel.textContent = `H122 datus neizdevās ielādēt: ${error.message}`;
          modelStatus.textContent = "H122 dati nav pieejami";
          if (circles) map.removeLayer(circles);
        }
      }
    }
    function activate(visible, hasKiriCell) {
      active = visible;
      controls.hidden = !visible;
      if (!visible) {
        ++loadSequence;
        if (circles) map.removeLayer(circles);
        if (selectedPoint) {
          panel.hidden = true;
          selectedPoint = null;
          restoreKiri(hasKiriCell);
        }
        return;
      }
      kiriResult.hidden = true;
      if (circles && !map.hasLayer(circles)) circles.addTo(map);
      if (!index || Date.now() - lastCacheAt > 15 * 60 * 1000) load();
      else if (day) render();
    }
    dateSelect.addEventListener("change", loadDay);
    passSelect.addEventListener("change", () => { render(); renderChart(); });
    setInterval(() => { if (active) load(); }, 15 * 60 * 1000);
    return { activate };
  }
  window.KiriAscat625 = { create };
})();
