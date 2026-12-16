(function () {
  const fallbackFactory = window.KiriSnowMap.createLayer;
  const halfWorld = 20037508.342789244;
  const world = 2 * halfWorld;
  const triangles = [2, 4, 6, 2, 6, 8];

  function shader(gl, type, source) {
    const result = gl.createShader(type);
    gl.shaderSource(result, source);
    gl.compileShader(result);
    if (!gl.getShaderParameter(result, gl.COMPILE_STATUS)) {
      throw new Error(gl.getShaderInfoLog(result));
    }
    return result;
  }

  function program(gl) {
    const vertex = shader(gl, gl.VERTEX_SHADER, `
      attribute vec2 a_position;
      attribute float a_bin;
      uniform vec4 u_view;
      varying float v_bin;
      void main() {
        vec2 normalized = (a_position - u_view.xy) / (u_view.zw - u_view.xy);
        gl_Position = vec4(normalized * 2.0 - 1.0, 0.0, 1.0);
        v_bin = a_bin;
      }
    `);
    const fragment = shader(gl, gl.FRAGMENT_SHADER, `
      precision mediump float;
      varying float v_bin;
      uniform float u_mode;
      void main() {
        if (v_bin < 0.5) discard;
        if (u_mode > 5.5) {
          if (v_bin < 1.5) gl_FragColor = vec4(0.141, 0.525, 0.325, 0.86);
          else if (v_bin < 2.5) gl_FragColor = vec4(0.522, 0.788, 0.922, 0.87);
          else if (v_bin < 3.5) gl_FragColor = vec4(0.114, 0.255, 0.533, 0.91);
          else if (v_bin < 4.5) gl_FragColor = vec4(0.961, 0.812, 0.290, 0.86);
          else if (v_bin < 5.5) gl_FragColor = vec4(0.788, 0.192, 0.184, 0.90);
          else gl_FragColor = vec4(0.486, 0.522, 0.553, 0.81);
          return;
        }
        if (u_mode > 4.5) {
          if (v_bin < 1.5) gl_FragColor = vec4(0.85, 0.71, 0.46, 0.86);
          else if (v_bin < 2.5) gl_FragColor = vec4(0.91, 0.86, 0.62, 0.85);
          else if (v_bin < 3.5) gl_FragColor = vec4(0.58, 0.80, 0.69, 0.85);
          else if (v_bin < 4.5) gl_FragColor = vec4(0.27, 0.61, 0.65, 0.86);
          else gl_FragColor = vec4(0.13, 0.35, 0.60, 0.90);
          return;
        }
        if (u_mode > 3.5) {
          if (v_bin < 1.5) gl_FragColor = vec4(0.75, 0.88, 0.95, 0.78);
          else if (v_bin < 2.5) gl_FragColor = vec4(0.40, 0.70, 0.85, 0.82);
          else if (v_bin < 3.5) gl_FragColor = vec4(0.19, 0.47, 0.74, 0.86);
          else gl_FragColor = vec4(0.12, 0.25, 0.53, 0.90);
          return;
        }
        if (u_mode > 2.5) {
          if (v_bin < 1.5) gl_FragColor = vec4(0.91, 0.87, 0.67, 0.82);
          else if (v_bin < 2.5) gl_FragColor = vec4(0.60, 0.80, 0.69, 0.82);
          else if (v_bin < 3.5) gl_FragColor = vec4(0.27, 0.61, 0.65, 0.84);
          else if (v_bin < 4.5) gl_FragColor = vec4(0.13, 0.35, 0.60, 0.88);
          else gl_FragColor = vec4(0.86, 0.24, 0.38, 0.95);
          return;
        }
        if (u_mode > 1.5) {
          if (v_bin < 1.5) gl_FragColor = vec4(0.16, 0.27, 0.56, 0.84);
          else if (v_bin < 2.5) gl_FragColor = vec4(0.39, 0.69, 0.85, 0.82);
          else if (v_bin < 3.5) gl_FragColor = vec4(0.94, 0.91, 0.70, 0.76);
          else gl_FragColor = vec4(0.94, 0.72, 0.41, 0.74);
          return;
        }
        if (u_mode > 0.5) {
          if (v_bin < 1.5) gl_FragColor = vec4(0.78, 0.22, 0.20, 0.82);
          else if (v_bin < 2.5) gl_FragColor = vec4(0.94, 0.52, 0.16, 0.82);
          else if (v_bin < 3.5) gl_FragColor = vec4(0.85, 0.93, 0.86, 0.78);
          else gl_FragColor = vec4(0.57, 0.62, 0.62, 0.72);
          return;
        }
        if (v_bin < 1.5) gl_FragColor = vec4(0.68235, 0.85098, 0.95294, 0.76);
        else if (v_bin < 2.5) gl_FragColor = vec4(0.41176, 0.43529, 0.80392, 0.82);
        else if (v_bin < 3.5) gl_FragColor = vec4(0.21961, 0.36863, 0.70196, 0.86);
        else gl_FragColor = vec4(0.13333, 0.21961, 0.45882, 0.90);
      }
    `);
    const result = gl.createProgram();
    gl.attachShader(result, vertex);
    gl.attachShader(result, fragment);
    gl.linkProgram(result);
    gl.deleteShader(vertex);
    gl.deleteShader(fragment);
    if (!gl.getProgramParameter(result, gl.LINK_STATUS)) {
      throw new Error(gl.getProgramInfoLog(result));
    }
    return result;
  }

  function createLayer(cells, points, hourIndex, options = {}) {
    return L.Layer.extend({
      initialize() {
        this.cells = cells;
        this.points = points;
        this.hourIndex = hourIndex;
        this.options = options;
        this.mode = options.mode || "snow";
        this.frame = 0;
      },
      onAdd(map) {
        this.map = map;
        this.canvas = L.DomUtil.create("canvas", "snow-canvas", map.getPane(this.options.pane || "snowPane"));
        try {
          this.gl = this.canvas.getContext("webgl", {
            alpha: true, antialias: false, premultipliedAlpha: false,
          });
          if (!this.gl) throw new Error("WebGL is unavailable");
          this.initializeWebGL();
        } catch (error) {
          this.canvas.remove();
          this.canvas = null;
          this.gl = null;
          const CanvasLayer = fallbackFactory(this.cells, this.points, this.hourIndex, this.options);
          this.fallback = new CanvasLayer();
          this.fallback.addTo(map);
          console.warn("Sniega slānim lieto canvas rezervi.", error);
          return;
        }
        this.canvas.dataset.renderMode = "webgl";
        map.on("move moveend zoomend resize", this.redraw, this);
        this.redraw();
      },
      onRemove(map) {
        if (this.fallback) {
          map.removeLayer(this.fallback);
          this.fallback = null;
          return;
        }
        map.off("move moveend zoomend resize", this.redraw, this);
        if (this.frame) cancelAnimationFrame(this.frame);
        this.frame = 0;
        this.gl.deleteBuffer(this.positionBuffer);
        this.gl.deleteBuffer(this.binBuffer);
        this.gl.deleteProgram(this.program);
        this.canvas.remove();
        this.canvas = null;
        this.gl = null;
      },
      initializeWebGL() {
        const gl = this.gl;
        this.program = program(gl);
        this.positionLocation = gl.getAttribLocation(this.program, "a_position");
        this.binLocation = gl.getAttribLocation(this.program, "a_bin");
        this.viewLocation = gl.getUniformLocation(this.program, "u_view");
        this.modeLocation = gl.getUniformLocation(this.program, "u_mode");
        const positions = new Float32Array(this.cells.length * 12);
        for (let cellIndex = 0; cellIndex < this.cells.length; cellIndex++) {
          const cell = this.cells[cellIndex];
          for (let vertex = 0; vertex < 6; vertex++) {
            const source = triangles[vertex];
            const target = cellIndex * 12 + vertex * 2;
            positions[target] = cell[source];
            positions[target + 1] = cell[source + 1];
          }
        }
        this.vertexCount = this.cells.length * 6;
        this.positionBuffer = gl.createBuffer();
        gl.bindBuffer(gl.ARRAY_BUFFER, this.positionBuffer);
        gl.bufferData(gl.ARRAY_BUFFER, positions, gl.STATIC_DRAW);
        this.binBuffer = gl.createBuffer();
        this.binVertices = new Uint8Array(this.vertexCount);
        gl.bindBuffer(gl.ARRAY_BUFFER, this.binBuffer);
        gl.bufferData(gl.ARRAY_BUFFER, this.binVertices.byteLength, gl.DYNAMIC_DRAW);
        gl.useProgram(this.program);
        gl.enable(gl.BLEND);
        gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
        this.updateBins();
      },
      updateBins() {
        const started = performance.now();
        const direct = this.options.cellBins;
        const pointBins = direct ? null : new Uint8Array(this.points.length);
        if (pointBins) for (let point = 0; point < this.points.length; point++) {
          pointBins[point] = this.mode === "risk"
            ? window.KiriRisk.evaluatePoint(this.points[point][2], this.options.forecast,
              this.options.config, this.hourIndex).bin
            : window.KiriSnowMap.colorBin(this.points[point][2][this.hourIndex]);
        }
        for (let cell = 0; cell < this.cells.length; cell++) {
          const bin = direct ? direct[cell] : pointBins[this.cells[cell][1]];
          const offset = cell * 6;
          for (let vertex = 0; vertex < 6; vertex++) this.binVertices[offset + vertex] = bin;
        }
        this.gl.bindBuffer(this.gl.ARRAY_BUFFER, this.binBuffer);
        this.gl.bufferSubData(this.gl.ARRAY_BUFFER, 0, this.binVertices);
        this.canvas.dataset.colorUpdateMs = (performance.now() - started).toFixed(1);
      },
      setHour(index) {
        this.hourIndex = index;
        if (this.fallback) this.fallback.setHour(index);
        else if (this.gl) {
          this.updateBins();
          this.redraw();
        }
      },
      redraw() {
        if (this.frame) return;
        this.frame = requestAnimationFrame(() => {
          this.frame = 0;
          this.draw();
        });
      },
      draw() {
        if (!this.canvas || !this.map) return;
        const started = performance.now();
        const size = this.map.getSize();
        const dpr = Math.min(window.devicePixelRatio || 1, 2);
        const width = Math.ceil(size.x * dpr);
        const height = Math.ceil(size.y * dpr);
        if (this.canvas.width !== width || this.canvas.height !== height) {
          this.canvas.width = width;
          this.canvas.height = height;
          this.canvas.style.width = `${size.x}px`;
          this.canvas.style.height = `${size.y}px`;
        }
        L.DomUtil.setPosition(this.canvas, this.map.containerPointToLayerPoint([0, 0]));
        const scale = 256 * 2 ** this.map.getZoom() / world;
        const origin = this.map.getPixelBounds().min;
        const left = origin.x / scale - halfWorld;
        const right = (origin.x + size.x) / scale - halfWorld;
        const top = halfWorld - origin.y / scale;
        const bottom = halfWorld - (origin.y + size.y) / scale;
        const gl = this.gl;
        gl.viewport(0, 0, width, height);
        gl.clearColor(0, 0, 0, 0);
        gl.clear(gl.COLOR_BUFFER_BIT);
        gl.useProgram(this.program);
        gl.uniform4f(this.viewLocation, left, bottom, right, top);
        gl.uniform1f(this.modeLocation, this.mode === "risk" ? 1 : this.mode === "frost" ? 2
          : this.mode === "moisture" ? 3 : this.mode === "precipitation" ? 4
            : this.mode === "ifs" ? 5 : this.mode === "thermal" ? 6 : 0);
        gl.bindBuffer(gl.ARRAY_BUFFER, this.positionBuffer);
        gl.enableVertexAttribArray(this.positionLocation);
        gl.vertexAttribPointer(this.positionLocation, 2, gl.FLOAT, false, 0, 0);
        gl.bindBuffer(gl.ARRAY_BUFFER, this.binBuffer);
        gl.enableVertexAttribArray(this.binLocation);
        gl.vertexAttribPointer(this.binLocation, 1, gl.UNSIGNED_BYTE, false, 0, 0);
        gl.drawArrays(gl.TRIANGLES, 0, this.vertexCount);
        this.canvas.dataset.renderMs = (performance.now() - started).toFixed(1);
      },
    });
  }

  window.KiriSnowMap.createLayer = createLayer;
})();
