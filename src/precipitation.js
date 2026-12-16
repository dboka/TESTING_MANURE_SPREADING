(function () {
  const stamp = (value) => new Date(value).toLocaleString("lv-LV", {
    timeZone: "Europe/Riga", day: "2-digit", month: "2-digit", year: "numeric",
    hour: "2-digit", minute: "2-digit",
  });
  const number = new Intl.NumberFormat("lv-LV", { maximumFractionDigits: 1 });
  const colors = ["#bfdff1", "#67b2d9", "#3177bd", "#1e4188"];

  function create(map, createLayer) {
    const toggle = document.querySelector("#precipitationToggle");
    const period = document.querySelector("#precipitationPeriod");
    const meta = document.querySelector("#precipitationMeta");
    const warning = document.querySelector("#precipitationWarning");
    const legend = document.querySelector("#precipitationLegend");
    const cell = document.querySelector("#precipitationCell");
    const pane = map.createPane("precipitationPane");
    pane.style.zIndex = 395;
    pane.style.pointerEvents = "none";
    let active = false, forecast, geometry, lookup, layer, selectedId, loadedAt = 0, lastStatus = {};
    let pending, archived = false, archivedAt = null;

    function valid(data, grid) {
      if (data.parameter !== "tp" || data.unit !== "0.1 mm" ||
          JSON.stringify(data.periods_hours) !== "[24,48,72,120]" ||
          data.points.length !== data.point_count ||
          data.point_layout_hash !== grid.point_layout_hash ||
          !grid.cells?.length || !grid.cells.every((row) => row[1] >= 0 && row[1] < data.point_count) ||
          !data.points.every((row) => row.length === 4 &&
            row.every((value) => Number.isInteger(value) && value >= 0))) {
        throw new Error("Nokrišņu prognozes dati neatbilst režģim");
      }
    }
    async function refresh() {
      if (archived) return;
      if (pending) return pending;
      pending = (async () => {
        try {
          const response = await fetch("data/precipitation/forecast.json", { cache: "no-store" });
          if (!response.ok) throw new Error(`HTTP ${response.status}`);
          const next = await response.json();
          let nextGrid = geometry;
          if (!nextGrid || nextGrid.point_layout_hash !== next.point_layout_hash) {
            const gridResponse = await fetch(next.geometry_path);
            if (!gridResponse.ok) throw new Error(`Režģis: HTTP ${gridResponse.status}`);
            nextGrid = await gridResponse.json();
          }
          valid(next, nextGrid);
          const statusResponse = await fetch("data/precipitation/status.json", { cache: "no-store" });
          const status = statusResponse.ok ? await statusResponse.json() : {};
          forecast = next;
          geometry = nextGrid;
          lookup = new Map(geometry.cells.map((row) => [String(row[0]), row[1]]));
          loadedAt = Date.now();
          lastStatus = status;
          render();
        } catch (error) {
          warning.textContent = forecast
            ? `Atjaunošana neizdevās; rāda pēdējo derīgo prognozi. ${error.message}`
            : `Nokrišņu prognozi neizdevās ielādēt: ${error.message}`;
          warning.hidden = false;
          toggle.disabled = !forecast;
          if (forecast) renderCell();
        } finally { pending = undefined; }
      })();
      return pending;
    }
    function render() {
      if (!forecast || !geometry) return;
      const index = forecast.periods_hours.indexOf(Number(period.value));
      if (index < 0) return;
      const bins = new Uint8Array(geometry.cells.length);
      for (let i = 0; i < bins.length; i++) {
        const value = forecast.points[geometry.cells[i][1]][index];
        bins[i] = value <= 0 ? 0 : value < 50 ? 1 : value < 150 ? 2 : value < 300 ? 3 : 4;
      }
      if (layer && map.hasLayer(layer)) map.removeLayer(layer);
      const Layer = createLayer(geometry.cells, [], 0,
        { mode: "precipitation", pane: "precipitationPane", cellBins: bins });
      layer = new Layer();
      if (active && toggle.checked) layer.addTo(map);
      const end = new Date(Date.parse(forecast.start_utc) + Number(period.value) * 3600000).toISOString();
      meta.textContent = `Periods ${stamp(forecast.start_utc)}–${stamp(end)} · Izdošana (datnes laiks) ${stamp(forecast.issued_at_utc)} · Atjaunināts ${stamp(forecast.updated_at_utc)}`;
      const evaluated = archivedAt ? Date.parse(archivedAt) : Date.now();
      const age = (evaluated - Date.parse(forecast.issued_at_utc)) / 3600000;
      const stale = age > 12 || evaluated > Date.parse(forecast.start_utc) + 3600000;
      warning.textContent = lastStatus.ok === false
        ? `Pēdējā atjaunošana neizdevās (${stamp(lastStatus.attempted_at_utc)}); rāda pēdējo derīgo prognozi. ${lastStatus.message || ""}`
        : stale ? `Prognoze novecojusi (${number.format(Math.max(0, age))} h kopš izdošanas); periods sākas pagātnē.` : "";
      warning.hidden = !warning.textContent;
      legend.replaceChildren(...["0,1–4,9 mm", "5–14,9 mm", "15–29,9 mm", "≥30 mm"].map((label, i) => {
        const item = document.createElement("span");
        const swatch = document.createElement("i");
        swatch.style.background = colors[i];
        item.append(swatch, document.createTextNode(label));
        return item;
      }));
      renderCell();
    }
    function renderCell() {
      cell.hidden = !active || !toggle.checked || !selectedId;
      if (cell.hidden) return;
      const point = lookup?.get(String(selectedId));
      const value = point === undefined ? undefined : forecast.points[point][forecast.periods_hours.indexOf(Number(period.value))];
      cell.textContent = value === undefined ? "Šai šūnai nokrišņu prognoze nav pieejama."
        : `Nokrišņi šūnā ${selectedId}: ${number.format(value / 10)} mm nākamajās ${period.value} h no norādītā perioda sākuma.`;
    }
    toggle.addEventListener("change", () => {
      if (toggle.checked) {
        const ifs = document.querySelector("#ifsToggle");
        if (ifs.checked) {
          ifs.checked = false;
          ifs.dispatchEvent(new Event("change"));
        }
        const hsaf = document.querySelector("#moistureToggle");
        if (hsaf.checked) {
          hsaf.checked = false;
          hsaf.dispatchEvent(new Event("change"));
        }
      }
      if (toggle.checked && (!forecast || Date.now() - loadedAt > 10 * 60_000)) refresh();
      if (layer) {
        if (active && toggle.checked) layer.addTo(map);
        else if (map.hasLayer(layer)) map.removeLayer(layer);
      }
      renderCell();
    });
    period.addEventListener("change", () => render());
    setInterval(() => {
      if (active && toggle.checked) {
        if (Date.now() - loadedAt > 10 * 60_000) refresh();
      }
    }, 60_000);
    return {
      async setArchive(bundle) {
        archived = !!bundle;
        archivedAt = bundle?.capturedAt || null;
        if (bundle) {
          valid(bundle.forecast, bundle.geometry);
          forecast = bundle.forecast;
          geometry = bundle.geometry;
          lookup = new Map(geometry.cells.map((row) => [String(row[0]), row[1]]));
          lastStatus = { ok: true };
          loadedAt = Date.now();
          render();
        } else {
          forecast = undefined;
          await refresh();
        }
      },
      activate(value) {
        active = value;
        if (active && toggle.checked && (!forecast || Date.now() - loadedAt > 10 * 60_000)) refresh();
        if (layer) {
          if (active && toggle.checked) layer.addTo(map);
          else if (map.hasLayer(layer)) map.removeLayer(layer);
        }
        renderCell();
      },
      selectCell(id) { selectedId = id; renderCell(); },
    };
  }
  window.KiriPrecipitation = { create };
})();
