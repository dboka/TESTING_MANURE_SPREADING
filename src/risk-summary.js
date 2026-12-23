/* Present the scientific result in plain Latvian without changing its decision. */
(function () {
  const number = new Intl.NumberFormat("lv-LV", { maximumFractionDigits: 1 });
  const sourceTime = new Intl.DateTimeFormat("lv-LV", { timeZone: "Europe/Riga", day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" });
  const symbols = { clear: "✓", warning: "!", restriction: "×", insufficient: "–", unavailable: "–", unassessed: "–" };

  function snowCondition(snow = {}) {
    const row = { model: "snow", status: snow.status || "unavailable", title: "Sniega dati nav pieejami", detail: "Šai stundai nav derīgas sniega prognozes." };
    if (snow.value === 0 && ["clear", "warning"].includes(snow.status)) {
      row.title = "Sniegs nav prognozēts";
      row.detail = "Izvēlētajā stundā · 0 cm";
      if (snow.next_snow) {
        row.detail += `; sniegs gaidāms pēc ${snow.next_snow.in_hours} h (${number.format(snow.next_snow.depth_cm)} cm).`;
        row.reason = `Sniegs gaidāms pēc ${snow.next_snow.in_hours} h, lai gan izvēlētajā stundā tā vēl nav.`;
      } else if (snow.status === "warning") {
        row.detail += "; prognozes turpinājumā iespējama sniega sega.";
        row.reason = "Prognozes turpinājumā iespējama sniega sega.";
      }
    } else if (Number.isFinite(snow.value) && snow.value > 0) {
      row.title = snow.status === "restriction" ? "Prognozēta sniega sega" : "Prognozēta neliela sniega sega";
      row.detail = `${number.format(snow.value)} cm izvēlētajā stundā.`;
      row.reason = `Izvēlētajā stundā prognozēta ${number.format(snow.value)} cm sniega sega.`;
    } else if (snow.label === "Prognoze novecojusi") {
      row.detail = "Sniega prognozes avots ir novecojis.";
    }
    return row;
  }

  function frostCondition(frost = {}) {
    const row = { model: "frost", status: frost.status || "unavailable", title: "Sasalumu nevar novērtēt", detail: "Šai stundai nav derīga sasaluma novērtējuma." };
    if (frost.status === "clear") {
      row.title = "Sasalums nav konstatēts";
      row.detail = "Augsnes modelis nerāda sasalumu.";
    } else if (frost.status === "restriction") {
      row.title = "Modelis rāda sasalušu augsni";
      row.detail = "Sasaluma dēļ izkliede ir ierobežota.";
      row.reason = "Modelis rāda sasalušu augsni.";
    } else if (frost.status === "warning") {
      const thawing = frost.independent === 4;
      row.title = thawing ? "Augsne ir daļēji atkususi" : "Augsne sāk sasalt";
      row.detail = thawing ? "Augsne vēl nav pilnībā atkususi." : "Modelis rāda sasalšanas pazīmes.";
      row.reason = thawing ? "Augsne vēl nav pilnībā atkususi." : "Modelis rāda, ka augsne sāk sasalt.";
    } else if (frost.label === "Nākotnes stundai prognozes nav") {
      row.detail = "Nākotnes stundai sasaluma prognozes nav; pieejami tikai novērojumi.";
    } else if (frost.label === "Mērījums novecojis") {
      row.detail = "Sasaluma novērtējuma avots ir novecojis.";
    }
    if (Number.isFinite(frost.value)) {
      const precision = Math.abs(frost.value) < .05 ? new Intl.NumberFormat("lv-LV", { maximumFractionDigits: 3 }) : number;
      row.detail += ` 15 cm augsnes novērtējums: ${precision.format(frost.value)} °C.`;
    }
    if (frost.carried_forward && frost.data_time_utc) {
      const time = sourceTime.format(new Date(frost.data_time_utc)).replace(/:(\d{2})$/, ".$1");
      const update = frost.data_state === "delayed" ? "Atjaunošana kavējas." : "Gaida jaunāko aprēķinu.";
      row.detail = `Pēc ${time} novērojumiem. ${row.detail} ${update}`;
    }
    return row;
  }

  function describe(result) {
    const conditions = [snowCondition(result.models?.snow), frostCondition(result.models?.frost)];
    const decision = {
      clear: { title: "Ierobežojums nav konstatēts", explanation: "", advice: "Pārbaudiet lauku un pārējos izkliedes noteikumus." },
      warning: { title: "Brīdinājums pirms izkliedes", explanation: "", advice: "Pirms izkliedes pārbaudiet faktiskos apstākļus laukā." },
      restriction: { title: "Izkliede ir ierobežota", explanation: "", advice: "Neizkliedējiet uz sasalušas vai sniega klātas augsnes." },
      insufficient: { title: "Risku nevar pilnībā novērtēt", explanation: "", advice: "Datu trūkums nenozīmē, ka izkliede ir pieļaujama. Pārbaudiet lauku." },
    }[result.status] || { title: "Risku nevar novērtēt", explanation: "", advice: "Pārbaudiet lauka apstākļus." };
    if (["restriction", "warning"].includes(result.status)) {
      decision.explanation = conditions.filter(row => row.status === result.status).map(row => row.reason).filter(Boolean).join(" ");
    } else if (result.status === "insufficient") {
      const missing = conditions.filter(row => ["unavailable", "unassessed"].includes(row.status));
      decision.explanation = missing.length === 2 ? "Trūkst derīgu sniega un sasaluma datu."
        : missing[0]?.model === "snow" ? "Trūkst derīgas sniega prognozes."
          : missing[0]?.model === "frost" ? "Trūkst šīs stundas sasaluma datu."
            : "Šajā arhīva versijā mitruma risks vēl nebija novērtēts.";
    }
    return { ...decision, status: result.status, symbol: symbols[result.status] || "–", conditions };
  }

  function render(result, timeLabel = "") {
    const summary = describe(result);
    const get = id => document.getElementById(`result${id}`);
    get("Icon").textContent = summary.symbol;
    get("Status").textContent = summary.title;
    get("Time").textContent = timeLabel;
    get("Explanation").textContent = summary.explanation;
    get("Explanation").hidden = !summary.explanation;
    get("Advice").textContent = summary.advice;
    get("Technical").hidden = false;
    get("Reasons").replaceChildren(...summary.conditions.map(condition => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = `condition-row ${condition.status}`;
      button.dataset.conditionModel = condition.model;
      button.setAttribute("aria-label", `${condition.title}. ${condition.detail} Skatīt ${condition.model === "snow" ? "sniega" : "sasaluma"} datus.`);
      const icon = document.createElement("span");
      icon.className = "condition-icon"; icon.textContent = symbols[condition.status] || "–"; icon.setAttribute("aria-hidden", "true");
      const copy = document.createElement("span"); copy.className = "condition-copy";
      const title = document.createElement("strong"); title.textContent = condition.title;
      const detail = document.createElement("small"); detail.textContent = condition.detail;
      copy.append(title, detail);
      const arrow = document.createElement("span"); arrow.className = "condition-arrow"; arrow.textContent = "↗"; arrow.setAttribute("aria-hidden", "true");
      button.append(icon, copy, arrow);
      button.addEventListener("click", () => document.dispatchEvent(new CustomEvent("kiri:layer", { detail: condition.model })));
      return button;
    }));
  }

  function loading() {
    document.getElementById("resultIcon").textContent = "…";
    document.getElementById("resultTime").textContent = "";
    document.getElementById("resultAdvice").textContent = "";
    document.getElementById("resultExplanation").hidden = true;
    document.getElementById("resultTechnical").hidden = true;
  }
  const api = { describe, render, loading };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  if (typeof window !== "undefined") window.KiriRiskSummary = api;
})();
