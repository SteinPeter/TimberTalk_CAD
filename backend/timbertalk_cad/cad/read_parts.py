"""Stückliste, Kennwerte und Hinweise eines freien Modells, gelesen aus dem FreeCAD-Dokument.

Wie read_bom.py: Es wird nur gelesen, was im Modell steht, nie der Auftrag. Dieses Modul
importiert FreeCAD nicht und lässt sich deshalb mit nachgebauten Objekten testen.
"""

import math
import time
from decimal import Decimal

from timbertalk_cad.cad import build_parts, supports
from timbertalk_cad.cad.read_bom import _check, _dot, _shape, _value, group_rows, round_mm, to_m3_text, volume_mismatches

GROUP_TYPE = "App::DocumentObjectGroup"
CONNECTED_MM = 1
OVERLAP_SHARE = 0.1
MAX_NAMED = 10
# Der Abstand zweier Körper kostet mehrere Millisekunden, bei 200 Teilen gibt es 19.900 Paare.
# Die Hinweise dürfen den Bau nicht ins Zeitlimit des Adapters (120 s) treiben.
HINT_SECONDS = 40


def read_box(obj, sizes):
    """Quader für supports.py: Ecke und drei Achsen aus dem Placement, dazu die Maße."""
    matrix = obj.Placement.toMatrix()
    rows = [[getattr(matrix, "A{}{}".format(row, column)) for column in (1, 2, 3, 4)] for row in (1, 2, 3)]
    *axes, corner = ([row[column] for row in rows] for column in range(4))
    return {"corner": corner, "axes": axes, "sizes": [float(size) for size in sizes]}


def read_parts(doc):
    """Alle Bauteile aus den Gruppen lesen. Ergebnis: (Bauteile, Probleme)."""
    parts, problems, grouped = [], [], set()
    for group in doc.Objects:
        if group.TypeId != GROUP_TYPE:
            continue
        for obj in group.Group:
            grouped.add(obj.Name)
            shape = _shape(obj)
            if obj.TypeId != "Part::Box" or shape is None or not shape.isValid() or len(shape.Solids) != 1:
                problems.append("{} hat keine gültige Quaderform.".format(obj.Label))
                continue
            length, width, height = (_value(getattr(obj, edge)) for edge in ("Length", "Width", "Height"))
            parts.append({
                "name": obj.Name,
                "label": obj.Label,
                "part_name": obj.Bauteilname,
                "bauteil": group.Bauteilart,
                "material": obj.Material,
                "q1": width,
                "q2": height,
                "length": length,
                "volume_mm3": Decimal(repr(float(shape.Volume))),
                "expected_mm3": width * height * length,
                "shape": shape,
                "box": read_box(obj, (length, width, height)),
            })
    for obj in doc.Objects:
        if obj.TypeId != GROUP_TYPE and obj.Name not in grouped and _shape(obj) is not None:
            problems.append("{} ({}) gehört zu keiner Bauteilgruppe.".format(obj.Label, obj.Name))
    return parts, problems


def list_parts(doc, parts):
    """`parts` für result.json: die Bauteile, wie sie im Modell liegen, in der Reihenfolge im GLB."""
    import FreeCAD as App  # nur im FreeCAD-Prozess verfügbar

    result = []
    for part in parts:
        obj = doc.getObject(part["name"])
        length, width, height = part["length"], part["q1"], part["q2"]
        # Umkehrung von build_parts.build_model(): Länge = X der Box, Breite = Y, Höhe = Z.
        start, end = ([round_mm(v) for v in obj.Placement.multVec(App.Vector(x, width / 2, height / 2))]
                      for x in (0, length))
        _, _, ey, ez = build_parts.part_axes(start, end)
        turned = obj.Placement.Rotation.multVec(App.Vector(0, 1, 0))
        roll = math.degrees(math.atan2(_dot(turned, ez), _dot(turned, ey)))
        result.append({
            "name": obj.Bauteilname,
            "bauteil": part["bauteil"],
            "material": part["material"],
            "breite_mm": round_mm(width),
            "hoehe_mm": round_mm(height),
            "start": dict(zip(build_parts.AXES, start)),
            "ende": dict(zip(build_parts.AXES, end)),
            "drehung_grad": round_mm(roll),
            "laenge_mm": round_mm(length),
        })
    return result


def read_kennwerte(parts):
    """Außenmaße, Anzahl und Volumen des gebauten Modells."""
    boxes = [part["shape"].optimalBoundingBox() for part in parts]

    def size(low, high):
        return round_mm(max(getattr(box, high) for box in boxes) - min(getattr(box, low) for box in boxes))

    return {
        "laenge_x_mm": size("XMin", "XMax"),
        "tiefe_y_mm": size("YMin", "YMax"),
        "hoehe_z_mm": size("ZMin", "ZMax"),
        "anzahl_bauteile": len(parts),
        "volumen_gesamt_m3": to_m3_text(sum((part["volume_mm3"] for part in parts), Decimal(0))),
    }


def _box_overlaps(a, b):
    """Überdeckung zweier BoundBoxen je Achse in mm, negativ = Abstand."""
    return [
        min(getattr(a, axis + "Max"), getattr(b, axis + "Max")) - max(getattr(a, axis + "Min"), getattr(b, axis + "Min"))
        for axis in "XYZ"
    ]


def compare_parts(parts, seconds=HINT_SECONDS, clock=time.monotonic):
    """Alle Paare vergleichen. Ergebnis: (unverbundene Namen, Paare mit Durchdringung, vollständig?)."""
    deadline = clock() + seconds
    shapes = [part["shape"] for part in parts]
    boxes = [shape.BoundBox for shape in shapes]
    root = list(range(len(parts)))  # Bauteile mit derselben Wurzel hängen zusammen.

    def find(index):
        while root[index] != index:
            index = root[index]
        return index

    overlapping, near, complete = [], [], True
    for i in range(len(parts)):
        for j in range(i + 1, len(parts)):
            overlaps = _box_overlaps(boxes[i], boxes[j])
            if min(overlaps) < -CONNECTED_MM:
                continue
            near.append((i, j))
            limit = OVERLAP_SHARE * min(float(parts[i]["volume_mm3"]), float(parts[j]["volume_mm3"]))
            # Das gemeinsame Volumen ist nie größer als die Überdeckung der BoundBoxen.
            if min(overlaps) <= 0 or overlaps[0] * overlaps[1] * overlaps[2] <= limit:
                continue
            if clock() > deadline:
                complete = False
                continue
            common = shapes[i].common(shapes[j]).Volume
            if common > 0:
                root[find(j)] = find(i)
            if common > limit:
                overlapping.append((parts[i]["label"], parts[j]["label"]))
    for i, j in near:
        if find(i) == find(j):
            continue
        if clock() > deadline:
            complete = False
            break
        if shapes[i].distToShape(shapes[j])[0] <= CONNECTED_MM:
            root[find(j)] = find(i)

    groups = {}
    for index in range(len(parts)):
        groups.setdefault(find(index), []).append(index)
    largest = max(groups.values(), key=len) if groups else []
    loose = [part["label"] for index, part in enumerate(parts) if index not in largest]
    return loose, overlapping, complete


def listing(items):
    """Höchstens 10 Einträge nennen, danach „und n weitere“."""
    text = ", ".join(items[:MAX_NAMED])
    rest = len(items) - MAX_NAMED
    return "{} und {} weitere".format(text, rest) if rest > 0 else text


def _names(parts):
    """Label im Modell → Name in der Bauteilliste. FreeCAD ändert doppelte Labels."""
    return {part["label"]: part.get("part_name", part["label"]) for part in parts}


def _add_finding(findings, check_id, names, text):
    """Ein einzelner Befund für `befunde`. Der Text beginnt mit den Namen der Teile."""
    if findings is not None:
        findings.append({"pruefung": check_id, "teile": names, "meldung": text})


def make_hints(parts, findings=None):
    """Hinweise in `checks`. Sie brechen den Bau nie ab, auch nicht, wenn FreeCAD dabei scheitert.

    An die Liste `findings` kommt jeder Befund einzeln. „Konnte nicht geprüft werden“ ist keiner.
    """
    names = _names(parts)
    try:
        loose, overlapping, complete = compare_parts(parts)
    except Exception:  # noqa: BLE001 – FreeCAD wirft verschiedene Fehlerarten
        loose, overlapping, complete = [], [], False
    if complete:
        for label in loose:
            _add_finding(findings, "bauteile_verbunden", [names[label]],
                         "{} hat keine Verbindung zum übrigen Modell.".format(names[label]))
    for a, b in overlapping:
        _add_finding(findings, "keine_durchdringung", [names[a], names[b]], "{} und {} stecken ineinander.".format(names[a], names[b]))
    unknown = "{} nicht für alle Bauteile geprüft werden."
    if loose and complete:
        connected = _check("bauteile_verbunden", False, "Ohne Verbindung zum übrigen Modell: {}.".format(listing(loose)))
    elif not complete:
        connected = _check("bauteile_verbunden", False, unknown.format("Ob alles verbunden ist, konnte"))
    else:
        connected = _check("bauteile_verbunden", True, "Alle Bauteile sind miteinander verbunden.")
    if overlapping:
        pairs = listing(["{} mit {}".format(*pair) for pair in overlapping])
        separate = _check("keine_durchdringung", False, "Diese Bauteile stecken ineinander: {}.".format(pairs))
    elif not complete:
        separate = _check("keine_durchdringung", False, unknown.format("Ob Bauteile ineinanderstecken, konnte"))
    else:
        separate = _check("keine_durchdringung", True, "Keine Bauteile stecken deutlich ineinander.")
    return [connected, separate]


def _ground_check(lowest):
    distance = round_mm(abs(lowest))
    if lowest > supports.CONTACT_MM:
        text = "Das Modell schwebt: Der tiefste Punkt liegt {} mm über dem Boden.".format(distance)
    elif lowest < -supports.CONTACT_MM:
        text = "Das Modell reicht {} mm unter den Boden.".format(distance)
    else:
        return _check("auf_dem_boden", True, "Das Modell steht auf dem Boden.")
    return _check("auf_dem_boden", False, text)


def make_support_hints(parts, findings=None):
    """Hinweise zur Lage: Boden, Auflager und Auflagefläche. Keine Aussage zur Tragfähigkeit.

    `findings` wie bei make_hints().
    """
    names = _names(parts)
    try:
        found = supports.check_model(parts)
    except Exception:  # noqa: BLE001 – ein Rechenfehler darf den Bau nicht abbrechen
        return [_check(check_id, False, "{} konnte nicht geprüft werden.".format(what)) for check_id, what in (
            ("auf_dem_boden", "Ob das Modell auf dem Boden steht,"),
            ("auflager", "Ob alle Bauteile aufliegen,"),
            ("auflageflaeche", "Ob die Auflageflächen groß genug sind,"))]
    ground = _ground_check(found["lowest"])
    if not ground["ok"]:
        _add_finding(findings, "auf_dem_boden", [], ground["meldung"])
    for label, reason in found["unheld"].items():
        _add_finding(findings, "auflager", [names[label]], "{} liegt nicht richtig auf: {}.".format(names[label], reason))
    for label, others in found["edge_only"].items():
        _add_finding(findings, "auflageflaeche", [names[label]], "{} liegt nur an der Kante auf: {}.".format(
            names[label], listing([names[other] for other in others])))
    unheld = ["{} ({})".format(*item) for item in found["unheld"].items()]
    edge_only = ["{} auf {}".format(label, listing(others)) for label, others in found["edge_only"].items()]
    if unheld:
        held = _check("auflager", False, "Ohne ausreichendes Auflager: {}.".format(listing(unheld)))
    else:
        held = _check("auflager", True, "Alle {}Bauteile liegen auf.".format("übrigen " if edge_only else ""))
    if edge_only:
        area = _check("auflageflaeche", False, "Nur an der Kante aufgelegt: {}.".format(listing(edge_only)))
    else:
        area = _check("auflageflaeche", True, "Kein Bauteil liegt nur an der Kante auf.")
    return [ground, held, area]


def read_model(doc, expected_count):
    """Ergebnis wie read_bom.read_bom, dazu die Bauteile für den GLB-Export und zuletzt die Befunde."""
    parts, problems = read_parts(doc)
    if len(parts) != expected_count:
        problems.append("Im Modell stehen {} Bauteile, erwartet sind {}.".format(len(parts), expected_count))
    wrong = volume_mismatches(parts)
    if wrong:
        problems.append("CAD-Volumen passt nicht zu den Bauteilmaßen bei: {}.".format(listing(wrong)))
    errors = [{"code": "bom_mismatch", "meldung": problem} for problem in problems]
    if errors:
        return parts, group_rows(parts), {}, [], errors, []
    findings = []
    checks = make_hints(parts, findings) + make_support_hints(parts, findings)
    return parts, group_rows(parts), read_kennwerte(parts), checks, errors, findings
