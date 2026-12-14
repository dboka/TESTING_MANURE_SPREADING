(function () {
  const $ = (selector) => document.querySelector(selector);
  const number = new Intl.NumberFormat("lv-LV", { maximumFractionDigits: 1 });
  const stamp = (seconds) => new Date(seconds * 1000).toLocaleString("lv-LV", {
    timeZone: "Europe/Riga", day: "2-digit", month: "2-digit", year: "numeric",
    hour: "2-digit", minute: "2-digit",
  });
  const moistureColors = ["#e8deaa", "#99cdb1", "#459ba6", "#22589a", "#db3d61"];
  const anomalyColors = ["#b55342", "#e6b369", "#e6e9db", "#91c7c2", "#2c789a"];
  const rankColors = ["#bd514a", "#e9b86a", "#a5cfb6", "#5ca4b5", "#315d9b"];
  const ns = "http://www.w3.org/2000/svg";

  function node(name, attributes) {
    const result = document.createElementNS(ns, name);
    for (const [key, value] of Object.entries(attributes)) result.setAttribute(key, value);
    return result;
  }
  function calendarIndex(value) {
    const month = Number(value.slice(5, 7)), day = Number(value.slice(8, 10));
    return Math.round((Date.UTC(2000, month - 1, day) - Date.UTC(2000, 0, 1)) / 86400000);
  }
  async function zippedJson(path) {
    const response = await fetch(path);
    if (!response.ok) throw new Error(`${path}: HTTP ${response.status}`);
    if (!window.DecompressionStream) throw new Error("Pārlūks neatbalsta gzip datu lasīšanu");
    return JSON.parse(await new Response(response.body.pipeThrough(new DecompressionStream("gzip"))).text());
  }

  function create(map, modelStatus, restoreKiri) {
    const controls = $("#ascatControls"), dateSelect = $("#ascatDate");
    const passSelect = $("#ascatPass"), metricSelect = $("#ascatMetric");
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
    let active = false, index, points, day, climate, climateError, selectedPoint, circles;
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
    function stat(location, dayOfYear, column) {
      if (!climate) return null;
      const pointIndex = climate.lookup.get(location);
      if (pointIndex === undefined) return null;
      const offset = ((dayOfYear * climate.pointCount + pointIndex) * 7 + column) * 2;
      const raw = climate.view.getUint16(offset, true);
      return raw === 65535 ? null : column === 6 ? raw : raw / 10;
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
    function classify(location, observation, metric, calendar) {
      if (metric === "current") {
        if (observation?.value === null || !observation) return null;
        return observation.value < 25 ? 0 : observation.value < 50 ? 1
          : observation.value < 75 ? 2 : 3;
      }
      const count = stat(location, calendar, 6);
      if (count === null || count < 20) return null;
      if (metric.startsWith("p")) {
        const columns = { p10: 2, p25: 3, p75: 4, p90: 5 };
        const value = stat(location, calendar, columns[metric]);
        return value === null ? null : value < 25 ? 0 : value < 50 ? 1 : value < 75 ? 2 : 3;
      }
      if (!observation?.valid || observation.value === null) return null;
      if (metric === "anomaly") {
        const mean = stat(location, calendar, 0);
        if (mean === null) return null;
        const difference = observation.value - mean;
        return difference < -20 ? 0 : difference < -5 ? 1 : difference <= 5 ? 2
          : difference <= 20 ? 3 : 4;
      }
      const p10 = stat(location, calendar, 2), p25 = stat(location, calendar, 3);
      const p75 = stat(location, calendar, 4), p90 = stat(location, calendar, 5);
      if ([p10, p25, p75, p90].some((value) => value === null)) return null;
      return observation.value < p10 ? 0 : observation.value < p25 ? 1
        : observation.value <= p75 ? 2 : observation.value <= p90 ? 3 : 4;
    }
    function render() {
      if (!active || !day || !points) return;
      const selected = displayed(), metric = metricSelect.value;
      const calendar = calendarIndex(day.date_utc);
      const colors = metric === "anomaly" ? anomalyColors : metric === "rank" ? rankColors : moistureColors;
      for (const row of points.points) {
        const location = row[0], obs = selected.get(location);
        const bin = classify(location, obs, metric, calendar);
        const flagged = metric === "current" && obs && !obs.valid && obs.value !== null;
        pointCircles.get(location)?.setStyle({ fillColor: bin === null ? "#ffffff" : colors[bin],
          fillOpacity: bin === null ? 0 : .78, color: flagged ? "#db3d61" : bin === null ? "#bac9be" : colors[bin],
          weight: flagged ? 1.8 : .65, opacity: flagged ? 1 : bin === null ? .32 : .65 });
      }
      if (metric === "anomaly") swatches(["< −20 pp", "−20 līdz −5", "−5 līdz +5", "+5 līdz +20", "> +20 pp"], colors);
      else if (metric === "rank") swatches(["< P10", "P10–P25", "P25–P75", "P75–P90", "> P90"], colors);
      else swatches(metric === "current" ? ["0–24 %", "25–49 %", "50–74 %", "75–100 %", "Karodziņš: magenta apmale"]
        : ["0–24 %", "25–49 %", "50–74 %", "75–100 %"], colors);
      const pass = day.passes.find((item) => item.id === passSelect.value);
      timeLabel.textContent = pass ? `${pass.satellite} · ${stamp(Date.parse(pass.start_utc) / 1000)}`
        : `H122 · ${day.date_utc} UTC · dienas pēdējie pārlidojumi`;
      meta.textContent = `Atjaunots ${index.updated_at_utc.replace("T", " ").replace("Z", " UTC")} · ${selected.size.toLocaleString("lv-LV")} novēroti punkti`;
      note.textContent = "H122 sākotnējie Fibonacci režģa punkti ar 6,25 km paraugošanas soli (faktiskā telpiskā izšķirtspēja ap 15 km). Magenta apmale: produkta kvalitātes filtrs liedz salīdzinājumu ar klimatoloģiju. Tukšs punkts: NoData." +
        (climate ? ` Klimatoloģija: H129, 2007–2024, ±15 dienas, tikai derīgi novērojumi; atjaunota ${index.climatology_updated_at_utc || "nav zināms"}.`
          : climateError ? ` H129 klimatoloģijas kļūda: ${climateError}. H122 novērojumi ir pieejami.`
            : " H129 klimatoloģija vēl nav publicēta; anomāliju un percentiļu kartes nav pieejamas.");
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
      const dayIndex = calendarIndex(day.date_utc), mean = stat(selectedPoint, dayIndex, 0);
      cellMeta.textContent = `${observation ? stamp(observation.seconds) + " · " : ""}${quality}` +
        (mean === null ? "" : ` · H129 vidējais ${number.format(mean)} %`);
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
        if (climate) {
          const samples = index.days.map((entry) => {
            const calendar = calendarIndex(entry.date), count = stat(location, calendar, 6);
            if (count === null || count < 20) return null;
            const seconds = Date.parse(entry.date + "T12:00:00Z") / 1000;
            return { seconds, mean: stat(location, calendar, 0), p10: stat(location, calendar, 2),
              p25: stat(location, calendar, 3), p75: stat(location, calendar, 4), p90: stat(location, calendar, 5) };
          }).filter(Boolean);
          for (const [low, high, color] of [["p10", "p90", "#dceae6"], ["p25", "p75", "#b8d7ce"]]) {
            for (let i = 1; i < samples.length; i++) {
              const a = samples[i - 1], b = samples[i];
              if (!Number.isFinite(a[low]) || !Number.isFinite(b[low]) ||
                  b.seconds - a.seconds > 2 * 86400) continue;
              chart.append(node("polygon", { points: `${x(a.seconds)},${y(a[low])} ${x(b.seconds)},${y(b[low])} ${x(b.seconds)},${y(b[high])} ${x(a.seconds)},${y(a[high])}`,
                fill: color }));
            }
          }
          for (let i = 1; i < samples.length; i++) {
            const a = samples[i - 1], b = samples[i];
            if (!Number.isFinite(a.mean) || !Number.isFinite(b.mean) || b.seconds - a.seconds > 2 * 86400) continue;
            chart.append(node("line", { x1: x(a.seconds), y1: y(a.mean), x2: x(b.seconds), y2: y(b.mean), stroke: "#315d9b", "stroke-width": 1.8 }));
          }
        }
        for (const obs of observed) chart.append(node("circle", {
          cx: x(obs.seconds), cy: y(obs.value), r: obs.valid ? 2.4 : 2,
          fill: obs.valid ? "#22589a" : "#db3d61",
        }));
        chartMeta.textContent = `${observed.length} īsti novērojumi kopš ${index.first_date} · zilie derīgi, sarkanie ar kvalitātes karodziņu` +
          (climate ? " · fons: P10–P90 un P25–P75, līnija: H129 vidējais" : " · H129 klimatoloģija vēl nav pieejama");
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
        if (next.product !== "H122" || newPoints.product !== "H122/H129" || !newPoints.points.length) {
          throw new Error("H122 punktu datu formāts nav derīgs");
        }
        if (sequence !== loadSequence || !active) return;
        index = next;
        points = newPoints;
        createCircles();
        dateSelect.replaceChildren(...index.days.slice().reverse().map((entry) => new Option(entry.date, entry.date)));
        dateSelect.value = index.latest_date;
        climate = null;
        climateError = null;
        if (index.climatology_available) {
          try {
            const [metadataResponse, dataResponse] = await Promise.all([
              fetch("data/ascat625/climatology.json", { cache: "no-store" }),
              fetch("data/ascat625/climatology.bin.gz", { cache: "no-store" }),
            ]);
            if (!metadataResponse.ok || !dataResponse.ok) throw new Error("klimatoloģijas faili nav pieejami");
            const metadata = await metadataResponse.json();
            const buffer = await new Response(dataResponse.body.pipeThrough(new DecompressionStream("gzip"))).arrayBuffer();
            if (metadata.product !== "H129" || metadata.days !== 366 ||
                buffer.byteLength !== metadata.points.length * 366 * 14) throw new Error("datu formāts nav derīgs");
            climate = { lookup: new Map(metadata.points.map((id, i) => [id, i])),
              pointCount: metadata.points.length, view: new DataView(buffer) };
          } catch (error) {
            climateError = error.message;
          }
        }
        for (const option of metricSelect.options) option.disabled = !climate && option.value !== "current";
        metricSelect.value = "current";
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
    metricSelect.addEventListener("change", () => { render(); renderChart(); });
    setInterval(() => { if (active) load(); }, 15 * 60 * 1000);
    return { activate };
  }
  window.KiriAscat625 = { create };
})();
