/* Carport-Fragebogen — reines Browser-Frontend für die bestehende FastAPI. */
import {
  $, API, createElement, loadModel, request, showNotice, showPlaceholder, updateDisplay, wantedId,
} from "./gemeinsam.js";

const DEMO_PATH = "/demo/carport_demo.glb";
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
  building: false,
  working: false,
};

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

function busy(value) {
  state.working = value;
  $("form-fields").disabled = value;
  for (const id of ["create-button", "demo-one-button", "demo-two-button", "save-button"]) {
    $(id).disabled = value || (id === "save-button" && state.designId == null);
  }
  updateDisplay("carport", { working: value });
  renderBuildButton();
}

function updateDesignState(data) {
  if (Array.isArray(data.visible_nodes)) state.visible = data.visible_nodes;
  state.errors = Array.isArray(data.errors) ? data.errors : [];
  state.warnings = Array.isArray(data.warnings) ? data.warnings : [];
  state.complete = !!data.complete;
  $("design-badge").textContent = `Entwurf #${state.designId}`;
  updateDisplay("carport", {
    specs: [["Entwurf", `#${state.designId}`], ["Validierung", state.complete ? "Vollständig" : "Noch unvollständig"]],
  });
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

function showBuild(build, bom) {
  state.build = build;
  updateDisplay("carport", { build, bom });
}

// Bau, Stückliste und 3D-Modell zum gespeicherten Antwortstand holen.
// Ob ein Bau noch dazu passt, entscheidet allein das Backend.
async function loadResult() {
  showBuild(null, null);
  const { build } = await request(`${API}/designs/${state.designId}`);
  const bom = build?.status === "ok" ? await request(`${API}/designs/${state.designId}/bom`) : null;
  showBuild(build, bom);
  await showModel();
}

async function buildModel() {
  await saveAnswers(); // Gebaut wird immer der gespeicherte Stand.
  const blocker = buildBlocker();
  if (blocker) {
    showNotice("notice", `Das Modell wurde nicht gebaut. ${blocker}`, true);
    return;
  }
  state.building = true;
  showBuild(null, null);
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
  showNotice("notice", "Das Modell ist gebaut. Stückliste und Dateien stehen unter der 3D-Ansicht.");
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
  updateDisplay("carport", { id: design.id, path: `${API}/designs/${design.id}` });
  updateDesignState(design);
  renderFields();
  renderReview();
  showBuild(null, null);
}

async function restoreDesign() {
  const wanted = wantedId("carport");
  if (wanted == null) return;
  if (!/^[0-9]+$/.test(wanted)) {
    updateDisplay("carport", { id: null });
    showNotice("notice", `„${wanted}“ ist keine gültige Entwurfsnummer. Bitte einen neuen Entwurf anlegen.`, true);
    return;
  }
  let design;
  try {
    design = await request(`${API}/designs/${wanted}`);
  } catch (error) {
    // Nur wenn es den Entwurf nicht gibt, die Nummer vergessen; sonst hilft erneutes Laden.
    if (error.status === 404) updateDisplay("carport", { id: null });
    showNotice("notice", `Entwurf #${wanted} konnte nicht geladen werden: ${error.message}`, true);
    return;
  }
  if (design.template_revision !== state.template.template_revision) {
    updateDisplay("carport", { id: null });
    showNotice("notice", `Entwurf #${wanted} gehört zu einer anderen Fassung des Fragebogens (${design.template_revision}) und kann hier nicht mehr bearbeitet werden. Bitte einen neuen Entwurf anlegen.`, true);
    return;
  }
  showDesign(design);
  $("save-status").textContent = `Entwurf #${design.id} wiederhergestellt`;
  try {
    await loadResult();
  } catch (error) {
    showNotice("notice", `Der Bau zu Entwurf #${design.id} konnte nicht geladen werden: ${error.message}`, true);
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

function showDemo(reason) {
  showPlaceholder("carport", DEMO_PATH, "Demo-Modell",
    reason || "Das angezeigte Modell ist ein Demo-Modell, bis eine echte GLB-Datei verfügbar ist.");
}

async function showModel() {
  if (state.designId == null) { showDemo(); return; }
  const problem = await loadModel("carport", `Echtes GLB-Modell für Entwurf #${state.designId} geladen. Drehen und Zoomen möglich.`);
  if (problem?.missing) showDemo(`Demo-Modell · Entwurf #${state.designId} hat noch kein 3D-Modell.`);
  else if (problem) showDemo(`Demo-Modell · Die echte 3D-Datei konnte nicht geladen werden: ${problem.message}`);
}

async function runAction(action) {
  if (state.working) return;
  busy(true);
  showNotice("notice", "");
  try { await action(); }
  catch (error) { showNotice("notice", error.message || "Unbekannter Fehler", true); }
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
  showNotice("notice", state.complete
    ? `Demo ${spaces}: Alle Pflichtangaben sind vollständig.`
    : `Demo ${spaces}: Bitte die Backend-Meldungen prüfen.`, !state.complete);
}

async function init() {
  $("create-button").addEventListener("click", () => runAction(async () => {
    await newDesign();
    await showModel();
    showNotice("notice", "Der Entwurf ist angelegt. Füllen Sie die Felder aus und speichern Sie die Antworten.");
  }));
  $("demo-one-button").addEventListener("click", () => runAction(() => applyDemo(1)));
  $("demo-two-button").addEventListener("click", () => runAction(() => applyDemo(2)));
  $("answers-form").addEventListener("submit", (event) => {
    event.preventDefault();
    runAction(async () => {
      const result = await saveAnswers();
      showNotice("notice", result.complete ? "Gespeichert: Alle Pflichtangaben sind vollständig." : "Gespeichert: Die markierten Angaben bitte prüfen.", false);
    });
  });
  $("build-button").addEventListener("click", () => runAction(buildModel));
  updateDisplay("carport", {
    specs: [["Entwurf", "–"], ["Validierung", "–"]],
    refresh: () => runAction(showModel),
    modelFailed: () => showDemo("Das CAD-Modell konnte nicht angezeigt werden. Das Demo-Modell wird geladen."),
  });
  showDemo();
  busy(true);
  await refreshHealth();
  try {
    await loadTemplate();
  }
  catch (error) {
    showNotice("notice", `Der Fragebogen konnte nicht geladen werden: ${error.message}. Prüfen Sie, ob das Backend mit Datenbank gestartet ist.`, true);
    for (const id of ["create-button", "demo-one-button", "demo-two-button"]) $(id).disabled = true;
    return;
  }
  await restoreDesign();
  busy(false);
}

init();
