(function () {
  const stamp = new Intl.DateTimeFormat('lv-LV', { timeZone: 'Europe/Riga',
    day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' });

  function entries(index) {
    return Object.entries(index.entries || {}).filter(([, entry]) => entry.thermal_snapshot)
      .map(([key, entry]) => ({ key, ...entry }))
      .sort((a, b) => Date.parse(a.reference_time_utc) - Date.parse(b.reference_time_utc));
  }

  function mapData(entry, thermal, geometry) {
    const at = entry.reference_time_utc;
    if (!Number.isFinite(Date.parse(at)) || thermal.reference_time_utc !== at ||
        thermal.layout !== geometry.point_layout_hash || thermal.cell_count !== geometry.cells.length) {
      throw new Error('Nesakrīt riska termiņš vai režģis');
    }
    const pointCount = geometry.cells.reduce((count, cell) => Math.max(count, cell[1] + 1), 0);
    const hour = new Date(Math.floor(Date.parse(at) / 3600000) * 3600000).toISOString().replace('.000Z', 'Z');
    const forecast = { hours: [hour], first_hour_utc: hour, last_hour_utc: hour,
      point_layout_hash: thermal.layout, layout_root: `layouts/${thermal.layout}`,
      audit: { cell_count: geometry.cells.length },
      points: Array.from({ length: pointCount }, () => [0, 0, [-1]]) };
    return { forecast, config: {}, thermal, frost: null, stations: null };
  }

  function create({ begin, openSnapshot, openLatest }) {
    const get = id => document.getElementById(`riskTimeline${id}`);
    const slider = get('Slider'), time = get('Time'), count = get('Count'), status = get('Status');
    const previous = get('Previous'), next = get('Next');
    let terms = [], position = 0, appliedKey = null, sequence = 0;
    const cache = new Map(), root = 'data/thermal/history';

    function sync() {
      const entry = terms[position];
      slider.disabled = terms.length === 0;
      slider.max = String(terms.length);
      slider.value = String(position);
      const label = entry ? stamp.format(new Date(entry.reference_time_utc)) : 'Aktuāli';
      slider.setAttribute('aria-valuetext', label);
      time.textContent = label;
      count.textContent = entry ? `${position + 1} / ${terms.length}` : '';
      previous.disabled = !terms.length || position <= 0;
      next.disabled = position >= terms.length;
      get('Latest').disabled = position === terms.length;
      if (terms[0]) get('Start').textContent = stamp.format(new Date(terms[0].reference_time_utc)).split(' ')[0];
    }

    async function refresh() {
      const response = await fetch(`${root}/index.json`, { cache: 'no-store' });
      if (!response.ok) throw new Error('Riska vēsture nav pieejama');
      const chosen = terms[position]?.key;
      terms = entries(await response.json());
      const found = terms.findIndex(entry => entry.key === chosen);
      position = found >= 0 ? found : terms.length;
      sync();
      if (!chosen) status.textContent = 'Sasaluma modelis V4 · vēsture ik pēc 6 h. Sniega prognoze, kur pieejama.';
    }

    async function metadata(entry) {
      const key = `${entry.key}:${entry.metrics_sha256}`;
      if (!cache.has(key)) {
        const request = fetch(`${root}/${entry.path}/latest.json`).then(async response => {
          if (!response.ok) throw new Error('Modeļa dati nav pieejami');
          const data = await response.json();
          if (!data.thermal_snapshot || data.reference_time_utc !== entry.reference_time_utc ||
              data.metrics_sha256 !== entry.metrics_sha256 || Date.parse(data.data_time_utc) > Date.parse(entry.reference_time_utc)) {
            throw new Error('Nesakrīt modeļa termiņš vai datu versija');
          }
          return { ...data, metrics_root: `${root}/${entry.path}` };
        }).catch(error => { cache.delete(key); throw error; });
        cache.set(key, request);
        if (cache.size > 24) cache.delete(cache.keys().next().value);
      }
      return cache.get(key);
    }

    async function choose(index) {
      if (index < 0 || index > terms.length) return;
      const current = ++sequence;
      begin();
      position = index;
      sync();
      status.textContent = 'Ielādē riska karti…';
      const entry = terms[index];
      try {
        if (entry) {
          const data = await metadata(entry);
          if (current !== sequence) return;
          const message = await openSnapshot(entry, data, () => current === sequence);
          if (current !== sequence) return;
          appliedKey = entry.key;
          status.textContent = message || 'V4 sasaluma pārrēķins. Sniega prognoze nav saglabāta; kopējam riskam trūkst datu.';
        } else {
          await openLatest(() => current === sequence);
          if (current !== sequence) return;
          appliedKey = null;
          status.textContent = 'Aktuālā riska karte · sasaluma modelis V4.';
        }
      } catch (error) {
        if (current !== sequence) return;
        const restored = terms.findIndex(item => item.key === appliedKey);
        position = restored >= 0 ? restored : terms.length;
        sync();
        status.textContent = `Neizdevās atvērt riska karti: ${error.message}`;
      }
    }
    slider.addEventListener('input', () => choose(Number(slider.value)));
    previous.addEventListener('click', () => choose(position - 1));
    next.addEventListener('click', () => choose(position + 1));
    get('Latest').addEventListener('click', () => choose(terms.length));
    refresh().catch(error => { status.textContent = error.message; });
    setInterval(() => { if (!document.hidden) refresh().catch(() => {}); }, 10 * 60_000);
    return { refresh, choose };
  }
  const api = { entries, mapData, create };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  if (typeof window !== 'undefined') window.KiriRiskTimeline = api;
})();
