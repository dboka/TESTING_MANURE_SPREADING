(function () {
  const hourMs = 3600000;
  const stamp = new Intl.DateTimeFormat("lv-LV", { timeZone: "Europe/Riga",
    day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" });
  const number = new Intl.NumberFormat("lv-LV", { maximumFractionDigits: 1 });
  const colors = ["#fff", "#bfdff1", "#67b2d9", "#3177bd", "#1e4188"];
  const toHour = value => new Date(Math.floor(Date.parse(value) / hourMs) * hourMs).toISOString().replace(".000Z", "Z");

  function colorBin(value) {
    return !Number.isInteger(value) || value <= 0 ? 0 : value < 5 ? 1 : value < 20 ? 2 : value < 50 ? 3 : 4;
  }
  function valid(data, grid) {
    if (data.parameter !== "tp" || data.unit !== "0.1 mm" ||
        data.point_layout_hash !== grid.point_layout_hash || !grid.cells?.length ||
        !grid.cells.every(row => row[1] >= 0 && row[1] < data.point_count)) {
      throw new Error("Nokrišņu prognozes dati neatbilst režģim");
    }
    if (!data.hours || !data.hourly_points) return false;
    if (!data.hours.length || data.hourly_points.length !== data.point_count ||
        data.hours.some((hour, i) => !Number.isFinite(Date.parse(hour)) || (i > 0 && Date.parse(hour) - Date.parse(data.hours[i - 1]) !== hourMs)) ||
        !data.hourly_points.every(row => row.length === data.hours.length && row.every(value => Number.isInteger(value) && value >= 0))) {
      throw new Error("Nederīga nokrišņu stundu prognoze");
    }
    return true;
  }

  function create(map, createLayer) {
    const get = id => document.getElementById(`precipitation${id}`);
    const toggle = get("Toggle"), slider = get("TimeSlider"), time = get("TimeLabel");
    const extent = get("TimeExtent"), meta = get("Meta"), warning = get("Warning");
    const legend = get("Legend"), cell = get("Cell");
    const pane = map.createPane("precipitationPane");
    pane.style.zIndex = 395;
    pane.style.pointerEvents = "none";
    let active = false, forecast, geometry, lookup, layer, selectedId, loadedAt = 0;
    let reference = toHour(new Date().toISOString()), historical = false, selectedIndex = -1;
    let serial = 0, pending, operationalBundle = false, sourcesPromise;

    function removeLayer() { if (layer && map.hasLayer(layer)) map.removeLayer(layer); }
    function unavailable(message) {
      removeLayer(); selectedIndex = -1; slider.disabled = true;
      time.textContent = "Nav stundu prognozes šim laikam"; extent.textContent = "";
      meta.textContent = ""; legend.replaceChildren();
      warning.textContent = message; warning.hidden = !message; renderCell();
    }
    async function read(path, compressed = false) {
      const response = await fetch(path, { cache: "no-cache" });
      if (!response.ok) throw new Error("Prognoze nav pieejama");
      return compressed ? new Response(response.body.pipeThrough(new DecompressionStream("gzip"))).json() : response.json();
    }
    async function historicalForecast(at) {
      if (!sourcesPromise) sourcesPromise = read("data/forecast_history/index.json").catch(error => { sourcesPromise = undefined; throw error; });
      const sources = (await sourcesPromise).snapshots.filter(item => item.forecasts.precipitation && Date.parse(item.captured_at_utc) <= Date.parse(at))
        .sort((a, b) => Date.parse(b.captured_at_utc) - Date.parse(a.captured_at_utc));
      for (const source of sources) {
        if (Date.parse(at) - Date.parse(source.forecasts.precipitation.issue_utc) > 12 * hourMs) continue;
        const data = await read(`data/forecast_history/${source.forecasts.precipitation.path}`, true);
        if (data.hours?.includes(at) && Date.parse(data.issued_at_utc) <= Date.parse(at)) return data;
      }
      throw new Error("Šim arhīva laikam stundu nokrišņu prognoze nav saglabāta.");
    }
    async function refresh() {
      if (operationalBundle) { configure(); return; }
      const key = `${historical}:${reference}`;
      if (pending?.key === key) return pending.promise;
      const request = serial;
      time.textContent = "Ielādē nokrišņu prognozi…";
      const promise = (async () => {
        try {
          const next = historical ? await historicalForecast(reference) : await read("data/precipitation/forecast.json");
          const grid = geometry?.point_layout_hash === next.point_layout_hash ? geometry : await read(next.geometry_path);
          if (request !== serial) return;
          forecast = next; geometry = grid;
          lookup = new Map(grid.cells.map(row => [String(row[0]), row[1]])); loadedAt = Date.now();
          if (!valid(next, grid)) throw new Error("Šajā datu versijā saglabātas tikai periodu summas; stundu prognozes nav.");
          configure();
        } catch (error) { if (request === serial) unavailable(error.message); }
        finally { if (pending?.key === key) pending = undefined; }
      })();
      pending = { key, promise }; return promise;
    }
    function configure() {
      if (!forecast || !geometry || !valid(forecast, geometry)) {
        unavailable("Šim arhīvam stundu nokrišņu prognoze nav saglabāta."); return;
      }
      const first = forecast.hours.indexOf(reference);
      if (first < 0) { unavailable("Izvēlētā stunda ir ārpus pieejamās nokrišņu prognozes."); return; }
      const last = historical ? first : Math.min(forecast.hours.length - 1, first + 59);
      if (selectedIndex < first || selectedIndex > last) selectedIndex = first;
      slider.min = String(first); slider.max = String(last); slider.value = String(selectedIndex); slider.disabled = first === last;
      extent.textContent = `${stamp.format(new Date(forecast.hours[first]))} — ${stamp.format(new Date(forecast.hours[last]))}`;
      meta.textContent = `LVĢMC · izdošana ${stamp.format(new Date(forecast.issued_at_utc))}`;
      const age = ((historical ? Date.parse(reference) : Date.now()) - Date.parse(forecast.issued_at_utc)) / hourMs;
      warning.textContent = age > 12 ? "Prognozes avots ir novecojis." : ""; warning.hidden = !warning.textContent; render();
    }
    function render() {
      if (!forecast?.hours?.[selectedIndex] || !geometry) return;
      const at = forecast.hours[selectedIndex];
      time.textContent = stamp.format(new Date(at)).replace(/:(\d{2})$/, ".$1"); slider.setAttribute("aria-valuetext", time.textContent);
      const bins = Uint8Array.from(geometry.cells, row => colorBin(forecast.hourly_points[row[1]][selectedIndex]));
      if (layer?.cells === geometry.cells && layer.options.cellBins?.length === bins.length) {
        layer.options.cellBins = bins; if (layer.fallback) layer.fallback.options.cellBins = bins; layer.setHour(selectedIndex);
      } else {
        removeLayer(); const Layer = createLayer(geometry.cells, [], selectedIndex, { mode: "precipitation", pane: "precipitationPane", cellBins: bins }); layer = new Layer();
      }
      if (active && toggle.checked && !map.hasLayer(layer)) layer.addTo(map);
      legend.replaceChildren(...["0 mm", "0,1–0,4", "0,5–1,9", "2–4,9", "≥5 mm"].map((label, index) => {
        const item = document.createElement("span"), swatch = document.createElement("i"); swatch.style.background = colors[index];
        if (!index) swatch.style.border = "1px solid #ccd7ca";
        item.append(swatch, document.createTextNode(label)); return item;
      })); renderCell();
    }
    function renderCell() {
      cell.hidden = !active || !selectedId;
      if (cell.hidden) return;
      const point = lookup?.get(String(selectedId));
      const value = selectedIndex < 0 || point === undefined ? undefined : forecast?.hourly_points?.[point]?.[selectedIndex];
      cell.textContent = value === undefined ? "Šai stundai nokrišņu prognoze nav pieejama."
        : `${stamp.format(new Date(forecast.hours[selectedIndex]))} · nokrišņi ${number.format(value / 10)} mm stundā.`;
    }
    slider.addEventListener("input", () => { selectedIndex = Number(slider.value); render(); });
    toggle.addEventListener("change", () => { if (!toggle.checked) removeLayer(); else if (active) configure(); });
    return {
      async setArchive(bundle) {
        ++serial; operationalBundle = !!bundle; forecast = undefined; selectedIndex = -1; removeLayer();
        if (bundle) {
          historical = true; reference = toHour(bundle.capturedAt); forecast = bundle.forecast; geometry = bundle.geometry;
          lookup = new Map(geometry.cells.map(row => [String(row[0]), row[1]])); if (active) configure();
        }
      },
      setReference(at, archived) {
        const next = toHour(at);
        if (reference === next && historical === archived) return;
        reference = next; historical = archived; selectedIndex = -1;
        if (!operationalBundle) { ++serial; forecast = undefined; removeLayer(); }
        if (active) refresh();
      },
      activate(value) {
        const changed = active !== value; active = value;
        if (!active) removeLayer();
        else {
          toggle.checked = true;
          if (!forecast || Date.now() - loadedAt > 10 * 60000) refresh();
          else if (changed) configure(); else if (layer && !map.hasLayer(layer)) layer.addTo(map);
        } renderCell();
      },
      selectCell(id) { selectedId = id; renderCell(); },
    };
  }
  const api = { create, valid, colorBin, toHour };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  if (typeof window !== "undefined") window.KiriPrecipitation = api;
})();
