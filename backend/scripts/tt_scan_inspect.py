"""AP-2.16: gebaute carport.FCStd öffnen und vermessen (läuft in freecadcmd).

Aufruf durch scripts/scan_grenzen.py, ein Prozess für viele Modelle:

    TT_SCAN_LIST=<liste.json> TT_SCAN_OUT=<ergebnis.json> freecadcmd tt_scan_inspect.py

- TT_SCAN_LIST: JSON-Liste mit Pfaden zu carport.FCStd.
- TT_SCAN_OUT: JSON-Objekt Pfad → Messung.

Gemessen wird nur, nicht bewertet (die Bewertung steht in scan_grenzen.py und ist dort ohne
FreeCAD getestet). Je Modell:
- `parts`: Bauteilname → Gruppe und BoundBox [xmin, xmax, ymin, ymax, zmin, zmax] in mm.
- `pairs`: Schnittvolumen (mm³) nur für die fachlich relevanten Paare: Kopfband–Kopfband,
  Kopfband–Pfosten, benachbarte Sparren, Sparren–Querträger (dort auch der Abstand in mm).
  Paare, deren BoundBoxen sich nicht schneiden, fehlen (außer Sparren–Querträger).

Der Dateiname hat ein Präfix, weil freecadcmd ein Skript als Modul seines Dateinamens lädt
(siehe test_run_job_freecad.py). Nur Standardbibliothek und FreeCAD.
"""

import json
import os
import sys

GROUPS = ("PfostenGruppe", "TraegerGruppe", "KopfbandGruppe", "SparrenGruppe", "DachGruppe")


def _bbox(shape):
    box = shape.BoundBox
    return [box.XMin, box.XMax, box.YMin, box.YMax, box.ZMin, box.ZMax]


def _boxes_overlap(a, b):
    # Echte Überschneidung in allen drei Achsen; bloßes Berühren zählt nicht.
    return all(a[2 * i] < b[2 * i + 1] and b[2 * i] < a[2 * i + 1] for i in range(3))


def _measure(App, path):
    doc = App.openDocument(path)
    try:
        parts = {}
        shapes = {}
        names = {group: [] for group in GROUPS}
        for group in GROUPS:
            for obj in doc.getObject(group).Group:
                shapes[obj.Name] = obj.Shape
                parts[obj.Name] = {"group": group, "bbox": _bbox(obj.Shape)}
                names[group].append(obj.Name)

        pairs = []

        def add(kind, a, b, with_distance=False):
            overlap = _boxes_overlap(parts[a]["bbox"], parts[b]["bbox"])
            if not overlap and not with_distance:
                return
            entry = {"kind": kind, "a": a, "b": b, "common_mm3": 0.0}
            if overlap:
                entry["common_mm3"] = float(shapes[a].common(shapes[b]).Volume)
            if with_distance:
                entry["dist_mm"] = float(shapes[a].distToShape(shapes[b])[0])
            pairs.append(entry)

        braces = names["KopfbandGruppe"]
        rafters = sorted(names["SparrenGruppe"])  # Sparren01, Sparren02, … = Reihenfolge in X
        for index, a in enumerate(braces):
            for b in braces[index + 1:]:
                add("kopfband_kopfband", a, b)
        for a in braces:
            for b in names["PfostenGruppe"]:
                add("kopfband_pfosten", a, b)
        for a, b in zip(rafters, rafters[1:]):
            add("sparren_sparren", a, b)
        for a in rafters:
            for b in names["TraegerGruppe"]:
                add("sparren_traeger", a, b, with_distance=True)
        return {"parts": parts, "pairs": pairs, "error": None}
    finally:
        App.closeDocument(doc.Name)


def main():
    import FreeCAD as App

    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")

    with open(os.environ["TT_SCAN_LIST"], encoding="utf-8") as handle:
        paths = json.load(handle)
    measured = {}
    for path in paths:
        try:
            measured[path] = _measure(App, path)
        except Exception as exc:  # noqa: BLE001 – ein kaputtes Modell soll die anderen nicht aufhalten
            measured[path] = {"parts": {}, "pairs": [], "error": "{}: {}".format(type(exc).__name__, exc)}
    with open(os.environ["TT_SCAN_OUT"], "w", encoding="utf-8") as handle:
        json.dump(measured, handle)
    return 0


if __name__ in ("__main__", "tt_scan_inspect"):
    main()
