(function () {
  const stamp = new Intl.DateTimeFormat('lv-LV', { timeZone: 'Europe/Riga',
    day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' });

  function entries(index) {
    const localHour = new Intl.DateTimeFormat('en-GB', { timeZone: 'Europe/Riga', hour: '2-digit', hourCycle: 'h23' });
    return Object.entries(index.entries || {}).filter(([, entry]) => entry.thermal_snapshot)
      .map(([key, entry]) => {
        const time = Math.floor(Date.parse(entry.reference_time_utc) / 3600000) * 3600000;
        const reference = Number.isFinite(time) ? new Date(time).toISOString().replace('.000Z', 'Z') : null;
        return { ...entry, key: `clock:${reference}`, source_key: key,
          source_reference_time_utc: entry.reference_time_utc, reference_time_utc: reference };
      })
      .filter(entry => entry.reference_time_utc && Number(localHour.format(new Date(entry.reference_time_utc))) % 6 === 0 &&
        Date.parse(entry.data_time_utc) <= Date.parse(entry.reference_time_utc))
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

  function clockProduct(entry, data) {
    if (!data.thermal_snapshot || data.reference_time_utc !== entry.source_reference_time_utc ||
        Math.floor(Date.parse(data.reference_time_utc) / 3600000) * 3600000 !== Date.parse(entry.reference_time_utc) ||
        data.metrics_sha256 !== entry.metrics_sha256 || Date.parse(data.data_time_utc) > Date.parse(entry.reference_time_utc)) {
      throw new Error('Nesakrīt modeļa termiņš vai datu versija');
    }
    return { ...data, reference_time_utc: entry.reference_time_utc,
      source_reference_time_utc: entry.source_reference_time_utc };
  }

  function create({ begin, openSnapshot, openLatest }) {
    const get = id => document.getElementById(`riskTimeline${id}`);
    const slider = get('Slider'), time = get('Time'), count = get('Count'), status = get('Status');
    const previous = get('Previous'), next = get('Next');
    let terms = [], position = 0, appliedKey = null, sequence = 0;
    const cache = new Map(), root = 'data/thermal/history';
    const setStatus = message => { status.textContent = message; status.hidden = !message; };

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
      const base = entries(await response.json()).map(entry => ({ ...entry, root }));
      const localResponse = await fetch('data/local/thermal/history/index.json', { cache: 'no-store' }).catch(() => null);
      const local = localResponse?.ok ? entries(await localResponse.json()).map(entry => ({ ...entry, root: 'data/local/thermal/history' })) : [];
      terms = [...new Map([...base, ...local].map(entry => [entry.key, entry])).values()]
        .sort((a, b) => Date.parse(a.reference_time_utc) - Date.parse(b.reference_time_utc));
      const found = terms.findIndex(entry => entry.key === chosen);
      position = found >= 0 ? found : terms.length;
      sync();
      if (!chosen) setStatus('');
    }

    async function metadata(entry) {
      const key = `${entry.key}:${entry.metrics_sha256}`;
      if (!cache.has(key)) {
        const sourceRoot = entry.root || root;
        const request = fetch(`${sourceRoot}/${entry.path}/latest.json`).then(async response => {
          if (!response.ok) throw new Error('Modeļa dati nav pieejami');
          const data = await response.json();
          return { ...clockProduct(entry, data), metrics_root: `${sourceRoot}/${entry.path}` };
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
      setStatus('Ielādē riska karti…');
      const entry = terms[index];
      try {
        if (entry) {
          const data = await metadata(entry);
          if (current !== sequence) return;
          const message = await openSnapshot(entry, data, () => current === sequence);
          if (current !== sequence) return;
          appliedKey = entry.key;
          setStatus('');
        } else {
          await openLatest(() => current === sequence);
          if (current !== sequence) return;
          appliedKey = null;
          setStatus('');
        }
      } catch (error) {
        if (current !== sequence) return;
        const restored = terms.findIndex(item => item.key === appliedKey);
        position = restored >= 0 ? restored : terms.length;
        sync();
        setStatus(`Neizdevās atvērt riska karti: ${error.message}`);
      }
    }
    // Preview immediately; fetch and render once the user commits the position.
    slider.addEventListener('input', () => {
      const index = Number(slider.value), entry = terms[index];
      const label = entry ? stamp.format(new Date(entry.reference_time_utc)) : 'Aktuāli';
      time.textContent = label;
      slider.setAttribute('aria-valuetext', label);
      count.textContent = entry ? `${index + 1} / ${terms.length}` : '';
    });
    slider.addEventListener('change', () => choose(Number(slider.value)));
    previous.addEventListener('click', () => choose(position - 1));
    next.addEventListener('click', () => choose(position + 1));
    get('Latest').addEventListener('click', () => choose(terms.length));
    refresh().catch(error => { setStatus(error.message); });
    setInterval(() => { if (!globalThis.KIRI_SITE || globalThis.KIRI_SITE.mode !== 'archive') if (!document.hidden) refresh().catch(() => {}); }, 10 * 60_000);
    return { refresh, choose };
  }
  const api = { entries, mapData, clockProduct, create };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  if (typeof window !== 'undefined') window.KiriRiskTimeline = api;
})();
