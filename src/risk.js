(function () {
  const hourMs = 3600000;
  const decimal = new Intl.NumberFormat("lv-LV", { maximumFractionDigits: 1 });
  const labels = {
    restriction: "Izkliedes ierobežojums",
    warning: "Brīdinājums",
    clear: "Ierobežojums nav konstatēts",
    insufficient: "Nepietiek datu",
  };
  const bins = { restriction: 1, warning: 2, clear: 3, insufficient: 4 };

  function combinedStatus(snow, frost, moisture = "excluded") {
    return snow === "restriction" || frost === "restriction" || moisture === "restriction" ? "restriction"
      : snow === "warning" || frost === "warning" || moisture === "warning" ? "warning"
        : snow === "unavailable" || snow === "unassessed" || frost === "unavailable" || frost === "unassessed" || moisture === "unavailable" || moisture === "unassessed" ? "insufficient" : "clear";
  }

  function combine(cellId, hour, models, reasons) {
    const status = combinedStatus(models.snow?.status, models.frost?.status,
      models.moisture?.included === false ? "excluded" : models.moisture?.status);
    return { cell_id: cellId, forecast_hour_utc: hour, status, label: labels[status], bin: bins[status], reasons, models };
  }

  function evaluatePoint(values, forecast, config, hourIndex, cellId = null, now = new Date()) {
    const models = {
      moisture: { status: "unassessed", included: false, label: "Ārpus riska novērtējuma", value: null, data_time_utc: null },
      snow: { status: "unavailable", label: "Nav datu", value: null, data_time_utc: null },
      frost: { status: "unassessed", label: "Vēl nav novērtēts", value: null, data_time_utc: null },
    };
    const reasons = [];
    const hour = forecast?.hours?.[hourIndex] || null;
    const age = (now - new Date(forecast?.source_updated_at_utc || forecast?.downloaded_at_utc)) / hourMs;
    const valid = Number.isFinite(age) && age >= -1 && age <= config.stale_after_hours &&
      hour && Number.isInteger(values?.[hourIndex]) && values[hourIndex] >= 0;
    if (valid) {
      const depth = values[hourIndex] / 10;
      const formatted = decimal.format(depth);
      const snow = models.snow;
      snow.value = depth;
      snow.data_time_utc = hour;
      snow.version_time_utc = forecast.version_time_utc || forecast.source_updated_at_utc || forecast.downloaded_at_utc;
      if (depth > config.warning_threshold_cm) {
        snow.status = "restriction";
        snow.label = `Izkliedes ierobežojums · prognozēta sniega sega ${formatted} cm`;
        reasons.push({ model: "snow", title: "Prognozēta sniega sega",
          detail: `Šai stundai prognozēti ${formatted} cm. KIRI atzīmē izkliedes ierobežojumu; uz faktiski ar sniegu klātas augsnes izkliedēt nedrīkst.` });
      } else if (depth >= config.warning_threshold_cm) {
        snow.status = "warning";
        snow.label = `Prognozēta sniega sega · ${formatted} cm`;
        reasons.push({ model: "snow", title: "Prognozēta sniega sega", detail: `Šai stundai prognozēti ${formatted} cm. Uz sniega klātas augsnes izkliedēt nedrīkst.` });
      } else if (depth > 0) {
        snow.status = "warning";
        snow.label = `Iespējama plāna sniega sega · ${formatted} cm`;
        reasons.push({ model: "snow", title: "Iespējama plāna sniega sega", detail: `Šai stundai prognozēti ${formatted} cm. Pārbaudi lauku.` });
      } else {
        snow.status = "clear";
        snow.label = "Šai stundai prognozēti 0 cm";
        const horizon = Math.min(values.length, hourIndex + 60);
        for (let i = hourIndex + 1; i < horizon; i++) {
          if (values[i] >= Math.round(config.warning_threshold_cm * 10)) {
            snow.status = "warning";
            snow.label = `Sniega sega gaidāma pēc ${i - hourIndex} h`;
            snow.next_snow = { in_hours: i - hourIndex, depth_cm: values[i] / 10, time_utc: forecast.hours[i] };
            reasons.push({ model: "snow", title: "Gaidāma sniega sega", detail: `Vismaz ${decimal.format(config.warning_threshold_cm)} cm prognozēti pēc ${i - hourIndex} h.` });
            break;
          }
        }
        if (snow.status === "clear") {
          for (let i = hourIndex + 1; i < horizon; i++) {
            if (values[i] > 0) {
              snow.status = "warning";
              snow.label = `Iespējama plāna sega pēc ${i - hourIndex} h`;
              snow.next_snow = { in_hours: i - hourIndex, depth_cm: values[i] / 10, time_utc: forecast.hours[i] };
              reasons.push({ model: "snow", title: "Iespējama plāna sniega sega", detail: `Plāna sniega sega prognozēta pēc ${i - hourIndex} h. Pārbaudi lauku.` });
              break;
            }
          }
        }
      }
    } else if (hour && Number.isFinite(age) && age > config.stale_after_hours) {
      models.snow.label = "Prognoze novecojusi";
    }
    return combine(cellId, hour, models, reasons);
  }

  function withFrost(base, observation, now = new Date()) {
    const models = { ...base.models };
    const reasons = [...base.reasons];
    const frost = { status: "unavailable", label: "Nav datu", value: null, data_time_utc: null };
    const isFuture = base.forecast_hour_utc && Date.parse(base.forecast_hour_utc) >
      Math.floor(now.getTime() / hourMs) * hourMs;
    if (isFuture) {
      frost.label = "Nākotnes stundai prognozes nav";
    } else if (observation && Number.isInteger(observation.value_milli)) {
      const age = (now - new Date(observation.data_time_utc)) / hourMs;
      if (Number.isFinite(age) && age >= -1 && age <= observation.stale_after_hours) {
        const value = observation.value_milli / 1000;
        const shown = Math.abs(value) < 0.05
          ? new Intl.NumberFormat("lv-LV", { maximumFractionDigits: 3 }).format(value)
          : decimal.format(value);
        frost.status = value < 0 ? "restriction" : "clear";
        frost.label = `15 cm augsnes temperatūra · ${shown} °C`;
        frost.value = value;
        frost.data_time_utc = observation.data_time_utc;
        frost.observed_date = observation.date;
        frost.nearest_station_km = observation.nearest_station_km;
        if (value < 0) {
          reasons.unshift({ model: "frost", title: "Sasaluma novērtējums",
            detail: `Interpolētā 15 cm augsnes temperatūra ir ${shown} °C (zem nulles). KIRI atzīmē sasaluma ierobežojumu; uz faktiski sasalušas augsnes izkliedēt nedrīkst.` });
        }
      } else {
        frost.label = "Mērījums novecojis";
      }
    }
    models.frost = frost;
    return combine(base.cell_id, base.forecast_hour_utc, models, reasons);
  }

  function withThermal(base, observation, labels, now = new Date()) {
    const models = { ...base.models };
    const reasons = [...base.reasons];
    const isFuture = base.forecast_hour_utc && Date.parse(base.forecast_hour_utc) >
      Math.floor(now.getTime() / hourMs) * hourMs;
    const state = isFuture ? 6 : observation.independent;
    const frost = { status: state === 3 ? "restriction" : state === 2 || state === 4 ? "warning"
      : state === 1 ? "clear" : "unavailable",
      label: isFuture ? "Nākotnes stundai prognozes nav" : labels[observation.category],
      category: observation.category, independent: state,
      carried_forward: !isFuture && !!observation.carried_forward,
      data_state: observation.data_state, age_hours: observation.age_hours,
      value: null, data_time_utc: isFuture ? null : observation.data_time_utc };
    if (frost.status === "restriction" || frost.status === "warning") {
      reasons.unshift({ model: "frost", title: "Augsnes termiskais stāvoklis",
        detail: `${labels[state]}. Meteoroloģiska aplēse. Pārbaudi faktisko augsnes stāvokli laukā.` });
    }
    models.frost = frost;
    return combine(base.cell_id, base.forecast_hour_utc, models, reasons);
  }

  function frostColorBin(valueMilli) {
    if (!Number.isInteger(valueMilli)) return 0;
    if (valueMilli < -2000) return 1;
    if (valueMilli < 0) return 2;
    if (valueMilli < 2000) return 3;
    return 4;
  }

  const api = { evaluatePoint, withFrost, withThermal, frostColorBin, combine, combinedStatus, labels, bins };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  if (typeof window !== "undefined") window.KiriRisk = api;
})();
