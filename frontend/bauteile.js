/* Bauteile im gebauten Modell auswählen, ausblenden und ändern, gemeinsam für beide Bereiche.
   Das GLB ist nur die Anzeige: Der Index des Materials ist der Index des Bauteils in build.parts.
   Was eine Änderung bewirkt, wissen app.js und ki.js (display.change, display.edit, display.undo).
   Texte der KI und Bauteilnamen kommen nur über textContent auf die Seite. */
import { $, activeArea, displayOf, showModelFile, updateDisplay } from "./gemeinsam.js";

const WOOD = [0.42, 0.24, 0.11, 1]; // wie in cad/export_glb.py
const CHOSEN = [0.9, 0.2, 0.02, 1];
const DRAG_PIXELS = 5;

const viewer = $("model-viewer");
let painted = null; // Index des gefärbten Bauteils im angezeigten Modell
let press = null; // Beginn eines Klicks: { x, y, moved }
let listed = null; // Bauteile, die gerade in der Liste stehen
let filled = null; // Bauteil, dessen Werte in den Feldern stehen

/* --- Wahl der KI, gilt für beide Bereiche --- */

let models = [];
const SELECTS = ["ki-model", "change-model"];

export const chosenModel = () => $("ki-model").value;
export const hasModel = () => models.some((model) => model.available);

export function chooseModel(id) {
  if (!models.some((model) => model.id === id && model.available)) return;
  for (const select of SELECTS) $(select).value = id;
  drawParts(activeArea(), displayOf(activeArea()));
}

export function setModels(list) {
  models = list;
  for (const select of SELECTS) {
    $(select).replaceChildren(...models.map((model) => {
      const option = new Option(model.available ? model.label : `${model.label} (Schlüssel fehlt)`, model.id);
      option.disabled = !model.available;
      return option;
    }));
    $(select).value = (models.find((model) => model.available) || models[0])?.id ?? "";
  }
  drawParts(activeArea(), displayOf(activeArea()));
}

/* --- Auswahl --- */

const partsOf = (display) => (display.real && display.build?.status === "ok" && display.build.parts) || [];
const selectedPart = (display) => partsOf(display).find((part) => part.name === display.selected);

function select(name) {
  updateDisplay(activeArea(), { selected: name || null });
}

/** Ausgewähltes Bauteil färben, das vorige zurücksetzen. */
function paint(display) {
  const parts = partsOf(display);
  const materials = viewer.loaded ? viewer.model?.materials : null;
  if (!materials || materials.length !== parts.length) return;
  const color = (index, base, light) => {
    materials[index].pbrMetallicRoughness.setBaseColorFactor(base);
    materials[index].setEmissiveFactor(light);
  };
  const part = selectedPart(display);
  const index = part && !display.hiddenKinds.includes(part.bauteil) ? parts.indexOf(part) : null;
  // model-viewer lädt Materialien ohne sichtbares Bauteil nicht. Gerade noch ausgeblendet:
  // Gefärbt wird dann beim „load“ des neuen Modells.
  if (index === painted || (index != null && !materials[index].isLoaded)) return;
  if (painted != null) color(painted, WOOD, [0, 0, 0]);
  if (index != null) color(index, CHOSEN, [0.25, 0.05, 0]);
  painted = index;
}

viewer.addEventListener("load", () => {
  painted = null;
  paint(displayOf(activeArea()));
});
viewer.addEventListener("pointerdown", (event) => { press = { x: event.clientX, y: event.clientY, moved: false }; });
viewer.addEventListener("pointermove", (event) => {
  if (press && Math.hypot(event.clientX - press.x, event.clientY - press.y) > DRAG_PIXELS) press.moved = true;
});
viewer.addEventListener("click", (event) => {
  const dragged = !press || press.moved || Math.hypot(event.clientX - press.x, event.clientY - press.y) > DRAG_PIXELS;
  press = null;
  const display = displayOf(activeArea());
  const parts = partsOf(display);
  if (dragged || display.working || !viewer.loaded || viewer.model?.materials.length !== parts.length) return;
  const material = viewer.materialFromPoint(event.clientX, event.clientY);
  select(parts[viewer.model.materials.indexOf(material)]?.name);
});

/* --- Ausblenden --- */

function setHidden(kinds) {
  updateDisplay(activeArea(), { hiddenKinds: kinds });
  showModelFile(activeArea(), true);
}

/* --- Zeichnen --- */

function drawTools(display, parts, part) {
  if (listed !== parts) {
    $("part-select").replaceChildren(new Option("Kein Bauteil ausgewählt", ""), ...parts.map((item) => new Option(item.name, item.name)));
    listed = parts;
  }
  $("part-select").value = part?.name ?? "";
  $("part-select").disabled = display.working;
  $("part-title").textContent = part ? `Ausgewählt: ${part.name}` : "Kein Bauteil ausgewählt";
  $("part-clear").disabled = display.working || !part;
  $("part-data").textContent = part
    ? `${part.breite_mm} × ${part.hoehe_mm} mm · Länge ${part.laenge_mm} mm · ${part.material}`
    : "Klicken Sie in der 3D-Ansicht auf ein Bauteil oder wählen Sie es aus der Liste.";
  const visibleKinds = new Set(parts.map((item) => item.bauteil).filter((kind) => !display.hiddenKinds.includes(kind)));
  $("part-hide").textContent = part ? `${part.bauteil} ausblenden` : "Bauteilart ausblenden";
  // Die letzte sichtbare Bauteilart bleibt stehen, sonst wäre die Ansicht leer.
  $("part-hide").disabled = display.working || !part || !visibleKinds.has(part.bauteil) || visibleKinds.size < 2;
  $("part-show").disabled = display.working || !display.hiddenKinds.length;
  $("part-hidden").hidden = !display.hiddenKinds.length;
  $("part-hidden").textContent = `Ausgeblendet: ${display.hiddenKinds.join(", ")}`;
}

function drawEdit(area, display, part) {
  $("edit-form").hidden = !display.edit || !part;
  if ($("edit-form").hidden) return;
  if (filled !== part) {
    $("edit-width").value = part.breite_mm;
    $("edit-height").value = part.hoehe_mm;
    $("edit-material").value = part.material;
    $("edit-scope").replaceChildren(new Option("nur dieses Teil", "teil"), new Option(`alle Teile der Art ${part.bauteil}`, "bauteilart"));
    filled = part;
  }
  $("edit-delete").textContent = $("edit-scope").value === "teil" ? "Löschen" : `Alle löschen (${part.bauteil})`;
  for (const id of ["edit-width", "edit-height", "edit-material", "edit-scope", "edit-save", "edit-delete"]) $(id).disabled = display.working;
}

function drawChange(display) {
  const reason = display.locked || (hasModel() ? "" : "Zum Ändern in eigenen Worten fehlt der Schlüssel einer KI. Die Anleitung steht in der README unter „KI einrichten“.");
  if ($("change-text").value !== display.changeText) $("change-text").value = display.changeText;
  $("change-text").readOnly = display.working;
  $("change-send").disabled = display.working || !!reason;
  $("change-locked").hidden = !reason;
  $("change-locked").textContent = reason;
  $("change-model").disabled = display.working || !hasModel();
  $("change-model-line").hidden = !hasModel();
  $("change-model-name").textContent = models.find((model) => model.id === chosenModel())?.label ?? "";
}

/** Letzte Änderung oder Rückfrage. Sie bleibt auch stehen, wenn das Modell gerade nicht gebaut ist. */
function drawOutcome(display) {
  const { status, outcome } = display;
  $("change-status").hidden = !status;
  $("change-status").textContent = status?.message ?? "";
  $("change-status").classList.toggle("error", !!status?.error);
  $("change-outcome").hidden = !outcome;
  $("change-outcome-title").textContent = outcome?.title ?? "";
  $("change-outcome-text").textContent = outcome?.text ?? "";
  $("change-undo").hidden = !outcome?.canUndo;
  $("change-undo").disabled = display.working || !!display.locked;
}

function drawParts(area, display) {
  const parts = partsOf(display);
  const part = selectedPart(display);
  // Während einer Änderung von hier aus bleibt der Teil stehen, auch wenn neu gebaut wird.
  $("part-tools").hidden = !parts.length && !display.changing;
  $("part-missing").hidden = !(display.real && display.build?.status === "ok" && !display.build.parts);
  if (parts.length) {
    drawTools(display, parts, part);
    drawEdit(area, display, part);
    paint(display);
  } else {
    for (const id of ["part-select", "part-clear", "part-hide", "part-show", "edit-save", "edit-delete"]) $(id).disabled = true;
  }
  if (!$("part-tools").hidden) drawChange(display);
  drawOutcome(display);
}

/* --- Ändern --- */

/** Aktion des Bereichs ausführen. Meldungen kommen über display.status. */
async function run(action) {
  const area = activeArea();
  updateDisplay(area, { changing: true, status: null });
  try { await action(displayOf(area)); }
  finally { updateDisplay(area, { changing: false }); }
}

$("part-select").addEventListener("change", () => select($("part-select").value));
$("part-clear").addEventListener("click", () => select(null));
$("part-hide").addEventListener("click", () => {
  const display = displayOf(activeArea());
  setHidden([...display.hiddenKinds, selectedPart(display).bauteil]);
});
$("part-show").addEventListener("click", () => setHidden([]));

$("change-text").addEventListener("input", () => { displayOf(activeArea()).changeText = $("change-text").value; });
$("change-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const display = displayOf(activeArea());
  const text = display.changeText.trim();
  if (!text) {
    updateDisplay(activeArea(), { status: { message: "Bitte schreiben Sie, was sich ändern soll.", error: true } });
    return;
  }
  const teil = selectedPart(display)?.name ?? null;
  run(() => display.change(text, teil));
});
$("change-other").addEventListener("click", () => {
  const open = $("change-model-field").hidden;
  $("change-model-field").hidden = !open;
  $("change-other").setAttribute("aria-expanded", String(open));
  if (open) $("change-model").focus();
});
for (const id of SELECTS) $(id).addEventListener("change", () => chooseModel($(id).value));
$("change-undo").addEventListener("click", () => run((display) => display.undo()));

$("edit-scope").addEventListener("change", () => drawParts(activeArea(), displayOf(activeArea())));
$("edit-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const display = displayOf(activeArea());
  const part = selectedPart(display);
  const changes = {};
  for (const [id, field] of [["edit-width", "breite_mm"], ["edit-height", "hoehe_mm"]]) {
    const text = $(id).value.trim();
    if (!/^\d+$/.test(text)) {
      updateDisplay(activeArea(), { status: { message: "Bitte geben Sie Breite und Höhe als ganze Zahl in Millimeter ein.", error: true } });
      $(id).focus();
      return;
    }
    if (Number(text) !== part[field]) changes[field] = Number(text);
  }
  if ($("edit-material").value.trim() !== part.material) changes.material = $("edit-material").value.trim();
  const body = { teil: part.name, umfang: $("edit-scope").value, ...changes };
  run(() => display.edit(body));
});
$("edit-delete").addEventListener("click", () => {
  const display = displayOf(activeArea());
  const body = { teil: selectedPart(display).name, umfang: $("edit-scope").value, loeschen: true };
  run(() => display.edit(body));
});

for (const area of ["carport", "ki"]) updateDisplay(area, { drawParts });
