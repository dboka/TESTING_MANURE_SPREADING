(function () {
  const hourMs = 3600000;
  const localTime = new Intl.DateTimeFormat("lv-LV", {
    timeZone: "Europe/Riga", day: "numeric", month: "long",
    hour: "2-digit", minute: "2-digit",
  });
  const decimal = new Intl.NumberFormat("lv-LV", { maximumFractionDigits: 1 });
  const timeLabel = (iso) => localTime.format(new Date(iso));
  const cm = (tenths) => decimal.format(tenths / 10);

  function summarizeSnow(pointValues, forecast, config, now = new Date()) {
    const unavailable = (reason) => ({
      tone: "unavailable", headline: "Aktuāla sniega segas prognoze nav pieejama.", detail: reason,
    });
    if (!forecast || !pointValues || !Array.isArray(forecast.hours)) {
      return unavailable("Trūkst prognozes datu.");
    }
    const ageHours = (now - new Date(forecast.source_updated_at_utc || forecast.downloaded_at_utc)) / hourMs;
    if (!Number.isFinite(ageHours) || ageHours < -1 || ageHours > config.stale_after_hours) {
      return unavailable("Prognoze ir novecojusi; nepieciešams datu atjauninājums.");
    }
    const nowHour = new Date(Math.floor(now.getTime() / hourMs) * hourMs).toISOString().slice(0, 19) + "Z";
    const first = forecast.hours.indexOf(nowHour);
    if (first < 0) return unavailable("Šai stundai nav prognozes vērtības.");
    const end = Math.min(forecast.hours.length, first + 60);
    const values = pointValues.slice(first, end);
    if (!values.length || values.some((value) => !Number.isInteger(value) || value < 0)) {
      return unavailable("Prognozē trūkst stundas vērtību.");
    }

    const threshold = Math.round(config.warning_threshold_cm * 10);
    const intervals = [];
    for (let i = 0; i < values.length;) {
      if (values[i] < threshold) { i++; continue; }
      const start = i;
      while (i < values.length && values[i] >= threshold) i++;
      intervals.push({ start, end: i });
    }
    const firstInterval = intervals[0];
    const intervalText = firstInterval
      ? `Sniega sega ≥ ${decimal.format(config.warning_threshold_cm)} cm: no ${timeLabel(forecast.hours[first + firstInterval.start])} (+${firstInterval.start} h) līdz ${timeLabel(new Date(Date.parse(forecast.hours[first + firstInterval.end - 1]) + hourMs).toISOString())} (${firstInterval.end - firstInterval.start} h).`
      : "";
    let tone = "neutral";
    let headline;
    if (values[0] >= threshold) {
      tone = "snow";
      headline = `Prognozēta sniega sega · ${cm(values[0])} cm. Uz sniega klātas augsnes izkliedēt nedrīkst.`;
    } else if (values[0] > 0) {
      tone = "thin";
      headline = `Iespējama plāna sniega sega · ${cm(values[0])} cm. Pārbaudi lauku.`;
    } else if (firstInterval) {
      tone = "upcoming";
      headline = `Sniega sega ≥ ${decimal.format(config.warning_threshold_cm)} cm prognozēta no ${timeLabel(forecast.hours[first + firstInterval.start])} (+${firstInterval.start} h).`;
    } else if (values.some((value) => value > 0)) {
      tone = "thin";
      headline = "Šai stundai prognozēti 0 cm, bet vēlāk iespējama plāna sniega sega. Pārbaudi lauku.";
    } else {
      headline = values.length === 60
        ? "Sniega sega nākamajās 60 h nav prognozēta."
        : `Sniega sega pieejamajās ${values.length} h nav prognozēta.`;
    }
    const extra = intervals.length > 1 ? ` Vēl ${intervals.length - 1} brīdinājuma intervāls(-i).` : "";
    return { tone, headline, detail: intervalText + extra, availableHours: values.length };
  }

  const api = { summarizeSnow, timeLabel };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  if (typeof window !== "undefined") window.KiriSnow = api;
})();
