(function () {
  const halfWorld = 20037508.342789244;
  const world = 2 * halfWorld;
  const colors = [null, "rgba(174,217,243,.76)", "rgba(105,111,205,.82)",
    "rgba(56,94,179,.86)", "rgba(34,56,117,.9)"];
  const riskColors = [null, "rgba(199,56,51,.82)", "rgba(240,133,41,.82)",
    "rgba(217,237,219,.78)", "rgba(145,158,158,.72)"];
  const thermalColors = [null, "rgba(36,134,83,.86)", "rgba(133,201,235,.87)",
    "rgba(29,65,136,.91)", "rgba(245,207,74,.86)", "rgba(201,49,47,.90)", "rgba(124,133,141,.81)"];
  const frostColors = [null, "rgba(41,69,143,.84)", "rgba(99,176,217,.82)",
    "rgba(240,232,179,.76)", "rgba(240,184,105,.74)"];
  const moistureColors = [null, "rgba(232,222,170,.82)", "rgba(153,205,177,.82)",
    "rgba(69,155,166,.84)", "rgba(34,88,154,.88)", "rgba(219,61,97,.95)"];
  const precipitationColors = [null, "rgba(191,224,241,.78)", "rgba(103,178,217,.82)",
    "rgba(49,119,189,.86)", "rgba(30,65,136,.9)"];
  const ifsColors = [null, "rgba(217,180,118,.86)", "rgba(232,220,157,.85)",
    "rgba(148,205,177,.85)", "rgba(69,155,166,.86)", "rgba(34,88,154,.9)"];

  function colorBin(tenths) {
    if (!Number.isFinite(tenths) || tenths <= 0) return 0;
    if (tenths < 20) return 1;
    if (tenths < 50) return 2;
    if (tenths < 100) return 3;
    return 4;
  }

  function createLayer(cells, points, hourIndex, options = {}) {
    return L.Layer.extend({
      initialize() {
        this.cells = cells;
        this.points = points;
        this.hourIndex = hourIndex;
        this.options = options;
        this.frame = 0;
      },
      onAdd(map) {
        this.map = map;
        this.canvas = L.DomUtil.create("canvas", "snow-canvas", map.getPane(this.options.pane || "snowPane"));
        map.on("moveend zoomend resize", this.redraw, this);
        this.redraw();
      },
      onRemove(map) {
        map.off("moveend zoomend resize", this.redraw, this);
        if (this.frame) cancelAnimationFrame(this.frame);
        this.frame = 0;
        this.canvas.remove();
      },
      setHour(index) {
        this.hourIndex = index;
        this.redraw();
      },
      redraw() {
        if (this.frame) return;
        this.frame = requestAnimationFrame(() => {
          this.frame = 0;
          this.draw();
        });
      },
      draw() {
        const renderStarted = performance.now();
        const map = this.map;
        if (!map || !this.canvas) return;
        const size = map.getSize();
        const dpr = Math.min(window.devicePixelRatio || 1, 2);
        const canvas = this.canvas;
        canvas.width = Math.ceil(size.x * dpr);
        canvas.height = Math.ceil(size.y * dpr);
        canvas.style.width = `${size.x}px`;
        canvas.style.height = `${size.y}px`;
        L.DomUtil.setPosition(canvas, map.containerPointToLayerPoint([0, 0]));
        const context = canvas.getContext("2d", { alpha: true });
        context.setTransform(dpr, 0, 0, dpr, 0, 0);
        context.clearRect(0, 0, size.x, size.y);

        const scale = 256 * 2 ** map.getZoom() / world;
        const origin = map.getPixelBounds().min;
        const left = origin.x / scale - halfWorld;
        const right = (origin.x + size.x) / scale - halfWorld;
        const top = halfWorld - origin.y / scale;
        const bottom = halfWorld - (origin.y + size.y) / scale;
        const mode = this.options.mode;
        const maxBin = mode === "thermal" ? 6 : ["moisture", "ifs"].includes(mode) ? 5 : 4;
        const paths = [null, ...Array.from({ length: maxBin }, () => new Path2D())];
        // The IFS canvas reserve uses pixel rectangles at overview zooms. A 1 km
        // square is only about a pixel there; a 60k-polygon Path2D fill can stall
        // browsers without WebGL for several seconds.
        const ifsOverview = this.options.mode === "ifs" && map.getZoom() <= 9;
        let lastOverviewBin = 0;
        const riskBins = this.options.mode === "risk" && !this.options.cellBins
          ? this.points.map((point) => window.KiriRisk.evaluatePoint(point[2], this.options.forecast,
            this.options.config, this.hourIndex).bin) : null;
        let visible = 0;

        for (let cellIndex = 0; cellIndex < this.cells.length; cellIndex++) {
          const cell = this.cells[cellIndex];
          const value = this.points[cell[1]]?.[2]?.[this.hourIndex];
          const bin = this.options.cellBins?.[cellIndex] ?? (riskBins ? riskBins[cell[1]] : colorBin(value));
          if (!bin) continue;
          const minX = Math.min(cell[2], cell[4], cell[6], cell[8]);
          const maxX = Math.max(cell[2], cell[4], cell[6], cell[8]);
          const minY = Math.min(cell[3], cell[5], cell[7], cell[9]);
          const maxY = Math.max(cell[3], cell[5], cell[7], cell[9]);
          if (maxX < left || minX > right || maxY < bottom || minY > top) continue;
          if (ifsOverview) {
            if (bin !== lastOverviewBin) {
              context.fillStyle = ifsColors[bin];
              lastOverviewBin = bin;
            }
            const x = (minX + halfWorld) * scale - origin.x;
            const y = (halfWorld - maxY) * scale - origin.y;
            context.fillRect(x, y, Math.max(1, (maxX - minX) * scale),
              Math.max(1, (maxY - minY) * scale));
            visible++;
            continue;
          }
          const path = paths[bin];
          path.moveTo((cell[2] + halfWorld) * scale - origin.x, (halfWorld - cell[3]) * scale - origin.y);
          for (let vertex = 4; vertex <= 8; vertex += 2) {
            path.lineTo((cell[vertex] + halfWorld) * scale - origin.x,
              (halfWorld - cell[vertex + 1]) * scale - origin.y);
          }
          path.closePath();
          visible++;
        }
        for (let bin = 1; !ifsOverview && bin <= maxBin; bin++) {
          context.fillStyle = this.options.mode === "risk" ? riskColors[bin]
            : this.options.mode === "thermal" ? thermalColors[bin]
              : this.options.mode === "frost" ? frostColors[bin]
              : this.options.mode === "moisture" ? moistureColors[bin]
                : this.options.mode === "ifs" ? ifsColors[bin]
                : this.options.mode === "precipitation" ? precipitationColors[bin] : colors[bin];
          context.fill(paths[bin]);
          if (map.getZoom() >= 10) {
            context.lineWidth = 0.5;
            context.strokeStyle = "rgba(34,65,112,.25)";
            context.stroke(paths[bin]);
          }
        }
        this.lastVisibleCellCount = visible;
        canvas.dataset.renderMs = (performance.now() - renderStarted).toFixed(1);
        canvas.dataset.visibleCells = String(visible);
      },
    });
  }

  const api = { colorBin, createLayer };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  if (typeof window !== "undefined") window.KiriSnowMap = api;
})();
