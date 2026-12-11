"""AP-2.16: Werte-Raster je Alias mit run_job.py durchlaufen und messen, wo das Modell gültig baut.

Aufruf im Ordner backend/:

    uv run python scripts/scan_grenzen.py --pilot                  # 10 Läufe, Laufzeit messen
    uv run python scripts/scan_grenzen.py --zero --refine --docs   # volle Messung (~480 Läufe)

Ablauf:
1. Basis sind die Beispielaufträge job_1 (1 Stellplatz, 5°) und job_2 (2 Stellplätze, 25°).
   Je Lauf wird genau EIN Alias geändert (Ausnahme: die 0°-Gruppe).
2. Jeder Lauf geht über den Adapter des Backends (cad/adapter.py → freecadcmd → run_job.py),
   also denselben Weg wie in Betrieb. Angefordert wird nur `fcstd`.
3. Ein einziger freecadcmd-Prozess (tt_scan_inspect.py) vermisst danach alle gebauten Modelle.
4. classify() bewertet jeden Lauf: FEHLER (ok: false, Zeitlimit), GEOMETRIE (baut, ist aber
   körperlich unmöglich → nicht gültig) und HINWEIS (gültig, aber ungewöhnlich → Peter).
5. --refine halbiert jedes Intervall zwischen gültig und ungültig bis zu dreimal.
6. Ergebnis: records.json, scan.csv und grenzen.md im Messordner (data/scan/<Zeit>/),
   mit --docs zusätzlich nach docs/messungen/.

Bewertet wird nur, was im gebauten Modell gemessen wurde – keine eigene Geometrierechnung.
Ob Querschnitte, Spannweiten oder Stellplatzbreiten fachlich sinnvoll sind, prüft dieses
Skript nicht.
"""

import argparse
import csv
import json
import os
import re
import statistics
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import yaml

from timbertalk_cad.cad import adapter
from timbertalk_cad.settings import find_freecadcmd

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = BACKEND_DIR.parent
EXAMPLES_DIR = REPO_DIR / "docs" / "schnittstellen" / "beispiele"
CARPORT_YAML = BACKEND_DIR / "timbertalk_cad" / "seeds" / "carport.yaml"
INSPECT_SCRIPT = Path(__file__).resolve().with_name("tt_scan_inspect.py")
SCAN_ROOT = BACKEND_DIR / "data" / "scan"
DOCS_DIR = REPO_DIR / "docs" / "messungen"

BASES = {
    "1SP_5grad": "job_1_stellplatz_5grad.json",
    "2SP_25grad": "job_2_stellplaetze_25grad.json",
}
ANGLE_ALIASES = ("dachwinkel",)

D = Decimal
# Werte je Alias (Plan AP-2.16, Abschnitt 2.1). Der Basiswert läuft je Basis nur einmal.
GRID = {
    "stellplaetze": [0, 1, 2, 3],
    "lichte_breite": [280, 290, 500, 1000, 1500, 2000, 2500, 3000, 4000, 5000, 8000, 10000, 15000, 20000],
    "lichte_tiefe": [280, 290, 500, 1000, 2000, 3000, 4000, 5000, 6000, 8000, 10000, 15000, 20000],
    "lichte_hoehe": [1, 300, 549, 550, 551, 800, 1200, 1800, 2000, 2200, 2500, 3000, 3500, 4000, 5000],
    "dachwinkel": [D(v) for v in ("-1", "0", "0.5", "1", "2", "3", "5", "10", "15", "20", "25", "30", "35",
                                  "40", "45", "50", "60", "70", "80", "89.9", "90")],
    "pfosten": [0, 20, 60, 100, 120, 140, 160, 200, 240, 300, 400, 600, 1000, 1600],
    "traeger_tiefe": [20, 60, 100, 140, 200, 300, 400, 600],
    "traeger_hoehe": [20, 60, 100, 160, 220, 300, 400, 600, 1000],
    "dach_ueberstand": [-1, 0, 50, 100, 250, 500, 750, 1000, 1500, 2000, 3000],
    "dach_dicke": [1, 10, 20, 40, 70, 120, 200, 400],
    "sparren_breite": [1, 20, 40, 60, 80, 120, 200, 400, 600, 650, 700, 1000],
    "sparren_hoehe": [1, 40, 80, 120, 160, 240, 320, 500],
    "sparren_abstand_max": [10, 50, 100, 200, 300, 400, 500, 650, 800, 1000, 2000, 4000, 10000],
    "kopfband_ausladung": [1, 50, 100, 200, 300, 550, 800, 1000, 1500, 2000, 2500, 3000],
    "kopfband_breite": [1, 20, 50, 100, 140, 141, 200, 400],
    "kopfband_staerke": [1, 20, 50, 100, 140, 200, 300, 500],
}

# Pilot: Basis und Punkte, deren Ergebnis vorher klar ist (Abschnitt Verifikation des Plans).
PILOT = (
    ("1SP_5grad", {}),
    ("2SP_25grad", {}),
    ("1SP_5grad", {"lichte_breite": 280}),       # params_invalid: Breite ≤ 2 × Pfosten
    ("1SP_5grad", {"lichte_hoehe": 549}),        # Kopfband endet 1 mm unter dem Boden
    ("1SP_5grad", {"lichte_hoehe": 550}),        # Kopfband endet genau auf dem Boden
    ("1SP_5grad", {"sparren_breite": 700}),      # Sparren breiter als ihr Abstand
    ("2SP_25grad", {"kopfband_ausladung": 2000}),  # Kopfbänder stoßen im Feld zusammen
    ("1SP_5grad", {"dachwinkel": D(0)}),
    ("2SP_25grad", {"dachwinkel": D(60)}),       # Gesamthöhe weit über 5 m
    ("2SP_25grad", {"sparren_abstand_max": 50}),  # viele Sparren: Laufzeit
)

# Zusätzliche 0°-Läufe (Plan AP-2.16, Abschnitt 4). Reine Winkeländerungen stehen auch in GRID.
ZERO_ANGLES = [D(v) for v in ("0", "0.1", "0.5", "1", "2")]
ZERO_COMBOS = (
    {"dach_ueberstand": 0, "sparren_hoehe": 40},
    {"dach_ueberstand": 0, "sparren_hoehe": 500},
    {"dach_ueberstand": 1000, "sparren_hoehe": 40},
    {"dach_ueberstand": 1000, "sparren_hoehe": 500},
    {"kopfband_ausladung": 3000},
    {"lichte_tiefe": 20000},
    {"pfosten": 600},
)

# Woran ein Alias außer seinem eigenen Wert hängt (aus den Formeln in build_carport.py).
DEPENDS_ON = {
    "stellplaetze": "lichte_breite (Mittelpfosten), kopfband_ausladung",
    "lichte_breite": "pfosten (> 2 · pfosten), stellplaetze, kopfband_ausladung",
    "lichte_tiefe": "pfosten (> 2 · pfosten), dachwinkel (Gesamthöhe)",
    "lichte_hoehe": "kopfband_ausladung, dachwinkel (Gesamthöhe)",
    "dachwinkel": "lichte_tiefe, lichte_hoehe (Gesamthöhe)",
    "pfosten": "lichte_breite, lichte_tiefe, traeger_tiefe",
    "traeger_tiefe": "pfosten, dach_ueberstand",
    "traeger_hoehe": "sparren_breite (Auflager)",
    "dach_ueberstand": "traeger_tiefe, pfosten",
    "dach_dicke": "–",
    "sparren_breite": "sparren_abstand_max, Dachbreite",
    "sparren_hoehe": "dachwinkel",
    "sparren_abstand_max": "sparren_breite, Dachbreite (Laufzeit)",
    "kopfband_ausladung": "lichte_hoehe, lichte_breite, pfosten, stellplaetze",
    "kopfband_breite": "traeger_tiefe",
    "kopfband_staerke": "kopfband_ausladung",
}

TIMEOUT_S = 150             # etwas über dem Zeitlimit des Betriebs, um es messen zu können
PRODUCTION_LIMIT_S = 120    # offener Punkt 5
SLOW_S = 60                 # Hinweis laufzeit_lang: halbes Zeitlimit
MAX_HEIGHT_MM = 5000        # Hinweis gesamthoehe_ueber_5m
VOLUME_TOL_MM3 = 1.0        # kleiner = Rechenrauschen, keine Überschneidung
GAP_TOL_MM = 1.0            # Sparren gilt als aufliegend, wenn der Abstand höchstens so groß ist
# Der Sparren schneidet im Modell schon an der Basis ein kleines Dreieck aus dem Querträger
# (Auflager auf der Trägerachse). Erst wenn mehr als die Hälfte des Trägerstücks unter dem
# Sparren belegt ist, gilt er als „im Träger versunken“.
SINK_SHARE = Decimal("0.5")
REFINE_ROUNDS = 3
ANGLE_STEP = D("0.5")


# --- Raster -------------------------------------------------------------------------


def load_bases():
    """Basisaufträge aus docs/schnittstellen/beispiele/: Name → job dict."""
    return {name: json.loads((EXAMPLES_DIR / file).read_text(encoding="utf-8")) for name, file in BASES.items()}


def fmt(value):
    """Wert für Schlüssel und Tabellen: 0.5, 60, -1 (Decimal ohne Exponent)."""
    if isinstance(value, Decimal):
        return format(value.normalize(), "f")
    return str(value)


def parse_value(alias, text):
    """Wert aus records.json zurück in den Typ des Alias (Winkel Decimal, sonst int)."""
    return D(str(text)) if alias in ANGLE_ALIASES else int(text)


def run_key(basis, changes):
    return basis + "|" + ",".join("{}={}".format(alias, fmt(changes[alias])) for alias in sorted(changes))


def make_spec(basis, changes, group):
    alias = next(iter(changes)) if len(changes) == 1 else ("basis" if not changes else "kombi")
    value = changes[alias] if len(changes) == 1 else None
    return {"key": run_key(basis, changes), "basis": basis, "alias": alias, "wert": value,
            "changes": dict(changes), "gruppe": group}


def grid_specs(bases):
    """Basisläufe und je Alias jeden Rasterwert auf jeder Basis (Basiswert nicht doppelt)."""
    specs = []
    for basis, job in bases.items():
        specs.append(make_spec(basis, {}, "raster"))
        for alias, values in GRID.items():
            for value in values:
                if value != job["params"][alias]:
                    specs.append(make_spec(basis, {alias: value}, "raster"))
    return specs


def zero_specs(bases):
    """0°-Gruppe: Winkel nahe 0 auf beiden Basen und 0° mit extremen anderen Werten."""
    specs = []
    for basis in bases:
        specs += [make_spec(basis, {"dachwinkel": angle}, "0grad") for angle in ZERO_ANGLES]
        specs += [make_spec(basis, {"dachwinkel": D(0), **combo}, "0grad") for combo in ZERO_COMBOS]
    return specs


def pilot_specs():
    return [make_spec(basis, changes, "pilot") for basis, changes in PILOT]


def unique(specs, done_keys=()):
    """Doppelte und schon gelaufene Läufe entfernen (Reihenfolge bleibt)."""
    seen = set(done_keys)
    result = []
    for spec in specs:
        if spec["key"] not in seen:
            seen.add(spec["key"])
            result.append(spec)
    return result


def midpoint(alias, low, high):
    """Mitte zwischen zwei Rasterwerten (mm ganzzahlig, Winkel auf 0,5°) oder None, wenn keine dazwischen liegt."""
    if alias in ANGLE_ALIASES:
        middle = ((low + high) / 2 / ANGLE_STEP).quantize(D(1), rounding=ROUND_HALF_UP) * ANGLE_STEP
    else:
        middle = (low + high) // 2
    return middle if low < middle < high else None


# --- Lauf und Vermessung --------------------------------------------------------------


def slug(key):
    return re.sub(r"[^A-Za-z0-9.]+", "_", key).strip("_")


def execute(spec, bases, scan_dir):
    """Einen Auftrag über den Adapter bauen. Ergebnis: Datensatz mit result.json und Laufzeit."""
    base = bases[spec["basis"]]
    params = {**base["params"], **spec["changes"]}
    run_dir = scan_dir / "runs" / slug(spec["key"])
    run_dir.mkdir(parents=True, exist_ok=True)
    job = {**base, "params": params, "outputs": ["fcstd"], "out_dir": str(run_dir)}
    start = time.perf_counter()
    result = adapter.run_job(job, timeout_s=TIMEOUT_S)
    duration = time.perf_counter() - start
    fcstd = result.get("files", {}).get("fcstd")
    return {**spec, "params": params, "result": result, "dauer_s": round(duration, 1),
            "fcstd": str(run_dir / fcstd) if fcstd else None, "inspect": None}


def run_all(specs, bases, scan_dir, workers):
    """Läufe parallel ausführen; Fortschritt auf stdout."""
    records = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(execute, spec, bases, scan_dir) for spec in specs]
        for number, future in enumerate(futures, start=1):
            record = future.result()
            records.append(record)
            codes = ",".join(error["code"] for error in record["result"]["errors"]) or "ok"
            print("[{}/{}] {:<45} {:<30} {:>6.1f} s".format(number, len(specs), record["key"], codes,
                                                            record["dauer_s"]), flush=True)
    return records


def inspect_models(records, scan_dir):
    """Alle noch nicht vermessenen Modelle in EINEM freecadcmd-Prozess vermessen."""
    todo = [record for record in records if record["fcstd"] and record["inspect"] is None]
    if not todo:
        return
    executable = find_freecadcmd()
    if executable is None:
        raise SystemExit("FreeCADCmd wurde nicht gefunden (TIMBERTALK_FREECADCMD).")
    with tempfile.TemporaryDirectory(prefix="inspect-", dir=scan_dir) as temp:
        temp = Path(temp)
        list_path = temp / "liste.json"
        out_path = temp / "messung.json"
        list_path.write_text(json.dumps([record["fcstd"] for record in todo]), encoding="utf-8")
        process = subprocess.run(
            [str(executable), "--user-cfg", str(temp / "user.cfg"), "--system-cfg", str(temp / "system.cfg"),
             str(INSPECT_SCRIPT)],
            env={**os.environ, "TT_SCAN_LIST": str(list_path), "TT_SCAN_OUT": str(out_path)},
            capture_output=True, timeout=60 + 20 * len(todo), check=False,
        )
        if not out_path.is_file():
            output = (process.stdout + process.stderr).decode("utf-8", errors="replace")
            raise RuntimeError("Vermessung ohne Ergebnis (Exit {}):\n{}".format(process.returncode, output))
        measured = json.loads(out_path.read_text(encoding="utf-8"))
    for record in todo:
        record["inspect"] = measured.get(record["fcstd"], {"parts": {}, "pairs": [], "error": "nicht vermessen"})


# --- Bewertung (ohne FreeCAD, getestet) -----------------------------------------------------


def own_post(brace):
    """Pfosten, an dem ein Kopfband sitzt: KopfbandVorneMitteLinks → PfostenVorneMitte."""
    rest = brace[len("Kopfband"):].replace("MitteLinks", "Mitte").replace("MitteRechts", "Mitte")
    return "Pfosten" + rest


def _x_overlap(a, b):
    return a[0] < b[1] and b[0] < a[1]


def geometry_findings(inspect, params):
    """GEOMETRIE-Befunde aus der Vermessung (sortierte Liste von IDs)."""
    parts = inspect["parts"]
    found = set()
    slab = D(params["traeger_tiefe"]) * D(params["traeger_hoehe"]) * D(params["sparren_breite"])
    for pair in inspect["pairs"]:
        kind, a, b = pair["kind"], pair["a"], pair["b"]
        volume = pair["common_mm3"]
        # Die beiden Kopfbänder am Mittelpfosten kreuzen sich im Modell immer auf der Pfostenachse
        # (Schnitt im Pfosten, 1 Würfel Kopfbandbreite × Stärke²): Bauweise, keine Kollision.
        if kind == "kopfband_kopfband" and own_post(a) != own_post(b) and volume > VOLUME_TOL_MM3:
            found.add("kopfband_kollision")
        elif kind == "kopfband_pfosten" and b != own_post(a) and volume > VOLUME_TOL_MM3:
            found.add("kopfband_durch_pfosten")
        elif kind == "sparren_sparren" and volume > VOLUME_TOL_MM3:
            found.add("sparren_ueberlappen")
        elif kind == "sparren_traeger" and _x_overlap(parts[a]["bbox"], parts[b]["bbox"]):
            # Randsparren im Dachüberstand liegen neben dem Träger: dort keine Aussage.
            if pair["dist_mm"] > GAP_TOL_MM:
                found.add("sparren_schwebt")
            if D(repr(volume)) > SINK_SHARE * slab:
                found.add("sparren_im_traeger")

    roof = parts.get("Dachplatte")
    if roof:
        for beam in ("TraegerVorne", "TraegerHinten"):
            box = parts.get(beam, {}).get("bbox")
            if box and (box[0] < roof["bbox"][0] - 0.5 or box[1] > roof["bbox"][1] + 0.5
                        or box[2] < roof["bbox"][2] - 0.5 or box[3] > roof["bbox"][3] + 0.5):
                found.add("traeger_ausserhalb_dach")

    starts = sorted(part["bbox"][0] for part in parts.values() if part["group"] == "SparrenGruppe")
    gaps = [b - a for a, b in zip(starts, starts[1:])]
    if gaps and max(gaps) > params["sparren_abstand_max"] + 0.5:
        found.add("sparren_abstand_zu_gross")
    return sorted(found)


def total_height(inspect):
    """Höchster Punkt des Modells in mm (Oberkante Dachplatte) oder None."""
    tops = [part["bbox"][5] for part in inspect["parts"].values()]
    return round(max(tops)) if tops else None


def classify(record):
    """Bewertung eines Laufs: fehler, geometrie, hinweise (Listen von IDs), gueltig, gesamthoehe_mm."""
    result = record["result"]
    params = record["params"]
    inspect = record.get("inspect")
    errors = sorted({error["code"] for error in result.get("errors", [])})
    if record["dauer_s"] > PRODUCTION_LIMIT_S and "freecad_timeout" not in errors:
        errors.append("zeitlimit_120s")

    geometry = []
    height = None
    bottom = (result.get("kennwerte") or {}).get("unterkante_kopfband_mm")
    if bottom is not None and bottom <= 0:
        geometry.append("kopfband_im_boden")
    if inspect is not None:
        if inspect.get("error"):
            errors.append("vermessung_fehlgeschlagen")
        else:
            geometry += geometry_findings(inspect, params)
            height = total_height(inspect)

    hints = []
    if height is not None and height > MAX_HEIGHT_MM:
        hints.append("gesamthoehe_ueber_5m")
    if any(check["id"] == "kopfband_unter_lichter_hoehe" and not check["ok"] for check in result.get("checks", [])):
        hints.append("kopfband_unter_lichter_hoehe")
    if record["dauer_s"] > SLOW_S:
        hints.append("laufzeit_lang")

    return {
        "fehler": errors,
        "geometrie": sorted(set(geometry)),
        "hinweise": hints,
        "gueltig": result.get("ok") is True and not errors and not geometry,
        "gesamthoehe_mm": height,
    }


def reason(record):
    """Grund, warum ein Lauf nicht gültig ist (Text für die Tabelle)."""
    verdict = classify(record)
    return ", ".join(verdict["fehler"] + verdict["geometrie"]) or "gültig"


# --- Auswertung je Alias ---------------------------------------------------------------


def alias_points(records, basis, alias, bases):
    """(Wert, Datensatz) aller Läufe auf `basis`, die nur `alias` ändern, plus Basislauf; nach Wert sortiert."""
    points = []
    for record in records:
        if record["basis"] != basis:
            continue
        if record["changes"] == {}:
            points.append((parse_value(alias, bases[basis]["params"][alias]), record))
        elif set(record["changes"]) == {alias}:
            points.append((record["changes"][alias], record))
    return sorted(points, key=lambda point: point[0])


def segments(values):
    """Sortierte Werte zu Text: zusammenhängend im Raster → „von–bis“, sonst durch Komma getrennt."""
    return ", ".join(fmt(group[0]) if len(group) == 1 else "{}–{}".format(fmt(group[0]), fmt(group[-1]))
                     for group in values) if values else "–"


def runs_of(points, predicate):
    """Zusammenhängende Läufe (im sortierten Raster) von Werten, für die predicate gilt."""
    groups = []
    current = []
    for value, record in points:
        if predicate(record):
            current.append(value)
        elif current:
            groups.append(current)
            current = []
    if current:
        groups.append(current)
    return groups


def limits(points):
    """(untere Grenze, obere Grenze) als Text: nächster ungültiger Wert außerhalb des gültigen Bereichs + Grund."""
    valid = [index for index, (_, record) in enumerate(points) if classify(record)["gueltig"]]
    if not valid:
        return "kein gültiger Wert", "kein gültiger Wert"
    low = high = "– (nicht erreicht)"
    if valid[0] > 0:
        value, record = points[valid[0] - 1]
        low = "{}: {}".format(fmt(value), reason(record))
    if valid[-1] < len(points) - 1:
        value, record = points[valid[-1] + 1]
        high = "{}: {}".format(fmt(value), reason(record))
    return low, high


def yaml_nodes():
    """cad_alias → Liste der Knoten (id, bounds, cad_supported_values) aus carport.yaml."""
    tree = yaml.safe_load(CARPORT_YAML.read_text(encoding="utf-8"))
    nodes = {}
    for node in tree["nodes"]:
        if node.get("cad_alias"):
            nodes.setdefault(node["cad_alias"], []).append(node)
    return nodes


def compare_bounds(bounds, points):
    """Abgleich YAML-bounds ↔ gemessene Gültigkeit (nur im getesteten Raster)."""
    minimum = None if bounds.get("minimum") is None else D(str(bounds["minimum"]))
    maximum = None if bounds.get("maximum") is None else D(str(bounds["maximum"]))

    def allowed(value):
        return (minimum is None or D(str(value)) >= minimum) and (maximum is None or D(str(value)) <= maximum)

    verdicts = [(value, classify(record)["gueltig"]) for value, record in points]
    if not any(ok for _, ok in verdicts):
        return "nicht baubar"
    states = []
    too_wide = [value for value, ok in verdicts if not ok and allowed(value)]
    too_narrow = [value for value, ok in verdicts if ok and not allowed(value)]
    if too_wide:
        states.append("YAML zu weit ({})".format(", ".join(fmt(v) for v in too_wide)))
    if too_narrow:
        states.append("YAML zu eng ({})".format(", ".join(fmt(v) for v in too_narrow)))
    return "; ".join(states) or "passt"


def _bounds_text(nodes):
    texts = []
    for node in nodes:
        bounds = node.get("bounds") or {}
        text = "{}: {} – {}".format(node["id"], fmt_bound(bounds.get("minimum")), fmt_bound(bounds.get("maximum")))
        if node.get("cad_supported_values"):
            text += " (cad_supported_values {})".format(node["cad_supported_values"])
        texts.append(text)
    return "<br>".join(texts)


def fmt_bound(value):
    return "null" if value is None else str(value)


def hint_text(points):
    texts = []
    for hint in ("gesamthoehe_ueber_5m", "kopfband_unter_lichter_hoehe", "laufzeit_lang"):
        groups = runs_of(points, lambda record, hint=hint: classify(record)["gueltig"]
                         and hint in classify(record)["hinweise"])
        if groups:
            texts.append("{}: {}".format(hint, segments(groups)))
    return "<br>".join(texts) or "–"


def main_table(records, bases, nodes):
    head = ("| Alias | Basis | Getestet | Baut (ok) | Gültig | Grenze unten – Grund | Grenze oben – Grund "
            "| Abhängig von | YAML-bounds heute | Abgleich | Hinweise (→ Peter) | Vorschlag |")
    lines = [head, "|" + "---|" * 12]
    for alias in GRID:
        for basis in bases:
            points = alias_points(records, basis, alias, bases)
            if len(points) < 2:
                continue
            tested = "{} – {} ({} Werte)".format(fmt(points[0][0]), fmt(points[-1][0]), len(points))
            built = segments(runs_of(points, lambda record: record["result"].get("ok") is True))
            valid = segments(runs_of(points, lambda record: classify(record)["gueltig"]))
            low, high = limits(points)
            alias_nodes = nodes.get(alias, [])
            bounds = alias_nodes[0].get("bounds", {}) if alias_nodes else {}
            lines.append("| {} | {} | {} | {} | {} | {} | {} | {} | {} | {} | {} | |".format(
                alias, basis, tested, built, valid, low, high, DEPENDS_ON[alias], _bounds_text(alias_nodes),
                compare_bounds(bounds, points), hint_text(points)))
    return "\n".join(lines)


def zero_checks(record):
    """Prüfungen für einen Lauf mit 0° (Plan, Abschnitt 4). Liste (Prüfung, ok)."""
    result = record["result"]
    params = record["params"]
    if not result.get("ok") or not record.get("inspect") or record["inspect"].get("error"):
        return [("baut", False)]
    kennwerte = result["kennwerte"]
    parts = record["inspect"]["parts"]
    post_rows = [row for row in result["bom"] if row["bauteil"] == "Pfosten"]
    rafter_rows = [row for row in result["bom"] if row["bauteil"] == "Sparren"]
    rafters = [part["bbox"] for part in parts.values() if part["group"] == "SparrenGruppe"]
    roof = parts["Dachplatte"]["bbox"]
    return [
        ("baut", True),
        ("Pfosten gleich hoch", kennwerte["hoehe_hinterer_pfosten_mm"] == params["lichte_hoehe"]),
        ("Pfosten in einer Stücklistenzeile", len(post_rows) == 1 and post_rows[0]["anzahl"] == kennwerte["anzahl_pfosten"]),
        ("Querträger gleich hoch", abs(parts["TraegerVorne"]["bbox"][4] - parts["TraegerHinten"]["bbox"][4]) < 0.5),
        ("Sparren waagerecht", all(abs(box[5] - box[4] - params["sparren_hoehe"]) < 0.5 for box in rafters)),
        ("Sparrenlänge = Dachtiefe", len(rafter_rows) == 1 and rafter_rows[0]["laenge_mm"] == kennwerte["dachtiefe_nenn_mm"]),
        ("Dachplatte waagerecht", abs(roof[5] - roof[4] - params["dach_dicke"]) < 0.5),
        ("Sparren liegen auf", "sparren_schwebt" not in classify(record)["geometrie"]),
    ]


def zero_table(records):
    rows = [record for record in records
            if "dachwinkel" in record["changes"] and record["changes"]["dachwinkel"] <= D(2)
            and record["changes"]["dachwinkel"] >= 0]
    rows.sort(key=lambda record: (record["basis"], record["changes"]["dachwinkel"], record["key"]))
    lines = ["| Basis | Änderungen | Gültig | Grund | Prüfungen nicht erfüllt | Volumen gesamt m³ | Gesamthöhe mm |",
             "|---|---|---|---|---|---|---|"]
    for record in rows:
        verdict = classify(record)
        failed = [name for name, ok in zero_checks(record) if not ok] if record["changes"]["dachwinkel"] == 0 else ["(nur 0° geprüft)"]
        changes = ", ".join("{}={}".format(alias, fmt(value)) for alias, value in sorted(record["changes"].items()))
        lines.append("| {} | {} | {} | {} | {} | {} | {} |".format(
            record["basis"], changes, "ja" if verdict["gueltig"] else "nein", reason(record),
            ", ".join(failed) or "keine", record["result"].get("kennwerte", {}).get("volumen_gesamt_m3", "–"),
            verdict["gesamthoehe_mm"] if verdict["gesamthoehe_mm"] is not None else "–"))
    return "\n".join(lines)


def timing_text(records):
    durations = sorted(record["dauer_s"] for record in records)
    slowest = sorted(records, key=lambda record: record["dauer_s"], reverse=True)[:5]
    lines = ["Läufe: {}, Median {:.1f} s, Summe {:.0f} s.".format(
        len(durations), statistics.median(durations), sum(durations)), "", "Langsamste Läufe:", ""]
    lines += ["- {}: {:.1f} s".format(record["key"], record["dauer_s"]) for record in slowest]
    return "\n".join(lines)


def build_report(records, bases, nodes):
    versions = sorted({record["result"].get("freecad_version") or "?" for record in records})
    return "\n".join([
        "# AP-2.16 – Gemessene Grenzen des Carport-Modells",
        "",
        "Stand: {}. Läufe: {}. FreeCAD: {}. Erzeugt mit `backend/scripts/scan_grenzen.py`.".format(
            datetime.now().strftime("%Y-%m-%d"), len(records), ", ".join(versions)),
        "",
        "Je Lauf wurde genau ein Alias gegenüber `job_1_stellplatz_5grad.json` (1SP_5grad) bzw. "
        "`job_2_stellplaetze_25grad.json` (2SP_25grad) geändert. Die Grenzen gelten daher **bezogen auf diese "
        "Basis**; hängt eine Grenze von anderen Werten ab (Spalte „Abhängig von“), ist sie als Beziehung zu "
        "verstehen, nicht als feste Zahl.",
        "",
        "- **Baut (ok)**: `result.json` hat `ok: true`.",
        "- **Gültig**: baut und hat keinen GEOMETRIE-Befund (z. B. Kopfband im Boden, Bauteile ineinander).",
        "- **Hinweise** sind gültig, aber ungewöhnlich; zur Entscheidung an Peter.",
        "- Gemessen ist nur die Geometrie. Fachliche Grenzen (Querschnitte, Spannweiten) sind nicht geprüft.",
        "",
        "## Ergebnis je Alias",
        "",
        main_table(records, bases, nodes),
        "",
        "## 0° (Flachdach als Pultdach)",
        "",
        zero_table(records),
        "",
        "## Laufzeit",
        "",
        timing_text(records),
        "",
    ])


def write_csv(records, path):
    columns = ["basis", "gruppe", "aenderungen", "ok", "gueltig", "fehler", "geometrie", "hinweise", "dauer_s",
               "gesamthoehe_mm", "hoehe_hinterer_pfosten_mm", "anzahl_sparren", "unterkante_kopfband_mm",
               "dachbreite_mm", "meldungen"]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(columns)
        for record in sorted(records, key=lambda record: record["key"]):
            verdict = classify(record)
            kennwerte = record["result"].get("kennwerte") or {}
            writer.writerow([
                record["basis"], record["gruppe"],
                ";".join("{}={}".format(alias, fmt(value)) for alias, value in sorted(record["changes"].items())),
                record["result"].get("ok"), verdict["gueltig"], ";".join(verdict["fehler"]),
                ";".join(verdict["geometrie"]), ";".join(verdict["hinweise"]), record["dauer_s"],
                verdict["gesamthoehe_mm"], kennwerte.get("hoehe_hinterer_pfosten_mm"), kennwerte.get("anzahl_sparren"),
                kennwerte.get("unterkante_kopfband_mm"), kennwerte.get("dachbreite_mm"),
                " | ".join(error["meldung"] for error in record["result"].get("errors", [])),
            ])


# --- Speichern, Verfeinern, Einstieg ----------------------------------------------------------


def save_records(records, scan_dir):
    path = scan_dir / "records.json"
    path.write_text(json.dumps(records, default=str, ensure_ascii=False, indent=1), encoding="utf-8")


def load_records(scan_dir):
    path = scan_dir / "records.json"
    if not path.is_file():
        return []
    records = json.loads(path.read_text(encoding="utf-8"))
    for record in records:
        record["changes"] = {alias: parse_value(alias, value) for alias, value in record["changes"].items()}
        record["params"]["dachwinkel"] = parse_value("dachwinkel", record["params"]["dachwinkel"])
        if record["wert"] is not None:
            record["wert"] = parse_value(record["alias"], record["wert"])
    return records


def refine_specs(records, bases):
    """Mittelpunkte aller Intervalle, an denen gültig ↔ ungültig wechselt."""
    specs = []
    for alias in GRID:
        if alias == "stellplaetze":
            continue
        for basis in bases:
            points = alias_points(records, basis, alias, bases)
            for (low, low_record), (high, high_record) in zip(points, points[1:]):
                if classify(low_record)["gueltig"] != classify(high_record)["gueltig"]:
                    middle = midpoint(alias, low, high)
                    if middle is not None:
                        specs.append(make_spec(basis, {alias: middle}, "verfeinert"))
    return specs


def process(specs, records, bases, scan_dir, workers):
    specs = unique(specs, (record["key"] for record in records))
    if not specs:
        return records
    print("{} Läufe …".format(len(specs)), flush=True)
    new = run_all(specs, bases, scan_dir, workers)
    records = records + new
    save_records(records, scan_dir)
    print("Vermessung von {} Modellen …".format(sum(1 for record in new if record["fcstd"])), flush=True)
    inspect_models(records, scan_dir)
    save_records(records, scan_dir)
    return records


def print_summary(records):
    print()
    print("{:<45} {:>6} {:>7}  {}".format("Lauf", "Dauer", "gültig", "Befunde"))
    for record in sorted(records, key=lambda record: record["key"]):
        verdict = classify(record)
        findings = verdict["fehler"] + verdict["geometrie"] + ["H:" + hint for hint in verdict["hinweise"]]
        print("{:<45} {:>5.1f}s {:>7}  {}".format(record["key"], record["dauer_s"],
                                                  "ja" if verdict["gueltig"] else "nein", ", ".join(findings)))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--pilot", action="store_true", help="nur die 10 Pilotläufe")
    parser.add_argument("--zero", action="store_true", help="zusätzlich die 0°-Gruppe")
    parser.add_argument("--refine", action="store_true", help="Grenzen bis zu 3× halbieren")
    parser.add_argument("--only", action="append", choices=sorted(GRID), help="nur diese Aliase rastern")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--out", type=Path, help="Messordner (Standard: data/scan/<Zeit>); vorhandene Läufe werden übernommen")
    parser.add_argument("--docs", action="store_true", help="grenzen.md und scan.csv nach docs/messungen/ schreiben")
    args = parser.parse_args(argv)
    # Windows-Konsole in GBK o. Ä.: Umlaute nicht abbrechen lassen (wie run_job.main).
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")

    scan_dir = (args.out or SCAN_ROOT / datetime.now().strftime("%Y%m%d-%H%M%S")).resolve()
    scan_dir.mkdir(parents=True, exist_ok=True)
    bases = load_bases()
    records = load_records(scan_dir)

    if args.pilot:
        specs = pilot_specs()
    else:
        specs = [spec for spec in grid_specs(bases)
                 if not args.only or spec["alias"] in args.only or spec["alias"] == "basis"]
        if args.zero:
            specs += zero_specs(bases)
    records = process(specs, records, bases, scan_dir, args.workers)
    if args.refine:
        for _ in range(REFINE_ROUNDS):
            records = process(refine_specs(records, bases), records, bases, scan_dir, args.workers)

    nodes = yaml_nodes()
    report = build_report(records, bases, nodes)
    (scan_dir / "grenzen.md").write_text(report, encoding="utf-8")
    write_csv(records, scan_dir / "scan.csv")
    if args.docs:
        DOCS_DIR.mkdir(parents=True, exist_ok=True)
        (DOCS_DIR / "AP-2.16-grenzen.md").write_text(report, encoding="utf-8")
        write_csv(records, DOCS_DIR / "AP-2.16-scan.csv")
    print_summary(records)
    print("\nErgebnis: {}".format(scan_dir))
    return 0


if __name__ == "__main__":
    sys.exit(main())
