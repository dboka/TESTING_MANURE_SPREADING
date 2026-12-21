(function () {
  const stamp = new Intl.DateTimeFormat("lv-LV", { timeZone: "Europe/Riga",
    day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" });

  function entries(index) {
    return Object.entries(index.entries || {}).filter(([, entry]) => entry.thermal_snapshot)
      .map(([key, entry]) => ({ key, ...entry }))
      .sort((a, b) => Date.parse(a.reference_time_utc) - Date.parse(b.reference_time_utc));
  }

  function mapData(entry, thermal, geometry) {
    const at = entry.reference_time_utc;
    if (!Number.isFinite(Date.parse(at)) || thermal.reference_time_utc !== at ||
        thermal.layout !== geometry.point_layout_hash || thermal.cell_count !== geometry.cells.length) {
      throw new Error("Nesakrīt sasaluma snapshota termiņš vai režģis");
    }
    // Historical rendering uses its retained layout, independently of live forecasts.
    const pointCount = geometry.cells.reduce((count, cell) => Math.max(count, cell[1] + 1), 0);
    const forecast = { hours: [at], first_hour_utc: at, last_hour_utc: at,
      point_layout_hash: thermal.layout, layout_root: `layouts/${thermal.layout}`,
      audit: { cell_count: geometry.cells.length },
      points: Array.from({ length: pointCount }, () => [0, 0, [-1]]) };
    return { forecast, config: {}, thermal, frost: null, stations: null };
  }

  function create({ begin, openSnapshot, openLatest }) {
    const get = id => document.getElementById(`frostSnapshots${id}`);
    const button = get("Button"), panel = get("Panel"), select = get("Select");
    const slider = get("Slider"), time = get("Time"), count = get("Count"), status = get("Status");
    const previous = get("Previous"), next = get("Next");
    let snapshots = [], position = -1, appliedKey = null, sequence = 0, active = false;
    const cache = new Map();
    const root = "data/thermal/history";

    function sync() {
      const entry = snapshots[position];
      select.disabled = slider.disabled = !entry;
      select.value = entry?.key || "";
      slider.max = String(Math.max(0, snapshots.length - 1));
      slider.value = String(Math.max(0, position));
      slider.setAttribute("aria-valuetext", entry ? stamp.format(new Date(entry.reference_time_utc)) : "Nav snapshotu");
      time.textContent = entry ? stamp.format(new Date(entry.reference_time_utc)) : "Nav snapshotu";
      count.textContent = entry ? `${position + 1} / ${snapshots.length}` : "0 / 0";
      previous.disabled = position <= 0;
      next.disabled = position < 0 || position >= snapshots.length - 1;
    }

    async function refresh() {
      const response = await fetch(`${root}/index.json`, { cache: "no-store" });
      if (!response.ok) throw new Error("Snapshotu saraksts nav pieejams");
      const chosen = snapshots[position]?.key;
      snapshots = entries(await response.json());
      select.replaceChildren(...snapshots.map(entry => new Option(
        `${stamp.format(new Date(entry.reference_time_utc))}${entry.reconstructed ? " · pārrēķins" : ""}`, entry.key)));
      position = Math.max(0, snapshots.findIndex(entry => entry.key === chosen));
      if (!chosen) position = snapshots.length - 1;
      sync();
    }

    async function metadata(entry) {
      const key = `${entry.key}:${entry.metrics_sha256}`;
      if (!cache.has(key)) {
        const request = fetch(`${root}/${entry.path}/latest.json`).then(async response => {
          if (!response.ok) throw new Error("Snapshota dati nav pieejami");
          const data = await response.json();
          if (!data.thermal_snapshot || data.reference_time_utc !== entry.reference_time_utc ||
              data.metrics_sha256 !== entry.metrics_sha256 ||
              Date.parse(data.data_time_utc) > Date.parse(entry.reference_time_utc)) {
            throw new Error("Nesakrīt snapshota termiņš vai datu versija");
          }
          return { ...data, metrics_root: `${root}/${entry.path}` };
        }).catch(error => { cache.delete(key); throw error; });
        cache.set(key, request);
      }
      return cache.get(key);
    }

    async function choose(index) {
      if (index < 0 || index >= snapshots.length) return;
      const current = ++sequence;
      begin();
      position = index;
      sync();
      status.textContent = "Ielādē sasaluma snapshotu…";
      const entry = snapshots[index];
      try {
        const data = await metadata(entry);
        if (sequence !== current) return;
        await openSnapshot(entry, data, () => sequence === current);
        if (sequence !== current) return;
        active = true;
        appliedKey = entry.key;
        button.classList.add("active");
        status.textContent = `${entry.reconstructed ? "Vēsturisks pārrēķins" : "Saglabāts modeļa rezultāts"} · novērojumi līdz ${stamp.format(new Date(data.data_time_utc))}.`;
      } catch (error) {
        if (sequence !== current) return;
        const appliedPosition = snapshots.findIndex(item => item.key === appliedKey);
        position = appliedPosition >= 0 ? appliedPosition : index;
        sync();
        status.textContent = `Neizdevās atvērt snapshotu: ${error.message}`;
      }
    }

    function close() {
      panel.hidden = true;
      button.setAttribute("aria-expanded", "false");
    }
    button.addEventListener("click", async () => {
      if (!panel.hidden) { close(); return; }
      panel.hidden = false;
      button.setAttribute("aria-expanded", "true");
      try { await refresh(); if (!active && snapshots.length) await choose(position); }
      catch (error) { status.textContent = error.message; }
    });
    get("Close").addEventListener("click", close);
    panel.addEventListener("keydown", event => { if (event.key === "Escape") { close(); button.focus(); } });
    select.addEventListener("change", () => choose(snapshots.findIndex(entry => entry.key === select.value)));
    slider.addEventListener("input", () => choose(Number(slider.value)));
    previous.addEventListener("click", () => choose(position - 1));
    next.addEventListener("click", () => choose(position + 1));
    get("Latest").addEventListener("click", async () => {
      const current = ++sequence;
      begin();
      status.textContent = "Ielādē aktuālo karti…";
      try {
        await openLatest(() => sequence === current);
        if (sequence !== current) return;
        active = false; appliedKey = null;
        button.classList.remove("active");
        status.textContent = "Atvērta aktuālā riska karte.";
        close();
      } catch (error) { if (sequence === current) status.textContent = error.message; }
    });
    setInterval(() => { if (!document.hidden) refresh().catch(() => {}); }, 10 * 60_000);
    return { refresh, choose };
  }

  const api = { entries, mapData, create };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  if (typeof window !== "undefined") window.KiriFrostSnapshots = api;
})();
