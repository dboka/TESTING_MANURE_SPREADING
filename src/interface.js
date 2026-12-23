/* Small, dependency-free welcome, layer navigation and guided help. */
(function () {
  const dialog = document.getElementById("welcomeDialog");
  const tour = document.getElementById("tourCard");
  const steps = [
    { layer: "risk", title: "Sāciet ar riska karti", text: "Izvēlieties vietu Latvijā. Krāsa rāda novērtējumu; klikšķis atver konkrētās šūnas pamatojumu." },
    { layer: "frost", title: "Pārbaudiet sasalumu", text: "Šeit redzams augsnes termiskais stāvoklis. Izvēlieties šūnu, lai apskatītu modeļa datus." },
    { layer: "snow", title: "Apskatiet sniega prognozi", text: "Ar laika slīdni pārskatiet nākamās stundas. Pirms izkliedes pārbaudiet faktiskos apstākļus laukā." },
    { layer: "precipitation", title: "Pārskatiet nokrišņus", text: "Mitruma skatā redzama nokrišņu prognoze pa stundām. Augsnes pārmitrumu pārbaudiet laukā." },
  ].filter(item => !document.querySelector(`[data-layer="${item.layer}"]`)?.disabled);
  let step = 0;
  let returnFocus;
  let highlighted;

  function setLayer(layer) {
    if (document.querySelector(`[data-layer="${layer}"]`)?.disabled) return;
    document.dispatchEvent(new CustomEvent("kiri:layer", { detail: layer }));
  }
  function closeWelcome() {
    if (dialog.open) dialog.close();
  }
  function endTour() {
    if (tour.hidden) return;
    highlighted?.classList.remove("tour-target");
    highlighted = null;
    tour.hidden = true;
    if (returnFocus && returnFocus !== document.body) returnFocus.focus();
    else document.querySelector("[data-layer].is-active")?.focus();
  }
  function positionTour() {
    if (!highlighted || tour.hidden) return;
    const box = highlighted.getBoundingClientRect();
    const width = Math.min(328, window.innerWidth - 24);
    const left = Math.max(12, Math.min(box.left + box.width / 2 - width / 2, window.innerWidth - width - 12));
    tour.style.left = `${left}px`;
    tour.style.top = `${Math.min(box.bottom + 16, window.innerHeight - tour.offsetHeight - 12)}px`;
    tour.style.setProperty("--arrow-left", `${Math.max(20, Math.min(width - 20, box.left + box.width / 2 - left))}px`);
  }
  function showStep() {
    highlighted?.classList.remove("tour-target");
    const current = steps[step];
    setLayer(current.layer);
    highlighted = document.querySelector(`[data-layer="${current.layer}"]`);
    highlighted.classList.add("tour-target");
    document.getElementById("tourProgress").textContent = `${step + 1} / ${steps.length}`;
    document.getElementById("tourTitle").textContent = current.title;
    document.getElementById("tourText").textContent = current.text;
    document.getElementById("tourPrevious").disabled = step === 0;
    document.getElementById("tourNext").textContent = step === steps.length - 1 ? "Sākt darbu ✓" : "Tālāk →";
    tour.hidden = false;
    positionTour();
    tour.focus({ preventScroll: true });
  }
  function openWelcome(rules = false) {
    endTour();
    returnFocus = document.activeElement;
    document.getElementById("legalDetails").open = rules;
    dialog.showModal();
  }
  document.querySelectorAll("[data-layer]").forEach(button => {
    button.addEventListener("click", () => { endTour(); setLayer(button.dataset.layer); });
  });
  document.querySelectorAll("[data-intro-layer]").forEach(button => {
    const icon = document.querySelector(`[data-layer="${button.dataset.introLayer}"] svg`).cloneNode(true);
    button.querySelector(".rule-symbol").replaceChildren(icon);
    if (button.disabled) return;
    button.addEventListener("click", () => {
      closeWelcome();
      step = steps.findIndex(item => item.layer === button.dataset.introLayer);
      showStep();
    });
  });
  document.getElementById("guideButton").addEventListener("click", () => openWelcome());
  document.querySelectorAll("[data-open-rules]").forEach(button => button.addEventListener("click", () => openWelcome(true)));
  document.getElementById("welcomeClose").addEventListener("click", closeWelcome);
  document.getElementById("enterMap").addEventListener("click", closeWelcome);
  document.getElementById("startTour").addEventListener("click", () => { closeWelcome(); step = 0; showStep(); });
  document.getElementById("tourNext").addEventListener("click", () => { if (++step >= steps.length) { endTour(); setLayer("risk"); } else showStep(); });
  document.getElementById("tourPrevious").addEventListener("click", () => { step = Math.max(0, step - 1); showStep(); });
  document.getElementById("tourClose").addEventListener("click", endTour);
  window.addEventListener("resize", positionTour);
  document.addEventListener("keydown", event => { if (event.key === "Escape" && !tour.hidden) { endTour(); event.preventDefault(); event.stopPropagation(); } });
  openWelcome();
  window.addEventListener("pageshow", event => { if (event.persisted && !dialog.open) openWelcome(); });
})();
