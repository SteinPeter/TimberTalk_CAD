/* Abschnitt „KI-Verbrauch“: Token je Projekt und Übertragung an die Uni.
   Titel der Projekte kommen nur über textContent auf die Seite. */
import { $, API, createElement, request } from "./gemeinsam.js";

const POLL_MILLISECONDS = 1500;
let loadToken = 0;
let timer = null;

const count = (value) => value.toLocaleString("de-DE");
export const showCode = (code) => (code ? `${code.slice(0, 4)}-${code.slice(4)}` : "–");

/** Text nur bei einer Änderung setzen, sonst liest ein Bildschirmleser ihn immer wieder vor. */
function setText(element, text) {
  if (element.textContent !== text) element.textContent = text;
}

function reportText({ open, rejected }, off) {
  const parts = [];
  if (open) parts.push(off ? "Nicht übertragen" : `${count(open)} ${open === 1 ? "wartet" : "warten"}`);
  if (rejected) parts.push(`${count(rejected)} abgelehnt`);
  return parts.join(" · ") || "Übertragen";
}

function badgeText({ state, open, rejected }) {
  if (state === "aus") return "Keine Übertragung";
  if (state === "angehalten") return "Übertragung angehalten";
  if (open) return open === 1 ? "1 Meldung wartet" : `${count(open)} Meldungen warten`;
  return rejected ? `${count(rejected)} abgelehnt` : "Übertragen";
}

function transferText({ state, message, rejected, last_sent_at: last }) {
  const parts = [];
  if (last) {
    const time = new Date(last);
    const day = time.toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit", year: "numeric" });
    parts.push(`Zuletzt übertragen am ${day} um ${time.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" })} Uhr.`);
  }
  parts.push(message);
  if (rejected) parts.push(rejected === 1 ? "Eine Meldung hat der Server abgelehnt." : `${count(rejected)} Meldungen hat der Server abgelehnt.`);
  if (state === "aus") parts.push("Wie Sie die Übertragung einrichten, steht in der README unter „Verbrauch melden“.");
  return parts.filter(Boolean).join(" ");
}

function projectRow(project, off, captions) {
  const line = createElement("tr");
  const name = createElement("td");
  name.append(createElement("span", "", project.label));
  if (project.detail) name.append(createElement("span", "muted", project.detail));
  const sum = createElement("td");
  sum.append(createElement("strong", "", count(project.input_tokens + project.output_tokens)));
  line.append(
    name, createElement("td", "", showCode(project.code)), createElement("td", "", count(project.input_tokens)),
    createElement("td", "", count(project.output_tokens)), sum, createElement("td", "", reportText(project, off)),
  );
  // Auf dem Handy stehen die Spaltennamen vor den Werten.
  [...line.children].forEach((cell, index) => { cell.dataset.label = captions[index]; });
  return line;
}

function draw({ projects, transfer, preview }) {
  const off = transfer.state === "aus";
  $("usage").hidden = !projects.length;
  setText($("usage-badge"), badgeText(transfer));
  const captions = [...$("usage-head").children].map((cell) => cell.textContent);
  $("usage-rows").replaceChildren(...projects.map((project) => projectRow(project, off, captions)));
  setText($("usage-transfer"), transferText(transfer));
  $("usage-send").hidden = off;
  $("usage-preview").hidden = !preview;
  setText($("usage-preview-title"), off ? "Das würde übertragen" : "Das wird übertragen");
  setText($("usage-preview-text"), preview ? JSON.stringify(preview, null, 2) : "");
}

/** Verbrauch neu laden. Wird gerade übertragen, gleich noch einmal nachsehen. Wirft nie einen Fehler. */
export async function loadUsage() {
  const token = ++loadToken;
  clearTimeout(timer);
  try {
    const usage = await request(`${API}/usage`);
    if (token !== loadToken) return;
    draw(usage);
    if (usage.transfer.active) timer = setTimeout(loadUsage, POLL_MILLISECONDS);
  } catch {
    if (token === loadToken) setText($("usage-transfer"), "Der Verbrauch konnte nicht geladen werden. Bitte laden Sie die Seite neu.");
  }
}

$("usage-send").addEventListener("click", async () => {
  try {
    await request(`${API}/usage/send`, { method: "POST" });
  } catch { /* Den Grund zeigt der neu geladene Zustand. */ }
  await loadUsage();
});
loadUsage();
