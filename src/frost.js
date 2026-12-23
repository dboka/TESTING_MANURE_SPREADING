(function () {
  const unknown = 6;
  const labels = ["", "Nesasalusi augsne", "Augsne sasalst", "Sasalusi augsne",
    "Daļēji atkususi augsne", "Atkusnis ar aktīvu sniega kušanu", "Nepietiekami dati"];
  const reasons = ["", "Sasaluma indekss ir zems un virskārtas termiskais signāls neuzrāda sasalšanu.",
    "Virskārta atdziest vai augsnē saglabājas neliels uzkrātais sasalums.",
    "Uzkrātais sasaluma indekss pārsniedz sasalušas augsnes slieksni.",
    "Virskārta sasilusi, bet sasaluma atmiņā vēl saglabājas aukstums.",
    "Gaisa siltums un nokrišņi vērtēti kopā ar sniega segas zudumu virs sablīvēšanās aplēses.",
    "Trūkst aktuālu novērojumu, pietiekama staciju pārklājuma vai nepieciešamās vēstures."];
  const format = new Intl.NumberFormat("lv-LV", { maximumFractionDigits: 2 });
  const hourMs = 3600000;
  let metricKey;
  let metricPromise;

  function decode(data, geometry) {
    if (!data || data.layout !== geometry.point_layout_hash || data.cell_count !== geometry.cells.length) return null;
    const bytes = Uint8Array.from(atob(data.classes), value => value.charCodeAt(0));
    if (bytes.length !== 2 * data.cell_count || bytes.some(value => value < 1 || value > 6)) return null;
    return { ...data, categories: bytes.subarray(0, data.cell_count), independent: bytes.subarray(data.cell_count),
      index: new Map(geometry.cells.map((cell, index) => [cell[0], index])) };
  }

  function freshness(data, now) {
    if (!data) return { usable: false, state: "missing", carried_forward: false };
    const historical = data.reconstructed || data.thermal_snapshot;
    const reference = historical ? Date.parse(data.reference_time_utc) : Number(now);
    const source = Date.parse(data.data_time_utc);
    const age = (reference - source) / hourMs;
    const usable = Number.isFinite(age) && age >= 0 && age < data.stale_after_hours;
    const hoursBehind = Math.floor(reference / hourMs) - Math.floor(source / hourMs);
    const carried = usable && !historical && hoursBehind > 0;
    const state = !Number.isFinite(age) ? "missing" : age < 0 ? "future" : !usable ? "expired"
      : !historical && (data.update_failed || data.local_preview && hoursBehind > 1) ? "delayed" : carried ? "updating" : "current";
    return { usable, state, carried_forward: carried, age_hours: age, hours_behind: hoursBehind };
  }

  function fresh(data, now) {
    return freshness(data, now).usable;
  }

  function cell(data, id, now) {
    const index = data?.index.get(Number(id));
    const quality = freshness(data, now);
    const valid = index !== undefined && quality.usable;
    return { category: valid ? data.categories[index] : unknown,
      independent: valid ? data.independent[index] : unknown,
      data_time_utc: valid ? data.data_time_utc : null, index,
      carried_forward: valid && quality.carried_forward, data_state: quality.state,
      age_hours: quality.age_hours };
  }

  async function metrics(path, data) {
    if (metricKey !== data.metrics_sha256 || !metricPromise) {
      metricKey = data.metrics_sha256;
      const key = metricKey;
      metricPromise = (async () => {
        if (data.archived_metrics) return new DataView(data.archived_metrics.buffer,
          data.archived_metrics.byteOffset, data.archived_metrics.byteLength);
        const response = await fetch(`${path}/metrics.bin.gz?v=${key}`);
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const compressed = await response.arrayBuffer();
        if (globalThis.crypto?.subtle) {
          const hash = [...new Uint8Array(await crypto.subtle.digest("SHA-256", compressed))]
            .map(value => value.toString(16).padStart(2, "0")).join("");
          if (hash !== key) throw new Error("Nesakrīt rādītāju versija");
        }
        const stream = new Blob([compressed]).stream().pipeThrough(new DecompressionStream("gzip"));
        const raw = await new Response(stream).arrayBuffer();
        if (raw.byteLength !== Object.keys(data.metrics).length * data.cell_count * 4) {
          throw new Error("Nesakrīt šūnu rādītāju skaits");
        }
        return new DataView(raw);
      })().catch(error => {
        if (metricKey === key) metricPromise = undefined;
        throw error;
      });
    }
    return metricPromise;
  }

  function valueText(value, unit = "") {
    return Number.isFinite(value) ? `${format.format(value)}${unit ? " " + unit : ""}` : "Nav datu";
  }

  function appendRows(panel, title, rows, open = false) {
    const section = document.createElement("details");
    section.open = open;
    const summary = document.createElement("summary");
    summary.textContent = title;
    const list = document.createElement("dl");
    for (const [label, value] of rows) {
      const dt = document.createElement("dt");
      const dd = document.createElement("dd");
      dt.textContent = label;
      dd.textContent = value;
      list.append(dt, dd);
    }
    section.append(summary, list);
    panel.append(section);
  }

  function metricDetails(panel, data, view, index) {
    const values = {};
    Object.entries(data.metrics).forEach(([name, scale], column) => {
      const value = view.getInt32(4 * (column * data.cell_count + index), true);
      values[name] = value === -2147483648 ? NaN : value / scale;
    });
    const row = (label, key, unit) => [label, valueText(values[key], unit)];
    const grassObservation = Number.isFinite(values.grass_nearest)
      ? `${valueText(values.grass_nearest, "°C")} · ${valueText(values.grass_nearest_km, "km")}` : "Nav datu";
    appendRows(panel, "Ievades dati", [
      row("Gaisa temperatūra · HTDRY · krīgings", "air", "°C"),
      row("Stundas nokrišņi · HPRAB · krīgings", "precipitation", "mm"),
      row("Sniega sega · HSNOW · IDW", "snow", "cm"),
      row("Temperatūra zāles augstumā · HMTHAV", "grass", "°C"),
      ["Tuvākās stacijas HMTHAV mērījums", grassObservation],
      ["HMTHAV korekcija modelī", values.grass_weight > 0
        ? valueText(values.grass_model, "°C")
        : values.snow > 0 ? "Izslēgta sniega segas dēļ" : "Korekcija nav pieejama"],
      row("Augsne 15 cm dziļumā", "soil", "°C"),
      row("Virskārtas termiskā aplēse", "boundary", "°C"),
      row("Virskārtas aplēse mīnus 15 cm", "gradient", "°C"),
    ], true);
    appendRows(panel, "Aprēķinātie rādītāji", [
      row("Vidējā gaisa temperatūra 24 h", "air_mean", "°C"), row("Minimālā 24 h", "air_min", "°C"),
      row("Maksimālā 24 h", "air_max", "°C"),
      ...[6, 24, 72].map(lag => row(`Gaisa temperatūras tendence ${lag} h`, `air_trend_${lag}`, "°C/h")),
      row("Pozitīvās grādstundas 24 h", "positive", "°C·h"), row("Negatīvās grādstundas 24 h", "negative", "°C·h"),
      row("Sniega izolācijas koeficients", "insulation"),
      row("Sniega biezuma izmaiņa 24 h", "snow_24", "cm"), row("Sniega biezuma izmaiņa 48 h", "snow_48", "cm"),
      row("Nokrišņi 24 h", "rain_24", "mm"), row("Sablīvēšanās aplēse 24 h", "compaction", "cm"),
      row("Uzkrātais sasaluma indekss", "frost", "°C·h"), row("Atkušanas indekss", "thaw", "°C·h"),
      row("Potenciālās sniega kušanas indekss 24 h", "melt", "°C·h"),
    ]);
    const method = ["nav aplēses", "IDW", "universālais krīgings"];
    const station = (label, key) => {
      const description = method[values[`${key}_method`]] ?? "—";
      const coverage = values[`${key}_extended`] === 1 ? " · paplašināts staciju rādiuss" : "";
      return [label, `${values[`${key}_stations`]} st. · ${valueText(values[`${key}_distance`], "km")} · ${description}${coverage}`];
    };
    appendRows(panel, "Datu kvalitāte un pārklājums", [
      ["LVĢMC stundas datu pārbaude", "Filtrēti nederīgie CLIDATA karodziņi un vērtības ārpus robežām"],
      station("HTDRY stacijas · tuvākā", "air"), station("HSNOW stacijas · tuvākā", "snow"),
      station("HPRAB stacijas · tuvākā", "rain"),
      station("HMTHAV stacijas · tuvākā", "grass"), row("HMTHAV svars", "grass_weight"), row("15 cm temperatūras svars", "soil_weight"),
      ["15 cm dienas novērojumu periods līdz", data.soil_time_utc ? KiriSnow.timeLabel(data.soil_time_utc) : "Nav datu"],
      ["15 cm novērojuma vecums", valueText(data.soil_age_hours, "h")],
      ["15 cm staciju skaits", String(data.soil_stations)],
      row("Tuvākā 15 cm stacija", "soil_distance", "km"),
      ["15 cm krusteniskās pārbaudes RMSE", valueText(data.soil_loo_rmse_c, "°C")],
      ["15 cm temperatūras nenoteiktības robeža", valueText(data.soil_margin_c, "°C")],
      row("Temperatūras un sniega derīgās stundas 24 h", "coverage_24", "h"),
      row("Temperatūras un sniega derīgās stundas 72 h", "coverage_72", "h"),
      row("Nokrišņu derīgās stundas 24 h", "rain_hours", "h"),
      row("Inicializācijā ieskaitītās stundas", "initialized_hours", "h"),
    ]);
    if (!(values.soil_weight > 0)) {
      const note = document.createElement("p");
      note.textContent = "Pazemināta ticamība. 15 cm augsnes temperatūras korekcija šajā šūnā nav izmantota.";
      panel.prepend(note);
    }
  }

  const api = { unknown, labels, reasons, decode, fresh, freshness, cell, metrics, metricDetails };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  if (typeof window !== "undefined") window.KiriFrost = api;
})();
