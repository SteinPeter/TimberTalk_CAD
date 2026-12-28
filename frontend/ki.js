/* Freies Modell mit KI: Beschreibung senden, Antworten zeigen, Modell bauen lassen.
   Texte der KI kommen nur über textContent auf die Seite, nie als HTML. */
import {
  $, API, createElement, loadModel, request, showNotice, showPlaceholder, updateDisplay, wantedId,
} from "./gemeinsam.js";

const EMPTY_TEXT = "Noch kein Modell. Beschreiben Sie, was gebaut werden soll.";
const state = {
  design: null, // Antwort von GET /ai/designs/{id}; null = noch nicht angelegt
  models: [],
  working: false,
  building: false,
};

const designPath = () => `${API}/ai/designs/${state.design.id}`;
const latestVersion = () => state.design?.messages.findLast((message) => message.part_count != null);
const needsBuild = () => latestVersion() != null && state.design.build?.status !== "ok";
const notice = (message, error = false) => showNotice("ki-notice", message, error);

/* --- Anzeige --- */

function busy(value) {
  state.working = value;
  updateDisplay("ki", { working: value });
  renderControls();
}

function renderControls() {
  const available = state.models.some((model) => model.available);
  $("ki-send").disabled = state.working || !available;
  $("ki-text").readOnly = state.working;
  $("ki-model").disabled = state.working || !available;
  $("ki-new").disabled = state.working || state.design == null;
  $("ki-rebuild").hidden = state.working || !needsBuild();
}

function renderModels() {
  $("ki-model").replaceChildren(...state.models.map((model) => {
    const option = new Option(model.available ? model.label : `${model.label} (Schlüssel fehlt)`, model.id);
    option.disabled = !model.available;
    return option;
  }));
  const first = state.models.find((model) => model.available);
  $("ki-model").value = (first || state.models[0])?.id ?? "";
  $("ki-setup").hidden = first != null;
}

function versionText(message) {
  const parts = `${message.part_count} ${message.part_count === 1 ? "Bauteil" : "Bauteile"}`;
  if (message !== latestVersion()) return `Frühere Fassung · ${parts}`;
  if (state.building) return `Modell wird gebaut · ${parts}`;
  const status = state.design.build?.status;
  return `${status === "ok" ? "Modell gebaut" : status === "failed" ? "Bau gescheitert" : "Noch nicht gebaut"} · ${parts}`;
}

function renderConversation() {
  const messages = state.design?.messages ?? [];
  $("ki-badge").textContent = state.design ? `Freies Modell #${state.design.id}` : "Noch kein Modell";
  $("ki-messages").hidden = !messages.length;
  $("ki-messages").replaceChildren(...messages.map((message) => {
    const own = message.role === "user";
    const box = createElement("div", `message ${message.role}`);
    box.append(createElement("strong", "", own ? "Sie" : message.model_label), createElement("p", "", message.text));
    if (message.part_count != null) box.append(createElement("div", "muted small", versionText(message)));
    return box;
  }));
  $("ki-messages").scrollTop = $("ki-messages").scrollHeight;
  $("ki-text").placeholder = messages.length
    ? "Zum Beispiel: Mach das Dach 50 cm tiefer."
    : "Zum Beispiel: Terrassendach, 4 m breit und 3 m tief, KVH Fichte.";
  const count = (value) => value.toLocaleString("de-DE");
  $("ki-tokens").textContent = messages.length
    ? `Verbrauch dieses Modells: ${count(state.design.input_tokens)} Token gesendet · ${count(state.design.output_tokens)} Token erhalten`
    : "Noch keine Token verbraucht.";
  renderControls();
}

function showEmptyView(text, info = "") {
  updateDisplay("ki", { empty: text });
  showPlaceholder("ki", null, "Noch kein Modell", info);
}

function showDesign(design) {
  state.design = design;
  updateDisplay("ki", { id: design?.id ?? null, path: design ? designPath() : null });
  renderConversation();
}

async function showModel() {
  const info = `Echtes GLB-Modell für Freies Modell #${state.design?.id} geladen. Drehen und Zoomen möglich.`;
  const problem = state.design?.build?.status === "ok" ? await loadModel("ki", info) : { missing: true };
  if (problem) showEmptyView(needsBuild() ? "Das Modell ist noch nicht gebaut." : EMPTY_TEXT, problem.message);
}

/** Stückliste, Maße und 3D-Modell zum Stand in state.design zeigen. */
async function showResult() {
  const build = state.design?.build ?? null;
  const built = build?.status === "ok";
  const bom = built ? await request(`${designPath()}/bom`) : null;
  const { laenge_x_mm: x, tiefe_y_mm: y, hoehe_z_mm: z, anzahl_bauteile: count } = build?.kennwerte ?? {};
  updateDisplay("ki", {
    build, bom, specs: built ? [["Außenmaße", `${x} × ${y} × ${z} mm`], ["Bauteile", String(count)]] : [],
  });
  await showModel();
}

/* --- Ablauf --- */

async function reload() {
  showDesign(await request(designPath()));
}

async function build() {
  state.building = true;
  notice("Modell wird gebaut … Das kann bis zu zwei Minuten dauern.");
  updateDisplay("ki", { build: null, bom: null, specs: [] });
  showEmptyView("Modell wird gebaut …");
  renderConversation();
  let failure = null;
  try {
    await request(`${designPath()}/build`, { method: "POST" });
  } catch (error) {
    // Ohne status kam keine Antwort; der Browser liefert dann nur einen englischen Text.
    failure = error.status === undefined
      ? new Error("Die Verbindung ist beim Bauen abgebrochen. Bitte bauen Sie das Modell erneut.")
      : error;
  } finally {
    state.building = false;
  }
  // Auch nach einem Fehler oder Verbindungsabbruch zählt, was das Backend gespeichert hat.
  try {
    await reload();
    await showResult();
  } catch (error) {
    renderConversation();
    throw failure ?? error;
  }
  if (needsBuild()) throw failure ?? new Error("Das Modell ist noch nicht gebaut.");
  notice("");
}

async function send() {
  const text = $("ki-text").value.trim();
  if (!text) throw new Error("Bitte beschreiben Sie, was gebaut werden soll.");
  if (state.design == null) showDesign(await request(`${API}/ai/designs`, { method: "POST" }));
  const known = state.design.messages.length;
  const model = $("ki-model").value;
  notice("Die KI entwirft … Das kann einige Minuten dauern.");
  try {
    showDesign(await request(`${designPath()}/messages`, { method: "POST", body: JSON.stringify({ text, model }) }));
  } catch (error) {
    // 409 oder keine Antwort (status fehlt): Der gespeicherte Stand kann neuer sein als der angezeigte.
    if (error.status !== undefined && error.status !== 409) throw error;
    await reload().catch(() => { throw new Error("Das Backend ist nicht erreichbar. Ihr Text ist noch im Feld."); });
    const arrived = error.status === undefined &&
      state.design.messages.slice(known).some((message) => message.role === "user" && message.text === text);
    if (!arrived) {
      await showResult();
      throw error.status === undefined
        ? new Error("Die Verbindung ist abgebrochen, bevor eine Antwort da war. Der Stand ist neu geladen. Bitte laden Sie die Seite nach kurzer Zeit neu oder senden Sie erneut.")
        : error;
    }
  }
  $("ki-text").value = "";
  if (needsBuild() && state.design.messages.at(-1).part_count != null) await build();
  else notice("");
}

async function runAction(action) {
  if (state.working) return;
  busy(true);
  notice("");
  try { await action(); }
  catch (error) { notice(error.message || "Unbekannter Fehler", true); }
  finally { busy(false); }
}

function newModel() {
  notice("");
  showDesign(null);
  updateDisplay("ki", { build: null, bom: null, specs: [] });
  showEmptyView(EMPTY_TEXT);
  $("ki-text").focus();
}

async function restore() {
  const wanted = wantedId("ki");
  if (wanted == null) return;
  if (!/^[0-9]+$/.test(wanted)) {
    updateDisplay("ki", { id: null });
    throw new Error(`„${wanted}“ ist keine gültige Modellnummer.`);
  }
  try {
    showDesign(await request(`${API}/ai/designs/${wanted}`));
  } catch (error) {
    // Nur wenn es das Modell nicht gibt, die Nummer vergessen; sonst hilft erneutes Laden.
    if (error.status === 404) updateDisplay("ki", { id: null });
    throw new Error(`Freies Modell #${wanted} konnte nicht geladen werden: ${error.message}`);
  }
  const used = state.design.messages.findLast((message) => message.model_id)?.model_id;
  if (state.models.some((model) => model.id === used && model.available)) $("ki-model").value = used;
  await showResult();
  const failed = state.design.build?.status === "failed" && state.design.build.errors;
  if (failed) throw new Error(failed.map((error) => error.meldung).join(" · "));
}

$("ki-form").addEventListener("submit", (event) => {
  event.preventDefault();
  runAction(send);
});
$("ki-new").addEventListener("click", newModel);
$("ki-rebuild").addEventListener("click", () => runAction(build));
updateDisplay("ki", {
  refresh: () => runAction(showModel),
  modelFailed: () => showEmptyView("Das CAD-Modell konnte nicht angezeigt werden."),
});
showEmptyView(EMPTY_TEXT);
renderConversation();
runAction(async () => {
  state.models = await request(`${API}/ai/models`);
  renderModels();
  await restore();
});
