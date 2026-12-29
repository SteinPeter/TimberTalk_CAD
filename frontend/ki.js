/* Freies Modell mit KI: Beschreibung senden, Antworten zeigen, Modell bauen lassen.
   Texte der KI kommen nur über textContent auf die Seite, nie als HTML. */
import {
  $, API, createElement, loadModel, request, showArea, showNotice, showPlaceholder, updateDisplay, wantedId,
} from "./gemeinsam.js";
import { chooseModel, chosenModel, hasModel, setModels } from "./bauteile.js";
import { loadUsage, showCode } from "./verbrauch.js";

const MAX_POINTS = 3; // so viele Fehler nennt die Meldung während der Korrektur
const EMPTY_TEXT = "Noch kein Modell. Beschreiben Sie, was gebaut werden soll.";
const state = {
  design: null, // Antwort von GET /ai/designs/{id}; null = noch nicht angelegt
  working: false,
  current: null, // laufende Aktion als Promise
  report: null, // wohin Meldungen gehen: ans Gespräch oder unter die 3D-Ansicht
  building: false,
  correcting: false, // die Prüfung hat neue Fehler gefunden, eine Korrektur läuft
};

const designPath = () => `${API}/ai/designs/${state.design.id}`;
const latestVersion = () => state.design?.messages.findLast((message) => message.part_count != null);
const needsBuild = () => latestVersion() != null && state.design.build?.status !== "ok";
const reportHere = (message, error = false) => showNotice("ki-notice", message, error);
const reportBelowModel = (message, error = false) => updateDisplay("ki", { status: message ? { message, error } : null });
const notice = (message, error = false) => state.report(message, error);

/* --- Anzeige --- */

function busy(value) {
  state.working = value;
  updateDisplay("ki", { working: value });
  renderControls();
}

function renderControls() {
  const available = hasModel();
  $("ki-send").disabled = state.working || !available;
  $("ki-text").readOnly = state.working;
  $("ki-model").disabled = state.working || !available;
  $("ki-new").disabled = state.working || state.design == null;
  $("ki-rebuild").hidden = state.working || !needsBuild();
}

function versionText(message) {
  const parts = `${message.part_count} ${message.part_count === 1 ? "Bauteil" : "Bauteile"}`;
  if (message !== latestVersion()) return `Frühere Fassung · ${parts}`;
  if (state.building) return `Modell wird gebaut · ${parts}`;
  if (state.correcting) return `Wird korrigiert · ${parts}`;
  const status = state.design.build?.status;
  return `${status === "ok" ? "Modell gebaut" : status === "failed" ? "Bau gescheitert" : "Noch nicht gebaut"} · ${parts}`;
}

function renderConversation() {
  const messages = state.design?.messages ?? [];
  $("ki-badge").textContent = state.design ? `Freies Modell #${state.design.id}` : "Noch kein Modell";
  const source = state.design?.source_design_id;
  $("ki-source").hidden = source == null;
  $("ki-source").textContent = `Aus Carport-Entwurf #${source} übernommen. Der Carport ist unverändert.`;
  $("ki-messages").hidden = !messages.length;
  $("ki-messages").replaceChildren(...messages.map((message) => {
    const own = message.role === "user";
    const check = own && message.correction > 0; // die Prüfung hat gefragt, nicht der Nutzer
    const box = createElement("div", `message ${check ? "check" : message.role}`);
    box.append(createElement("strong", "", check ? "TimberTalk · Prüfung" : own ? "Sie" : message.model_label ?? "TimberTalk"), createElement("p", "", message.text));
    if (message.part_count != null) box.append(createElement("div", "muted small", versionText(message)));
    if (message.difference) box.append(createElement("div", "muted small", message.difference));
    return box;
  }));
  $("ki-messages").scrollTop = $("ki-messages").scrollHeight;
  $("ki-text").placeholder = messages.length
    ? "Zum Beispiel: Mach das Dach 50 cm tiefer."
    : "Zum Beispiel: Terrassendach, 4 m breit und 3 m tief, KVH Fichte.";
  const count = (value) => value.toLocaleString("de-DE");
  $("ki-tokens").textContent = messages.length
    ? `Verbrauch dieses Modells: ${count(state.design.input_tokens)} Token gesendet · ${count(state.design.output_tokens)} Token erhalten${state.design.project_code ? ` · Projektcode ${showCode(state.design.project_code)}` : ""}`
    : "Noch keine Antwort der KI.";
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
  if (state.correcting) {
    if (problem) showEmptyView("Das Modell wird korrigiert …", problem.message);
    updateDisplay("ki", { badge: "Wird korrigiert", real: false });
  } else if (problem) showEmptyView(needsBuild() ? "Das Modell ist noch nicht gebaut." : EMPTY_TEXT, problem.message);
}

/** Stückliste, Maße und 3D-Modell zum Stand in state.design zeigen.
    Während der Korrektur nur das 3D-Modell: Niemand soll mit der falschen Liste einkaufen. */
async function showResult() {
  const build = state.correcting ? null : state.design?.build ?? null;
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

/** Bauen und das Ergebnis zeigen. Mit `correct` steht danach in state.correcting, ob eine Korrektur ansteht. */
async function build(correct = false) {
  state.building = true;
  if (state.correcting) {
    notice("Die korrigierte Fassung wird gebaut und geprüft …"); // die fehlerhafte bleibt solange sichtbar
  } else {
    notice("Modell wird gebaut … Das kann bis zu zwei Minuten dauern.");
    updateDisplay("ki", { build: null, bom: null, specs: [] });
    showEmptyView("Modell wird gebaut …");
  }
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
    const design = await request(designPath());
    state.correcting = correct && design.correction != null;
    showDesign(design);
    if (state.correcting) notice(correctionText(design.correction));
    await showResult();
  } catch (error) {
    renderConversation();
    throw failure ?? error;
  }
  if (state.correcting) return;
  if (needsBuild()) throw failure ?? new Error("Das Modell ist noch nicht gebaut.");
  notice("");
}

function correctionText({ round, max, points, take_back: takeBack }) {
  if (takeBack) return "Die Korrektur hat es nicht besser gemacht. Die Fassung davor wird wiederhergestellt …";
  const lines = points.slice(0, MAX_POINTS).map((point) => `• ${point}`);
  if (points.length > MAX_POINTS) lines.push(`und ${points.length - MAX_POINTS} weitere`);
  return [`Die Prüfung hat Fehler gefunden. Das Modell wird korrigiert … (Versuch ${round} von ${max})`, ...lines].join("\n");
}

/** Eine Runde der Korrektur. Danach steht die Antwort in state.design. */
async function correct() {
  const known = state.design.messages.length;
  const failed = (reason) => new Error(`Die Korrektur ist gescheitert: ${reason} Das Modell mit den offenen Punkten bleibt.`);
  try {
    showDesign(await request(`${designPath()}/corrections`, { method: "POST", body: JSON.stringify({ model: chosenModel() }) }));
  } catch (error) {
    if (error.status !== undefined && error.status !== 409) throw failed(error.message);
    // Wie bei ask(): Der gespeicherte Stand zählt. Keine zweite Anfrage von selbst.
    await reload().catch(() => { throw failed("Das Backend ist nicht erreichbar."); });
    if (error.status !== undefined) throw failed(error.message);
    const arrived = state.design.messages.slice(known).some((message) => message.role === "assistant" && message.correction > 0);
    if (!arrived) throw failed("Die Verbindung ist abgebrochen.");
  } finally {
    loadUsage(); // auch gescheiterte Anfragen kosten Token
  }
}

/** Nach einer Nachricht an die KI: bauen und neue Fehler korrigieren lassen, solange das Backend es vorsieht. */
async function buildAndCorrect() {
  let corrected = false;
  try {
    await build(true);
    while (state.correcting) {
      corrected = true;
      await correct();
      if (state.design.messages.at(-1).part_count == null) break; // nichts geändert
      await build(true);
    }
  } finally {
    if (state.correcting) { // Schluss ohne neuen Bau: jetzt gelten Stückliste und Downloads
      state.correcting = false;
      renderConversation();
      await showResult().catch(() => {});
    }
  }
  if (!corrected) return;
  const { build: result } = state.design;
  if (result?.status !== "ok") {
    const reasons = result?.errors.map((error) => error.meldung).join(" · ") ?? "";
    throw new Error(`Die automatische Korrektur ist beendet. Das Modell ist nicht gebaut. ${reasons}`.trim());
  }
  notice(result.checks.every((check) => check.ok)
    ? "Das Modell wurde automatisch korrigiert. Die Prüfung findet keine Fehler mehr."
    : "Die automatische Korrektur ist beendet. Offene Punkte stehen unter „Gebautes Modell“.");
}

/** Nachricht senden, wahlweise zu einem Bauteil. Danach steht die Antwort in state.design. */
async function ask(text, teil = null) {
  const known = state.design.messages.length;
  const stored = teil ? `Zu ${teil}: ${text}` : text; // so steht sie im Gespräch
  notice("Die KI entwirft … Das kann einige Minuten dauern.");
  try {
    showDesign(await request(`${designPath()}/messages`, { method: "POST", body: JSON.stringify({ text, model: chosenModel(), teil }) }));
  } catch (error) {
    // 409 oder keine Antwort (status fehlt): Der gespeicherte Stand kann neuer sein als der angezeigte.
    if (error.status !== undefined && error.status !== 409) throw error;
    await reload().catch(() => { throw new Error("Das Backend ist nicht erreichbar. Ihr Text ist noch im Feld."); });
    const arrived = error.status === undefined &&
      state.design.messages.slice(known).some((message) => message.role === "user" && message.text === stored);
    if (!arrived) {
      await showResult();
      throw error.status === undefined
        ? new Error("Die Verbindung ist abgebrochen, bevor eine Antwort da war. Der Stand ist neu geladen. Bitte laden Sie die Seite nach kurzer Zeit neu oder senden Sie erneut.")
        : error;
    }
  } finally {
    loadUsage(); // auch gescheiterte Anfragen kosten Token
  }
}

async function send() {
  const text = $("ki-text").value.trim();
  if (!text) throw new Error("Bitte beschreiben Sie, was gebaut werden soll.");
  if (state.design == null) showDesign(await request(`${API}/ai/designs`, { method: "POST" }));
  updateDisplay("ki", { outcome: null, status: null });
  await ask(text);
  $("ki-text").value = "";
  if (needsBuild() && state.design.messages.at(-1).part_count != null) await buildAndCorrect();
  else notice("");
}

/** Letzte Antwort unter der 3D-Ansicht zeigen: dort wurde sie ausgelöst. */
function showOutcome() {
  const answer = state.design.messages.at(-1);
  const title = answer.part_count == null ? "Antwort der KI" : answer.difference ?? "";
  updateDisplay("ki", { outcome: { title, text: answer.text, canUndo: false } });
}

async function changeModel(text, teil) {
  await ask(text, teil);
  updateDisplay("ki", { changeText: "" });
  showOutcome();
  if (!needsBuild()) return notice("");
  try { await buildAndCorrect(); }
  finally { showOutcome(); } // nach einer Korrektur ist es eine andere Antwort
}

async function editModel(body) {
  notice("Die Änderung wird gespeichert …");
  try {
    showDesign(await request(`${designPath()}/edits`, { method: "POST", body: JSON.stringify(body) }));
  } catch (error) {
    if (error.status !== undefined) throw error;
    await reload();
    await showResult();
    throw new Error("Die Verbindung ist abgebrochen. Der Stand ist neu geladen. Bitte prüfen Sie, ob die Änderung da ist.");
  }
  showOutcome();
  await build();
}

/** Aus dem Carport übernommenes Modell öffnen und den Wunsch dort ausführen. */
export async function takeOver(id, text, teil) {
  while (state.working) await state.current; // eine laufende Anfrage erst beenden
  showArea("ki");
  await runAction(async () => {
    notice("Der Carport wird als freies Modell übernommen …");
    updateDisplay("ki", { build: null, bom: null, specs: [], changing: true });
    showEmptyView("Modell wird vorbereitet …");
    showDesign(await request(`${API}/ai/designs/${id}`));
    updateDisplay("ki", { selected: teil, changeText: text });
    try {
      await changeModel(text, teil);
    } catch (error) {
      // Das übernommene Modell und der Text im Feld bleiben, auch wenn die KI scheitert.
      if (needsBuild() && state.design.build == null) await build();
      throw error;
    }
  }, reportBelowModel);
  updateDisplay("ki", { changing: false });
}

function runAction(action, report = reportHere) {
  if (state.working) return state.current;
  state.report = report;
  busy(true);
  reportHere("");
  reportBelowModel("");
  state.current = (async () => {
    try { await action(); }
    catch (error) { notice(error.message || "Unbekannter Fehler", true); }
    finally { busy(false); }
  })();
  return state.current;
}

function newModel() {
  reportHere("");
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
  chooseModel(used);
  await showResult();
  const failed = state.design.build?.status === "failed" && state.design.build.errors;
  if (failed) throw new Error(failed.map((error) => error.meldung).join(" · "));
}

$("ki-form").addEventListener("submit", (event) => {
  event.preventDefault();
  runAction(send);
});
$("ki-new").addEventListener("click", newModel);
$("ki-rebuild").addEventListener("click", () => runAction(() => build()));
updateDisplay("ki", {
  refresh: () => runAction(showModel),
  modelFailed: () => showEmptyView("Das CAD-Modell konnte nicht angezeigt werden."),
  change: (text, teil) => runAction(() => changeModel(text, teil), reportBelowModel),
  edit: (body) => runAction(() => editModel(body), reportBelowModel),
});
showEmptyView(EMPTY_TEXT);
renderConversation();
runAction(async () => {
  setModels(await request(`${API}/ai/models`));
  $("ki-setup").hidden = hasModel();
  await restore();
});
