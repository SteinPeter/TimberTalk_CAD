/* Was Carport-Fragebogen (app.js) und freies Modell (ki.js) gemeinsam brauchen:
   Anfragen, Umschalter, 3D-Ansicht, Stückliste und Downloads.

   Jeder Bereich hat eine eigene Anzeige (displays). Gezeichnet wird nur die des sichtbaren
   Bereichs. So bleibt der Stand beim Umschalten, und eine späte Antwort ändert nur ihren Bereich. */

import { withoutParts } from "./glb.js";

export const API = "/api/cad";
export const $ = (id) => document.getElementById(id);

const DOWNLOADS = [
  ["pdf", "Stückliste (PDF)"],
  ["csv", "Stückliste (CSV für Excel)"],
  ["fcstd", "CAD-Datei (FreeCAD)"],
  ["glb", "3D-Modell (GLB)"],
];

const TEXTS = {
  carport: {
    title: "Carport konfigurieren",
    intro: "Beantworten Sie die Fragen, lassen Sie den Entwurf prüfen und betrachten Sie das Modell in 3D. Die Vorschau dient der Planung.",
    parameter: "entwurf",
  },
  ki: {
    title: "Freies Modell mit KI",
    intro: "Beschreiben Sie, was gebaut werden soll. Die KI schlägt die Bauteile vor, daraus entstehen 3D-Modell und Stückliste.",
    parameter: "modell",
  },
};

/** Nummern aus der Adresse beim Laden der Seite (?entwurf= oder ?modell=), sonst null. */
const wanted = new URLSearchParams(location.search);
export const wantedId = (area) => wanted.get(TEXTS[area].parameter);

// Was zu genau einem Entwurf oder Modell gehört. Wird bei einer anderen Nummer verworfen.
const emptySelection = () => ({
  selected: null, // Name des ausgewählten Bauteils
  hiddenKinds: [], // ausgeblendete Bauteilarten
  changeText: "", // Text im Feld „Was soll sich ändern?“
  status: null, // laufende Änderung oder Fehler: { message, error }
  outcome: null, // letzte Änderung oder Rückfrage: { title, text, canUndo }
  glb: null, // Datei vom Backend, mit allen Bauteilen
});

const emptyDisplay = (area) => ({
  ...emptySelection(),
  id: wantedId(area), // Nummer des Entwurfs oder Modells, steht in der Adresse
  src: null, // Adresse des 3D-Modells; null = leere Ansicht
  empty: "", // Hinweis in der leeren Ansicht
  objectUrl: null,
  modelToken: 0,
  badge: "",
  real: false,
  info: "",
  specs: [], // [Beschriftung, Wert]
  working: false,
  build: null,
  bom: null,
  path: null, // z. B. /api/cad/designs/4
  refresh: null, // „3D erneut prüfen“
  modelFailed: null, // das geladene Modell ließ sich nicht anzeigen
  changing: false, // Änderung unter der 3D-Ansicht läuft
  locked: "", // Grund, warum gerade nichts geändert werden kann
  drawParts: null, // zeichnet Auswahl und Änderung (bauteile.js)
  change: null, // Wunsch in eigenen Worten: (text, teil) => Promise
  edit: null, // direkte Änderung, nur freies Modell: (body) => Promise
  undo: null, // letzte Änderung zurücknehmen, nur Carport
});
const displays = { carport: emptyDisplay("carport"), ki: emptyDisplay("ki") };
let active = wantedId("ki") == null ? "carport" : "ki";
let camera = null; // Blickwinkel, der nach dem Laden wieder gelten soll

export const activeArea = () => active;
export const displayOf = (area) => displays[area];

export function createElement(tag, className = "", text = "") {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text) element.textContent = text;
  return element;
}

export async function request(url, options = {}) {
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

export function showNotice(id, message, error = false) {
  const el = $(id);
  el.hidden = !message;
  el.textContent = message || "";
  el.classList.toggle("error", error);
}

/* --- Bereiche --- */

/** Anzeige eines Bereichs ändern. Gezeichnet wird nur, wenn er gerade sichtbar ist. */
export function updateDisplay(area, changes) {
  const display = displays[area];
  if ("id" in changes && changes.id !== display.id) Object.assign(display, emptySelection());
  Object.assign(display, changes);
  const parts = changes.build?.parts;
  if (parts) { // Nach einem neuen Bau bleibt, was es noch gibt.
    if (!parts.some((part) => part.name === display.selected)) display.selected = null;
    display.hiddenKinds = display.hiddenKinds.filter((kind) => parts.some((part) => part.bauteil === kind));
  }
  if (area === active) draw();
}

export function showArea(area) {
  active = area;
  for (const name of Object.keys(displays)) {
    $(`area-${name}`).hidden = name !== area;
    $(`switch-${name}`).setAttribute("aria-pressed", String(name === area));
    $(`switch-${name}`).className = `button ${name === area ? "primary" : "secondary"}`;
  }
  $("page-title").textContent = TEXTS[area].title;
  $("page-intro").textContent = TEXTS[area].intro;
  if (customElements.get("model-viewer")) $("viewer-error").hidden = true;
  draw();
}

// Die Adresse nennt immer nur den sichtbaren Bereich, damit Neuladen genau ihn zurückbringt.
function drawAddress(id) {
  const url = new URL(location.href);
  for (const [name, { parameter }] of Object.entries(TEXTS)) {
    if (name === active && id != null) url.searchParams.set(parameter, id);
    else url.searchParams.delete(parameter);
  }
  if (url.href !== location.href) history.replaceState(null, "", url);
}

/* --- 3D-Ansicht und gebautes Modell --- */

function draw() {
  const display = displays[active];
  const viewer = $("model-viewer");
  viewer.hidden = display.src == null;
  $("viewer-empty").hidden = display.src != null;
  $("viewer-empty").textContent = display.empty;
  if (display.src == null) viewer.removeAttribute("src");
  else if (viewer.getAttribute("src") !== display.src) viewer.setAttribute("src", display.src);
  viewer.setAttribute("alt", active === "carport" ? "Drehbares 3D-Modell eines Holzcarports" : "Drehbares 3D-Modell des freien Modells");
  $("viewer-badge").textContent = display.badge;
  $("viewer-badge").classList.toggle("real", display.real);
  $("viewer-info").textContent = display.info;
  $("viewer-demo-hint").hidden = active !== "carport";
  $("refresh-model-button").disabled = display.working;
  $("viewer-specs").hidden = !display.specs.length;
  $("viewer-specs").replaceChildren(...display.specs.map(([caption, value]) => {
    const item = createElement("div");
    item.append(createElement("span", "", caption), createElement("strong", "", value));
    return item;
  }));
  drawResult(display);
  display.drawParts?.(active, display);
  drawAddress(display.id);
}

function drawResult({ build, bom, path }) {
  const built = build?.status === "ok" && bom != null;
  $("result").hidden = !built;
  const hints = built ? build.checks.filter((check) => check.ok === false) : [];
  $("result-hints").hidden = !hints.length;
  $("result-hint-list").replaceChildren(...hints.map((check) => createElement("li", "", check.meldung)));
  $("bom-rows").replaceChildren(...(built ? bom.rows : []).map((row) => {
    const line = createElement("tr");
    const cells = [row.bauteil, row.material, row.querschnitt_mm.join(" × "), row.laenge_mm, row.anzahl, row.volumen_m3.replace(".", ",")];
    line.append(...cells.map((cell) => createElement("td", "", String(cell))));
    return line;
  }));
  const kinds = built ? DOWNLOADS.filter(([kind]) => build.files.includes(kind)) : [];
  $("downloads").replaceChildren(...kinds.map(([kind, caption]) => {
    const link = createElement("a", "button secondary", caption);
    // Zeitpunkt des Baus in der Adresse: Der Browser liefert nie die Datei eines alten Baus aus dem Cache.
    link.href = `${path}/files/${kind}?gebaut=${encodeURIComponent(build.built_at)}`;
    link.download = "";
    return link;
  }));
}

/** Ein Modell ohne GLB vom Backend zeigen: Demo (src) oder leere Ansicht (null). */
export function showPlaceholder(area, src, badge, info) {
  const display = displays[area];
  display.modelToken += 1; // eine noch laufende Anfrage zählt nicht mehr
  const old = display.objectUrl;
  updateDisplay(area, { src, objectUrl: null, badge, real: false, info });
  if (old) URL.revokeObjectURL(old);
}

/** Geladenes GLB ohne die ausgeblendeten Bauteilarten anzeigen. `keepView` behält den Blickwinkel. */
export function showModelFile(area, keepView = false, changes = {}) {
  const display = displays[area];
  const hidden = new Set((display.build?.parts ?? []).flatMap((part, index) => (display.hiddenKinds.includes(part.bauteil) ? [index] : [])));
  const viewer = $("model-viewer");
  camera = keepView && viewer.loaded
    ? { orbit: viewer.getCameraOrbit(), target: viewer.getCameraTarget(), view: viewer.getFieldOfView() }
    : null;
  const old = display.objectUrl;
  const objectUrl = URL.createObjectURL(new Blob([hidden.size ? withoutParts(display.glb, hidden) : display.glb], { type: "model/gltf-binary" }));
  updateDisplay(area, { src: objectUrl, objectUrl, ...changes });
  if (old) URL.revokeObjectURL(old);
}

/** GLB des Baus laden. Ergebnis: null, wenn es angezeigt wird, sonst der Grund als { missing, message }. */
export async function loadModel(area, info) {
  const display = displays[area];
  const token = ++display.modelToken;
  try {
    const response = await fetch(`${display.path}/files/glb`, { cache: "no-store" });
    if (!response.ok) {
      const payload = await response.json().catch(() => null);
      const missing = response.status === 404 && !!payload?.errors?.some((item) => item.code === "not_built");
      if (token !== display.modelToken) return null;
      return { missing, message: `GLB-Datei nicht verfügbar (HTTP ${response.status})` };
    }
    const glb = await response.arrayBuffer();
    const signature = new TextDecoder().decode(glb.slice(0, 4));
    if (token !== display.modelToken) return null;
    if (signature !== "glTF") return { missing: false, message: "Die Antwort enthält keine GLB-Datei." };
    display.glb = glb;
    showModelFile(area, false, { badge: "CAD-Modell", real: true, info });
    return null;
  } catch (error) {
    return token === display.modelToken ? { missing: false, message: error.message } : null;
  }
}

function showViewerError(message) {
  $("viewer-error").textContent = message;
  $("viewer-error").hidden = false;
}

$("refresh-model-button").addEventListener("click", () => displays[active].refresh());
for (const name of Object.keys(displays)) $(`switch-${name}`).addEventListener("click", () => showArea(name));
$("model-viewer").addEventListener("load", async (event) => {
  $("viewer-error").hidden = true;
  const viewer = event.target;
  // Ohne gemerkten Blickwinkel richtet sich die Ansicht nach dem ganzen Modell.
  viewer.cameraOrbit = camera ? camera.orbit.toString() : "auto auto auto";
  viewer.cameraTarget = camera ? camera.target.toString() : "auto auto auto";
  viewer.fieldOfView = camera ? `${camera.view}deg` : "auto";
  camera = null;
  await viewer.updateComplete; // erst dann kennt die Ansicht die neuen Werte
  viewer.jumpCameraToGoal();
});
$("model-viewer").addEventListener("error", () => {
  const display = displays[active];
  if (display.objectUrl) display.modelFailed();
  else if (display.src) showViewerError("Das Demo-Modell konnte nicht geladen werden.");
});
const viewerTimeout = setTimeout(() => {
  showViewerError("Die 3D-Ansicht konnte nicht gestartet werden. Prüfen Sie die Internetverbindung und laden Sie die Seite neu.");
}, 10000);
customElements.whenDefined("model-viewer").then(() => clearTimeout(viewerTimeout));
showArea(active);
