(function () {
  const $ = (selector) => document.querySelector(selector);
  const colors = [null, "rgba(217,180,118,.86)", "rgba(232,220,157,.85)",
    "rgba(148,205,177,.85)", "rgba(69,155,166,.86)", "rgba(34,88,154,.9)"];
  const legendLabels = ["<10 %", "10–19,9 %", "20–29,9 %", "30–39,9 %", "≥40 %"];
  const number = new Intl.NumberFormat("lv-LV", { maximumFractionDigits: 1 });
  const stamp = (value) => value ? new Date(value).toLocaleString("lv-LV", {
    timeZone: "Europe/Riga", day: "2-digit", month: "2-digit", year: "numeric",
    hour: "2-digit", minute: "2-digit",
  }) : "—";
  const halfWorld = 20037508.342789244;
  const world = 2 * halfWorld;

  function drawChart(svg, values, steps) {
    svg.replaceChildren();
    const ns = "http://www.w3.org/2000/svg";
    const element = (name, attributes) => {
      const node = document.createElementNS(ns, name);
      for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
      return node;
    };
    const x = (index) => 25 + index * 265 / (values.length - 1);
    const y = (value) => 108 - value * .84;
    for (const axis of [0, 25, 50, 75, 100]) {
      svg.append(element("line", { x1: 25, x2: 291, y1: y(axis), y2: y(axis),
        stroke: "#d8e3de", "stroke-width": 1 }));
      const tick = element("text", { x: 2, y: y(axis) + 3, fill: "#596b60", "font-size": 9 });
      tick.textContent = String(axis);
      svg.append(tick);
    }
    const line = element("path", { fill: "none", stroke: "#22589a", "stroke-width": 2.2 });
    let path = "", drawing = false;
    values.forEach((value, index) => {
      if (value < 0) { drawing = false; return; }
      path += `${drawing ? "L" : "M"}${x(index).toFixed(1)},${y(value / 10).toFixed(1)}`;
      drawing = true;
    });
    line.setAttribute("d", path);
    svg.append(line);
    values.forEach((value, index) => {
      if (value < 0) return;
      svg.append(element("circle", { cx: x(index), cy: y(value / 10), r: 1.8,
        fill: "#22589a" }));
    });
    for (const index of [0, 8, 16, 24]) {
      const tick = element("text", { x: x(index) - 5, y: 126, fill: "#596b60", "font-size": 9 });
      tick.textContent = `${steps[index]}h`;
      svg.append(tick);
    }
  }

  function pointInRing(x, y, ring) {
    let inside = false;
    for (let i = 0, j = ring.length - 2; i < ring.length; j = i, i += 2) {
      const yi = ring[i + 1], yj = ring[j + 1];
      if ((yi > y) !== (yj > y) && x < (ring[j] - ring[i]) * (y - yi) / (yj - yi) + ring[i]) inside = !inside;
    }
    return inside;
  }

  function create(map, modelStatus) {
    const toggle = $("#ifsToggle"), slider = $("#ifsSlider"), time = $("#ifsTime");
    const meta = $("#ifsMeta"), warning = $("#ifsWarning"), legend = $("#ifsLegend");
    const cell = $("#ifsCell"), title = $("#ifsCellTitle"), chart = $("#ifsChart");
    const chartMeta = $("#ifsChartMeta");
    const pane = map.createPane("ifsPane");
    pane.style.zIndex = 397;
    pane.style.pointerEvents = "none";
    legend.replaceChildren(...legendLabels.map((label, index) => {
      const item = document.createElement("span"), swatch = document.createElement("i");
      swatch.style.background = colors[index + 1];
      item.append(swatch, document.createTextNode(label));
      return item;
    }));
    let active = false, forecast, grid, lookup, layer, selectedId, loadedAt = 0, pending, lastStatus;
    let edgePopup;

    const CanvasLayer = L.Layer.extend({
      onAdd() {
        this.canvas = L.DomUtil.create("canvas", "snow-canvas", pane);
        map.on("moveend zoomend resize", this.redraw, this);
        this.redraw();
      },
      onRemove() {
        map.off("moveend zoomend resize", this.redraw, this);
        if (this.frame) cancelAnimationFrame(this.frame);
        this.frame = 0;
        this.canvas.remove();
      },
      redraw() {
        if (this.frame) return;
        this.frame = requestAnimationFrame(() => { this.frame = 0; this.draw(); });
      },
      draw() {
        const size = map.getSize(), dpr = Math.min(window.devicePixelRatio || 1, 2);
        this.canvas.width = Math.ceil(size.x * dpr);
        this.canvas.height = Math.ceil(size.y * dpr);
        this.canvas.style.width = `${size.x}px`;
        this.canvas.style.height = `${size.y}px`;
        L.DomUtil.setPosition(this.canvas, map.containerPointToLayerPoint([0, 0]));
        const context = this.canvas.getContext("2d", { alpha: true });
        context.setTransform(dpr, 0, 0, dpr, 0, 0);
        const scale = 256 * 2 ** map.getZoom() / world;
        const origin = map.getPixelBounds().min;
        const left = origin.x / scale - halfWorld, right = (origin.x + size.x) / scale - halfWorld;
        const top = halfWorld - origin.y / scale, bottom = halfWorld - (origin.y + size.y) / scale;
        const paths = [null, new Path2D(), new Path2D(), new Path2D(), new Path2D(), new Path2D()];
        const values = forecast.values_tenths_percent[Number(slider.value)];
        for (const row of grid.cells) {
          const value = values[row[1]];
          if (value < 0) continue;
          const bin = value < 100 ? 1 : value < 200 ? 2 : value < 300 ? 3 : value < 400 ? 4 : 5;
          const bounds = row[3];
          if (bounds[2] < left || bounds[0] > right || bounds[3] < bottom || bounds[1] > top) continue;
          const path = paths[bin];
          for (const ring of row[2]) {
            path.moveTo((ring[0] + halfWorld) * scale - origin.x, (halfWorld - ring[1]) * scale - origin.y);
            for (let i = 2; i < ring.length; i += 2) {
              path.lineTo((ring[i] + halfWorld) * scale - origin.x,
                (halfWorld - ring[i + 1]) * scale - origin.y);
            }
            path.closePath();
          }
        }
        for (let bin = 1; bin <= 5; bin++) {
          context.fillStyle = colors[bin];
          context.fill(paths[bin], "evenodd");
          if (map.getZoom() >= 11) {
            context.lineWidth = .5;
            context.strokeStyle = "rgba(34,65,112,.25)";
            context.stroke(paths[bin]);
          }
        }
      },
    });

    function validate(next, nextGrid) {
      if (next.model !== "IFS" || next.parameter !== "vsw" || next.levelist !== 1 ||
          next.source_resolution_degrees !== .1 || next.unit !== "0.1 volumetric percent" ||
          next.grid_hash !== nextGrid.grid_hash || next.point_count !== nextGrid.points.length ||
          nextGrid.cells.length !== nextGrid.cell_count || nextGrid.border_only_cell_count < 100 ||
          next.steps_hours.length !== 25 || next.steps_hours.some((step, index) => step !== index * 3) ||
          next.values_tenths_percent.length !== 25 ||
          next.values_tenths_percent.some((row) => row.length !== next.point_count ||
            row.some((value) => !Number.isInteger(value) || value < -1 || value > 1000))) {
        throw new Error("IFS datu formāts vai robežu režģis nav derīgs");
      }
    }
    async function refresh() {
      if (pending) return pending;
      pending = (async () => {
        try {
          const response = await fetch("data/ifs/forecast.json", { cache: "no-store" });
          if (!response.ok) throw new Error(`HTTP ${response.status}`);
          const next = await response.json();
          let nextGrid = grid;
          if (!nextGrid || nextGrid.grid_hash !== next.grid_hash) {
            const gridResponse = await fetch(next.grid_path);
            if (!gridResponse.ok) throw new Error(`Režģis: HTTP ${gridResponse.status}`);
            nextGrid = await gridResponse.json();
            nextGrid.cells.forEach((row) => {
              const flat = row[2].flat();
              const xs = flat.filter((_, i) => i % 2 === 0), ys = flat.filter((_, i) => i % 2 === 1);
              row[3] = [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
            });
          }
          validate(next, nextGrid);
          const statusResponse = await fetch("data/ifs/status.json", { cache: "no-store" });
          lastStatus = statusResponse.ok ? await statusResponse.json() : null;
          const changed = !forecast || forecast.cycle_utc !== next.cycle_utc;
          forecast = next; grid = nextGrid;
          lookup = new Map(grid.cells.map((row) => [String(row[0]), row[1]]));
          if (changed) slider.value = Math.max(0, Math.min(24,
            Math.round((Date.now() - Date.parse(next.cycle_utc)) / 10800000)));
          slider.disabled = false;
          loadedAt = Date.now();
          warning.hidden = true;
          render();
        } catch (error) {
          warning.textContent = forecast ? `Atjaunošana neizdevās; rāda pēdējo derīgo prognozi. ${error.message}`
            : `IFS prognozi neizdevās ielādēt: ${error.message}`;
          warning.hidden = false;
          if (!forecast) meta.textContent = "IFS prognoze nav pieejama.";
        } finally { pending = undefined; }
      })();
      return pending;
    }
    function render() {
      if (!forecast || !grid) return;
      if (layer && map.hasLayer(layer)) map.removeLayer(layer);
      layer = new CanvasLayer();
      if (active && toggle.checked) layer.addTo(map);
      const step = Number(slider.value);
      time.textContent = `${stamp(forecast.valid_times_utc[step])} · +${forecast.steps_hours[step]} h`;
      meta.textContent = `IFS cikls ${stamp(forecast.cycle_utc)} · atjaunots ${stamp(forecast.updated_at_utc)} · ${grid.cell_count.toLocaleString("lv-LV")} Latvijas šūnas`;
      if (lastStatus?.ok === false) {
        warning.textContent = `IFS atjaunošana neizdevās (${stamp(lastStatus.attempted_at_utc)}); redzama pēdējā derīgā prognoze. ${lastStatus.message || ""}`;
        warning.hidden = false;
      } else if (Date.now() - Date.parse(forecast.cycle_utc) > 18 * 3600000 ||
          Date.now() > Date.parse(forecast.valid_times_utc.at(-1))) {
        warning.textContent = "IFS prognoze var būt novecojusi; redzama pēdējā derīgā versija.";
        warning.hidden = false;
      }
      modelStatus.textContent = "IFS prognoze";
      renderCell();
    }
    function renderCell() {
      cell.hidden = !active || !toggle.checked || !forecast || !selectedId;
      if (cell.hidden) return;
      const point = lookup.get(String(selectedId));
      if (point === undefined) {
        title.textContent = "Šūna nav IFS attēlošanas režģī";
        chart.replaceChildren();
        return;
      }
      const values = forecast.values_tenths_percent.map((row) => row[point]);
      const value = values[Number(slider.value)];
      title.textContent = value < 0 ? "IFS: nav datu" : `IFS: ${number.format(value / 10)} % volumetriskais mitrums`;
      drawChart(chart, values, forecast.steps_hours);
      chartMeta.textContent = `0–7 cm · ${stamp(forecast.valid_times_utc[0])}–${stamp(forecast.valid_times_utc.at(-1))} · 0,1° avota režģis`;
    }
    function showEdgeCell(event) {
      if (!active || !toggle.checked || !grid || map.getZoom() < 10) return;
      const xy = L.Projection.SphericalMercator.project(event.latlng);
      for (const row of grid.cells) {
        if (row[0] >= 0) continue;
        const [minx, miny, maxx, maxy] = row[3];
        if (xy.x < minx || xy.x > maxx || xy.y < miny || xy.y > maxy) continue;
        if (!row[2].reduce((inside, ring) => inside !== pointInRing(xy.x, xy.y, ring), false)) continue;
        const values = forecast.values_tenths_percent.map((series) => series[row[1]]);
        const value = values[Number(slider.value)];
        const content = document.createElement("div");
        const heading = document.createElement("strong");
        heading.textContent = `IFS robežšūna · ${value < 0 ? "nav datu" : `${number.format(value / 10)} %`}`;
        const plot = document.createElementNS("http://www.w3.org/2000/svg", "svg");
        plot.setAttribute("viewBox", "0 0 300 130");
        plot.style.width = "300px";
        drawChart(plot, values, forecast.steps_hours);
        const description = document.createElement("div");
        description.textContent = "72 h prognoze · 0–7 cm · IFS 0,1°";
        content.append(heading, plot, description);
        edgePopup = L.popup({ maxWidth: 340 }).setLatLng(event.latlng).setContent(content).openOn(map);
        return;
      }
    }
    map.on("click", showEdgeCell);
    toggle.addEventListener("change", () => {
      if (toggle.checked) {
        for (const selector of ["#moistureToggle", "#precipitationToggle"]) {
          const other = $(selector);
          if (other.checked) { other.checked = false; other.dispatchEvent(new Event("change")); }
        }
      } else if (edgePopup) map.closePopup(edgePopup);
      if (toggle.checked && (!forecast || Date.now() - loadedAt > 10 * 60000)) refresh();
      if (layer) {
        if (active && toggle.checked && !map.hasLayer(layer)) layer.addTo(map);
        else if ((!active || !toggle.checked) && map.hasLayer(layer)) map.removeLayer(layer);
      }
      renderCell();
    });
    slider.addEventListener("input", render);
    setInterval(() => {
      if (active && toggle.checked && Date.now() - loadedAt > 10 * 60000) refresh();
    }, 60000);
    return {
      activate(value) {
        active = value;
        if (active && toggle.checked && (!forecast || Date.now() - loadedAt > 10 * 60000)) refresh();
        if (layer) {
          if (active && toggle.checked && !map.hasLayer(layer)) layer.addTo(map);
          else if ((!active || !toggle.checked) && map.hasLayer(layer)) map.removeLayer(layer);
        }
        if (!active && edgePopup) map.closePopup(edgePopup);
        renderCell();
      },
      selectCell(id) { selectedId = id; renderCell(); },
    };
  }
  window.KiriIFS = { create };
})();
