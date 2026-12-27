/* TimberTalk CAD — reines Browser-Frontend für die bestehende FastAPI. */
(() => {
  "use strict";
  const API = "/api/cad";
  const DEMO_PATH = "/demo/carport_demo.glb";
  const $ = (id) => document.getElementById(id);
  const state = {
    template: null,
    designId: null,
    visible: [],
    answers: {},
    confirmations: new Set(),
    errors: [],
    warnings: [],
    complete: false,
    build: null, // Bau des gespeicherten Antwortstands (build aus GET /designs/{id})
    bom: null,
    building: false,
    working: false,
    objectUrl: null,
    modelToken: 0,
  };

  const DOWNLOADS = [
    ["pdf", "Stückliste (PDF)"],
    ["csv", "Stückliste (CSV für Excel)"],
    ["fcstd", "CAD-Datei (FreeCAD)"],
    ["glb", "3D-Modell (GLB)"],
  ];

  const DEMO_COMMON = {
    intended_use: "vehicle_parking",
    inner_depth: 5000,
    inner_clear_height: 2500,
    width_limit_status: "unlimited",
    depth_limit_status: "unlimited",
    height_limit_status: "unlimited",
    roof_form: "mono_pitch",
    roof_fall_direction: "front",
    post_section_width: 140,
    post_section_depth: 140,
    beam_section_width: 140,
    beam_section_height: 220,
    roof_overhang: 250,
  };

  function setNotice(message, error = false) {
    const el = $("notice");
    el.hidden = !message;
    el.textContent = message || "";
    el.classList.toggle("error", error);
  }

  function busy(value) {
    state.working = value;
    $("form-fields").disabled = value;
    for (const id of ["create-button", "demo-one-button", "demo-two-button", "save-button", "refresh-model-button"]) {
      $(id).disabled = value || (id === "save-button" && state.designId == null);
    }
    renderBuildButton();
  }

  async function request(url, options = {}) {
    const response = await fetch(url, {
      ...options,
      headers: { "Accept": "application/json", ...(options.body ? { "Content-Type": "application/json" } : {}), ...options.headers },
    });
    const contentType = response.headers.get("content-type") || "";
    const payload = contentType.includes("json") ? await response.json() : null;
    if (!response.ok) {
      const message = payload?.errors?.map((e) => e.meldung).filter(Boolean).join(" · ") ||
        payload?.detail?.map?.((e) => e.msg).join(" · ") ||
        `Serverfehler ${response.status}`;
      const error = new Error(message);
      error.status = response.status;
      throw error;
    }
    return payload;
  }

  function updateDesignState(data) {
    if (Array.isArray(data.visible_nodes)) state.visible = data.visible_nodes;
    state.errors = Array.isArray(data.errors) ? data.errors : [];
    state.warnings = Array.isArray(data.warnings) ? data.warnings : [];
    state.complete = !!data.complete;
    $("design-badge").textContent = `Entwurf #${state.designId}`;
    $("spec-id").textContent = `#${state.designId}`;
    $("spec-complete").textContent = state.complete ? "Vollständig" : "Noch unvollständig";
  }

  function createElement(tag, className = "", text = "") {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (text) element.textContent = text;
    return element;
  }

  function issuesFor(id, list) { return list.filter((issue) => issue.node === id); }

  // Textfelder statt type=number: So kann ein ungültiger Wert ans Backend
  // gehen und dort seine konkrete Fehlermeldung auslösen.
  function readAnswer(raw, type) {
    const text = raw.trim();
    if (text === "") return null;
    if (type === "integer" && /^[-+]?\d+$/.test(text)) return Number(text);
    if (type === "number" && /^[-+]?(?:\d+(?:[.,]\d+)?|[.,]\d+)$/.test(text)) return Number(text.replace(",", "."));
    return text;
  }

  function renderFields() {
    const holder = $("form-fields");
    holder.replaceChildren();
    if (state.designId == null || !state.template) {
      holder.append(createElement("p", "empty", "Bitte erst einen Entwurf anlegen."));
      return;
    }
    const sortedNodes = [...state.template.nodes].sort((a, b) => a.order - b.order);
    const nodes = sortedNodes.filter((node) => state.visible.includes(node.id));
    if (!nodes.length) {
      holder.append(createElement("p", "empty", "Es sind derzeit keine Fragen sichtbar."));
      return;
    }
    for (const node of nodes) {
      const field = createElement("div", "field");
      let confirmationInput;
      const id = `field-${node.id}`;
      const label = createElement("label", "", node.question_de);
      label.htmlFor = id;
      if (node.required) label.append(createElement("span", "required", " *"));
      field.append(label);
      const val = state.answers[node.id];
      const previousErrors = issuesFor(node.id, state.errors);
      const previousWarnings = issuesFor(node.id, state.warnings);
      let input;
      if (node.type === "single_choice") {
        input = createElement("select");
        input.append(new Option("Bitte auswählen", ""));
        for (const option of node.options || []) {
          const caption = `${option.label_de || option.value}${option.cad_supported === false ? " (noch nicht CAD-fähig)" : ""}`;
          input.append(new Option(caption, String(option.value)));
        }
        input.value = val == null ? "" : String(val);
      } else {
        input = createElement("input");
        input.type = "text";
        input.inputMode = node.type === "integer" ? "numeric" : "decimal";
        input.autocomplete = "off";
        input.placeholder = node.unit === "mm" ? "Angabe in mm" : node.unit === "deg" ? "Winkel in Grad" : "Wert eingeben";
        input.value = val == null ? "" : String(val);
      }
      input.id = id;
      input.name = node.id;
      input.setAttribute("aria-invalid", previousErrors.length ? "true" : "false");
      input.addEventListener(node.type === "single_choice" ? "change" : "input", () => {
        state.answers[node.id] = node.type === "single_choice" ? input.value || null : readAnswer(input.value, node.type);
        state.confirmations.delete(node.id);
        if (confirmationInput) confirmationInput.checked = false;
        $("save-status").textContent = "Nicht gespeicherte Änderungen";
        input.setAttribute("aria-invalid", "false");
      });
      field.append(input);
      if (node.unit && node.unit !== "count") field.append(createElement("div", "unit", `Einheit: ${node.unit === "deg" ? "Grad (°)" : node.unit}`));
      if (node.help_de) field.append(createElement("p", "help", node.help_de));
      for (const error of previousErrors) field.append(createElement("div", "field-error", error.meldung || error.code));
      for (const warning of previousWarnings) field.append(createElement("div", "field-warning", warning.meldung || warning.code));
      // Backend erwartet bei zwei Stellplätzen eine ausdrückliche Bestätigung
      // der lichten Innenbreite. Auch generische confirmation_required-Fehler können hier bestätigt werden.
      const needConfirm = previousErrors.some((e) => e.code === "confirmation_required") ||
        (node.id === "inner_width" && Number(state.answers.parking_spaces) >= 2);
      if (needConfirm) {
        const confirmLabel = createElement("label", "confirm");
        const checkbox = document.createElement("input");
        confirmationInput = checkbox;
        checkbox.type = "checkbox";
        checkbox.checked = state.confirmations.has(node.id);
        checkbox.setAttribute("aria-label", `Wert ausdrücklich bestätigen: ${node.question_de}`);
        checkbox.addEventListener("change", () => {
          if (checkbox.checked) state.confirmations.add(node.id);
          else state.confirmations.delete(node.id);
          $("save-status").textContent = "Nicht gespeicherte Änderungen";
        });
        confirmLabel.append(checkbox, createElement("span", "", "Diesen Wert ausdrücklich bestätigen"));
        field.append(confirmLabel);
      }
      holder.append(field);
    }
  }

  function renderReview() {
    const review = $("review");
    review.hidden = state.designId == null;
    if (review.hidden) return;
    const errors = state.errors;
    const warnings = state.warnings;
    review.classList.toggle("problem", errors.length > 0);
    $("review-title").textContent = state.complete ? "Entwurf vollständig" : "Entwurf noch unvollständig";
    $("review-text").textContent = `${errors.length} Fehler · ${warnings.length} Hinweise. ${state.complete ? "Alle Pflichtangaben sind beantwortet." : "Bitte die markierten Fragen prüfen und erneut speichern."}`;
    const issues = $("global-issues");
    issues.replaceChildren();
    // Knotenbezogene Fehler stehen direkt unter dem Eingabefeld;
    // allgemeine Fehler ohne Knoten hier in der Zusammenfassung.
    for (const issue of [...errors, ...warnings].filter((e) => e.node == null || !state.visible.includes(e.node))) {
      issues.append(createElement("li", "", issue.meldung || issue.code));
    }
  }

  // Grund, warum gerade nicht gebaut werden kann, sonst null.
  function buildBlocker() {
    if (state.designId == null) return "Bitte zuerst einen Entwurf anlegen.";
    if (!state.complete) return "Bitte erst alle Fragen beantworten und speichern.";
    const unsupported = state.warnings.filter((warning) => warning.code === "cad_not_supported");
    return unsupported.length ? unsupported.map((warning) => warning.meldung).join(" ") : null;
  }

  function renderBuildButton() {
    const blocker = buildBlocker();
    $("build-button").disabled = state.working || blocker != null;
    $("build-info").textContent = state.building
      ? "Modell wird gebaut … Das kann bis zu zwei Minuten dauern."
      : blocker || "Die Antworten werden vor dem Bau gespeichert.";
  }

  function renderResult() {
    const built = state.build?.status === "ok" && state.bom != null;
    $("result").hidden = !built;
    const hints = built ? state.build.checks.filter((check) => check.ok === false) : [];
    $("result-hints").hidden = !hints.length;
    $("result-hint-list").replaceChildren(...hints.map((check) => createElement("li", "", check.meldung)));
    $("bom-rows").replaceChildren(...(built ? state.bom.rows : []).map((row) => {
      const line = createElement("tr");
      const cells = [row.bauteil, row.querschnitt_mm.join(" × "), row.laenge_mm, row.anzahl, row.volumen_m3.replace(".", ",")];
      line.append(...cells.map((cell) => createElement("td", "", String(cell))));
      return line;
    }));
    const kinds = built ? DOWNLOADS.filter(([kind]) => state.build.files.includes(kind)) : [];
    $("downloads").replaceChildren(...kinds.map(([kind, caption]) => {
      const link = createElement("a", "button secondary", caption);
      // Zeitpunkt des Baus in der Adresse: Der Browser liefert nie die Datei eines alten Baus aus dem Cache.
      link.href = `${API}/designs/${state.designId}/files/${kind}?gebaut=${encodeURIComponent(state.build.built_at)}`;
      link.download = "";
      return link;
    }));
  }

  // Bau, Stückliste und 3D-Modell zum gespeicherten Antwortstand holen.
  // Ob ein Bau noch dazu passt, entscheidet allein das Backend.
  async function loadResult() {
    state.build = null;
    state.bom = null;
    renderResult();
    state.build = (await request(`${API}/designs/${state.designId}`)).build;
    if (state.build?.status === "ok") state.bom = await request(`${API}/designs/${state.designId}/bom`);
    renderResult();
    await loadModel();
  }

  async function buildModel() {
    await saveAnswers(); // Gebaut wird immer der gespeicherte Stand.
    const blocker = buildBlocker();
    if (blocker) {
      setNotice(`Das Modell wurde nicht gebaut. ${blocker}`, true);
      return;
    }
    state.building = true;
    state.build = null;
    renderResult();
    renderBuildButton();
    try {
      await request(`${API}/designs/${state.designId}/build`, { method: "POST" });
    } catch (error) {
      // Ein gescheiterter Bau ersetzt den alten: Anzeige auffrischen, aber die Meldung des Baus zeigen.
      await loadResult().catch(() => {});
      throw error;
    } finally {
      state.building = false;
    }
    await loadResult();
    setNotice("Das Modell ist gebaut. Stückliste und Dateien stehen unter der 3D-Ansicht.");
  }

  async function refreshHealth() {
    try {
      const health = await request(`${API}/health`);
      const good = health.status === "ok" && health.db === "verbunden";
      $("connection-dot").className = `dot ${good ? "good" : "bad"}`;
      $("connection-text").textContent = good ? "Backend verbunden" : `Backend: ${health.db || "nicht bereit"}`;
    } catch (error) {
      $("connection-dot").className = "dot bad";
      $("connection-text").textContent = "Backend nicht erreichbar";
    }
  }

  async function loadTemplate() {
    state.template = await request(`${API}/templates/carport`);
    $("template-info").hidden = false;
    $("template-info").textContent = `${state.template.title} · Revision ${state.template.template_revision}`;
  }

  async function newDesign() {
    const design = await request(`${API}/designs`, {
      method: "POST",
      body: JSON.stringify({ template_id: "carport" }),
    });
    showDesign(design);
    $("save-status").textContent = `Entwurf #${state.designId} angelegt`;
    showDemo();
    return design;
  }

  function showDesign(design) {
    state.designId = design.id;
    state.answers = { ...(design.answers || {}) };
    state.confirmations = new Set(design.confirmations || []);
    state.build = null;
    state.bom = null;
    updateDesignState(design);
    setAddress(design.id);
    renderFields();
    renderReview();
    renderResult();
  }

  // Entwurfsnummer in der Adresse merken, damit Neuladen den Entwurf behält.
  function setAddress(designId) {
    const url = new URL(location.href);
    if (designId == null) url.searchParams.delete("entwurf");
    else url.searchParams.set("entwurf", designId);
    history.replaceState(null, "", url);
  }

  async function restoreDesign() {
    const wanted = new URLSearchParams(location.search).get("entwurf");
    if (wanted == null) return;
    if (!/^[0-9]+$/.test(wanted)) {
      setAddress(null);
      setNotice(`„${wanted}“ ist keine gültige Entwurfsnummer. Bitte einen neuen Entwurf anlegen.`, true);
      return;
    }
    let design;
    try {
      design = await request(`${API}/designs/${wanted}`);
    } catch (error) {
      // Nur wenn es den Entwurf nicht gibt, die Nummer vergessen; sonst hilft erneutes Laden.
      if (error.status === 404) setAddress(null);
      setNotice(`Entwurf #${wanted} konnte nicht geladen werden: ${error.message}`, true);
      return;
    }
    if (design.template_revision !== state.template.template_revision) {
      setAddress(null);
      setNotice(`Entwurf #${wanted} gehört zu einer anderen Fassung des Fragebogens (${design.template_revision}) und kann hier nicht mehr bearbeitet werden. Bitte einen neuen Entwurf anlegen.`, true);
      return;
    }
    showDesign(design);
    $("save-status").textContent = `Entwurf #${design.id} wiederhergestellt`;
    try {
      await loadResult();
    } catch (error) {
      setNotice(`Der Bau zu Entwurf #${design.id} konnte nicht geladen werden: ${error.message}`, true);
    }
  }

  async function saveAnswers() {
    if (state.designId == null) throw new Error("Bitte zuerst einen Entwurf anlegen.");
    // PUT ersetzt den kompletten Stand: niemals nur das zuletzt bearbeitete Feld senden.
    const result = await request(`${API}/designs/${state.designId}/answers`, {
      method: "PUT",
      body: JSON.stringify({ answers: state.answers, confirmations: [...state.confirmations] }),
    });
    updateDesignState(result);
    $("save-status").textContent = state.complete ? "Gespeichert · vollständig" : "Gespeichert · bitte Meldungen prüfen";
    renderFields();
    renderReview();
    await loadResult();
    return result;
  }

  function revokeOldModel() {
    if (state.objectUrl) URL.revokeObjectURL(state.objectUrl);
    state.objectUrl = null;
  }

  function showDemo(reason) {
    revokeOldModel();
    $("carport-viewer").src = DEMO_PATH;
    $("viewer-badge").textContent = "Demo-Modell";
    $("viewer-badge").classList.remove("real");
    $("viewer-info").textContent = reason || "Das angezeigte Modell ist ein Demo-Modell, bis eine echte GLB-Datei verfügbar ist.";
  }

  async function loadModel() {
    const token = ++state.modelToken;
    if (state.designId == null) { showDemo(); return; }
    try {
      const response = await fetch(`${API}/designs/${state.designId}/files/glb`, { cache: "no-store" });
      if (token !== state.modelToken) return;
      if (!response.ok) {
        if (response.status === 404) {
          let payload = null;
          try { payload = await response.json(); } catch (_) { /* keine JSON-Antwort */ }
          if (payload?.errors?.some((item) => item.code === "not_built")) {
            showDemo(`Demo-Modell · Entwurf #${state.designId} hat noch kein 3D-Modell.`);
            return;
          }
        }
        throw new Error(`GLB-Datei nicht verfügbar (HTTP ${response.status})`);
      }
      const blob = await response.blob();
      const signature = await blob.slice(0, 4).text();
      if (signature !== "glTF") throw new Error("Die Antwort enthält keine GLB-Datei.");
      if (token !== state.modelToken) return;
      revokeOldModel();
      state.objectUrl = URL.createObjectURL(blob);
      $("carport-viewer").src = state.objectUrl;
      $("viewer-badge").textContent = "CAD-Modell";
      $("viewer-badge").classList.add("real");
      $("viewer-info").textContent = `Echtes GLB-Modell für Entwurf #${state.designId} geladen. Drehen und Zoomen möglich.`;
    } catch (error) {
      if (token !== state.modelToken) return;
      showDemo(`Demo-Modell · Die echte 3D-Datei konnte nicht geladen werden: ${error.message}`);
    }
  }

  async function runAction(action) {
    if (state.working) return;
    busy(true);
    setNotice("");
    try { await action(); }
    catch (error) { setNotice(error.message || "Unbekannter Fehler", true); }
    finally { busy(false); }
  }

  async function applyDemo(spaces) {
    await newDesign();
    state.answers = {
      ...DEMO_COMMON,
      parking_spaces: spaces,
      inner_width: spaces === 1 ? 3200 : 6200,
      roof_pitch: spaces === 1 ? 5 : 25,
    };
    state.confirmations = new Set(spaces === 2 ? ["inner_width"] : []);
    await saveAnswers();
    setNotice(state.complete
      ? `Demo ${spaces}: Alle Pflichtangaben sind vollständig.`
      : `Demo ${spaces}: Bitte die Backend-Meldungen prüfen.`, !state.complete);
  }

  async function init() {
    $("create-button").addEventListener("click", () => runAction(async () => {
      await newDesign();
      await loadModel();
      setNotice("Der Entwurf ist angelegt. Füllen Sie die Felder aus und speichern Sie die Antworten.");
    }));
    $("demo-one-button").addEventListener("click", () => runAction(() => applyDemo(1)));
    $("demo-two-button").addEventListener("click", () => runAction(() => applyDemo(2)));
    $("answers-form").addEventListener("submit", (event) => {
      event.preventDefault();
      runAction(async () => {
        const result = await saveAnswers();
        setNotice(result.complete ? "Gespeichert: Alle Pflichtangaben sind vollständig." : "Gespeichert: Die markierten Angaben bitte prüfen.", false);
      });
    });
    $("build-button").addEventListener("click", () => runAction(buildModel));
    $("refresh-model-button").addEventListener("click", () => runAction(loadModel));
    const viewer = $("carport-viewer");
    viewer.addEventListener("load", () => { $("viewer-error").hidden = true; });
    viewer.addEventListener("error", () => {
      if (state.objectUrl) {
        showDemo("Das CAD-Modell konnte nicht angezeigt werden. Das Demo-Modell wird geladen.");
      } else {
        const error = $("viewer-error");
        error.textContent = "Das Demo-Modell konnte nicht geladen werden.";
        error.hidden = false;
      }
    });
    const viewerTimeout = setTimeout(() => {
      const error = $("viewer-error");
      error.textContent = "Die 3D-Ansicht konnte nicht gestartet werden. Prüfen Sie die Internetverbindung und laden Sie die Seite neu.";
      error.hidden = false;
    }, 10000);
    customElements.whenDefined("model-viewer").then(() => clearTimeout(viewerTimeout));
    showDemo();
    busy(true);
    await refreshHealth();
    try {
      await loadTemplate();
    }
    catch (error) {
      setNotice(`Der Fragebogen konnte nicht geladen werden: ${error.message}. Prüfen Sie, ob das Backend mit Datenbank gestartet ist.`, true);
      for (const id of ["create-button", "demo-one-button", "demo-two-button"]) $(id).disabled = true;
      return;
    }
    await restoreDesign();
    busy(false);
  }

  init();
})();
