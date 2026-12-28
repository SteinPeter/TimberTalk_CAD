"""Stückliste aus den Bauteilen des gebauten Modells (docs/schnittstellen.md, Abschnitt 2).

Grundsatz (CLAUDE.md): Die Stückliste wird aus dem Modell GELESEN, nie parallel berechnet.
Längen und Querschnitte kommen aus den Box-Maßen der Bauteile, Volumen aus Shape.Volume.

Übernommen:
- aus AP-2.3 (vorlagen/extract_components.py, extract()): jedes Geometrieobjekt gehört zu
  genau einer Bauteilgruppe, Gruppen sind nur Container, leere/ungültige Formen und Nicht-Quader
  werden gemeldet, die Solids einer Gruppe passen zu ihren Mitgliedern; Rundung display_mm()
  (kaufmännisch über Decimal) als round_mm().
- aus Makro v2, Teil B (_geometrie(), _modell_lesen()): welche Box-Kante Querschnitt und Länge
  ist, Volumenprobe gegen die Box-Maße, Zusammenfassen gleicher Bauteile.

Dieses Modul importiert FreeCAD nicht; es liest nur Eigenschaften der Objekte. Deshalb lässt es
sich in CI mit nachgebauten Objekten testen.
"""

from decimal import ROUND_HALF_UP, Decimal

from timbertalk_cad.cad import build_parts

# (Gruppe im Modell, Bauteil in der Stückliste, Material) – Reihenfolge = Reihenfolge der Zeilen.
GROUPS = (
    ("PfostenGruppe", "Pfosten", "Holz"),
    ("TraegerGruppe", "Querträger", "Holz"),
    ("KopfbandGruppe", "Kopfband", "Holz"),
    ("SparrenGruppe", "Sparren", "Holz"),
    ("DachGruppe", "Dachplatte", "Dachplatte (schematisch)"),
)
WOOD = "Holz"

# Welche Box-Kanten (Querschnitt 1, Querschnitt 2, Länge) sind (Makro v2, Teil B, _geometrie()).
# Die Drehung im Placement ändert diese lokalen Maße nicht.
EDGES = {
    "Pfosten": ("Length", "Width", "Height"),
    "Querträger": ("Width", "Height", "Length"),
    "Kopfband": ("Width", "Height", "Length"),
    "Sparren": ("Length", "Height", "Width"),
    "Dachplatte": ("Length", "Height", "Width"),
}

# Richtung der Box-Kanten im eigenen Koordinatensystem der Box.
EDGE_AXES = {"Length": (1, 0, 0), "Width": (0, 1, 0), "Height": (0, 0, 1)}
PARALLEL_TOLERANCE = 0.001

MM3_PER_M3 = Decimal(10) ** 9
SIX_PLACES = Decimal("0.000001")


def round_mm(value):
    """Kaufmännisch auf ganze mm (offener Punkt 3): 777,8 → 778, 2949,5 → 2950.

    Wie display_mm() aus AP-2.3: über die Dezimaldarstellung, nicht mit round()
    (das rundet 2,5 auf 2).
    """
    return int(Decimal(repr(float(value))).to_integral_value(rounding=ROUND_HALF_UP))


def to_m3_text(volume_mm3):
    """Volumen in mm³ (Decimal) → Text in m³ mit 6 Nachkommastellen, Punkt als Trenner."""
    return str((volume_mm3 / MM3_PER_M3).quantize(SIX_PLACES, rounding=ROUND_HALF_UP))


def _value(quantity):
    """FreeCAD-Größe (z. B. obj.Length) als float in mm."""
    return float(quantity.Value) if hasattr(quantity, "Value") else float(quantity)


def _shape(obj):
    shape = getattr(obj, "Shape", None)
    if shape is None or shape.isNull():
        return None
    return shape


def read_parts(doc):
    """Alle Bauteile aus den Gruppen lesen. Ergebnis: (Bauteile, Probleme).

    Ein Bauteil ist ein dict mit bauteil, material, q1/q2/length (mm, float), volume_mm3
    (Decimal), expected_mm3 (aus den Box-Maßen), z_min und z_max (tiefster und höchster
    Punkt über dem Boden, mm). Probleme sind deutsche Sätze; jedes führt zu `bom_mismatch`.
    """
    problems = []
    membership = {}
    for group_name, _, _ in GROUPS:
        group = doc.getObject(group_name)
        if group is None or group.TypeId != "App::DocumentObjectGroup":
            problems.append("Die Bauteilgruppe {} fehlt im Modell.".format(group_name))
            continue
        for member in group.Group:
            membership.setdefault(member.Name, []).append(group_name)

    parts = []
    for group_name, kind, material in GROUPS:
        group = doc.getObject(group_name)
        if group is None or group.TypeId != "App::DocumentObjectGroup":
            continue
        for obj in group.Group:
            if len(membership[obj.Name]) != 1:
                problems.append("{} steht in mehreren Gruppen: {}.".format(obj.Label, ", ".join(membership[obj.Name])))
                continue
            if obj.TypeId != "Part::Box":
                problems.append("{} ist kein Quader (Part::Box), sondern {}.".format(obj.Label, obj.TypeId))
                continue
            shape = _shape(obj)
            if shape is None:
                problems.append("{} hat keine Form.".format(obj.Label))
                continue
            if not shape.isValid() or len(shape.Solids) != 1:
                problems.append("{} hat keine gültige Körperform.".format(obj.Label))
                continue
            q1, q2, length = (_value(getattr(obj, edge)) for edge in EDGES[kind])
            if min(q1, q2, length) <= 0:
                problems.append("{} hat eine Länge oder einen Querschnitt von 0 mm.".format(obj.Label))
                continue
            parts.append({
                "name": obj.Name,
                "label": obj.Label,
                "bauteil": kind,
                "material": material,
                "q1": q1,
                "q2": q2,
                "length": length,
                "volume_mm3": Decimal(repr(float(shape.Volume))),
                "expected_mm3": q1 * q2 * length,
                "z_min": float(shape.BoundBox.ZMin),
                "z_max": float(shape.BoundBox.ZMax),
            })
        # AP-2.3: Die Solids des Containers müssen genau die seiner Mitglieder sein.
        group_shape = _shape(group)
        if group_shape is not None and len(group_shape.Solids) != len(group.Group):
            problems.append("Die Gruppe {} enthält {} Körper, aber {} Bauteile.".format(
                group_name, len(group_shape.Solids), len(group.Group)))

    # Kein Geometrieobjekt darf unbemerkt fehlen (Makro, _modell_lesen(); AP-2.3).
    for obj in doc.Objects:
        if obj.Name in membership or obj.TypeId == "App::DocumentObjectGroup":
            continue
        shape = _shape(obj)
        if shape is not None and shape.Volume > 0:
            problems.append("{} ({}) gehört zu keiner Bauteilgruppe.".format(obj.Label, obj.Name))
    return parts, problems


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _points_back(direction):
    """Zeigt die Richtung nach unten, bei waagerechten Teilen nach links oder vorne?"""
    x, y, z = direction
    return (z or x or y) < 0


def box_as_part(obj, kind, material):
    """Ein Bauteil des Carports im Format der freien Modelle, dazu `laenge_mm`.

    Umgerechnet aus Lage und Kanten der Box, auf ganze mm gerundet. ValueError, wenn der
    Querschnitt nicht zu den Achsen eines freien Bauteils passt.
    """
    import FreeCAD as App  # nur im FreeCAD-Prozess verfügbar

    run = EDGES[kind][2]
    turn = obj.Placement.Rotation
    # Rechenreste wie 1e-17 weglassen: Sie entscheiden sonst über Richtung und Rundung.
    axis = {edge: [0.0 if abs(v) < 1e-9 else v for v in turn.multVec(App.Vector(*unit))]
            for edge, unit in EDGE_AXES.items()}
    size = {edge: _value(getattr(obj, edge)) for edge in EDGE_AXES}
    centre = obj.Placement.multVec(App.Vector(size["Length"] / 2, size["Width"] / 2, size["Height"] / 2))
    ex = axis[run]
    if _points_back(ex):
        ex = [-v for v in ex]
    start = [round_mm(c - size[run] / 2 * e) for c, e in zip(centre, ex)]
    end = [round_mm(c + size[run] / 2 * e) for c, e in zip(centre, ex)]
    if start == end:
        raise ValueError("{} hat gerundet keine Länge.".format(obj.Label))
    _, _, ey, _ = build_parts.part_axes(start, end)
    section = [edge for edge in EDGE_AXES if edge != run]
    level = [edge for edge in section if abs(abs(_dot(axis[edge], ey)) - 1) <= PARALLEL_TOLERANCE]
    if len(level) != 1:
        raise ValueError("Der Querschnitt von {} liegt nicht waagerecht.".format(obj.Label))
    [upright] = [edge for edge in section if edge != level[0]]
    return {
        "name": obj.Label,
        "bauteil": kind,
        "material": material,
        "breite_mm": round_mm(size[level[0]]),
        "hoehe_mm": round_mm(size[upright]),
        "start": dict(zip(build_parts.AXES, start)),
        "ende": dict(zip(build_parts.AXES, end)),
        "drehung_grad": 0,
        "laenge_mm": round_mm(size[run]),
    }


def list_parts(doc):
    """`parts` für result.json, in der Reihenfolge der Bauteile im GLB."""
    parts, _ = read_parts(doc)
    return [box_as_part(doc.getObject(part["name"]), part["bauteil"], part["material"]) for part in parts]


def volume_mismatches(parts):
    """Bauteile, deren Shape.Volume nicht zu den Box-Maßen passt (Toleranz wie im Makro)."""
    wrong = []
    for part in parts:
        expected = part["expected_mm3"]
        if abs(float(part["volume_mm3"]) - expected) > max(0.01, expected * 1e-5):
            wrong.append(part["label"])
    return wrong


def group_rows(parts):
    """Gleiche Bauteile (Bauteil, Material, Querschnitt, Länge – in ganzen mm) zu Stücklistenzeilen zusammenfassen.

    Reihenfolge: wie die Gruppen, darin wie das erste Bauteil der Zeile im Modell.
    """
    rows = {}
    for part in parts:
        section = [round_mm(part["q1"]), round_mm(part["q2"])]
        length = round_mm(part["length"])
        key = (part["bauteil"], part["material"], section[0], section[1], length)
        if key not in rows:
            rows[key] = {
                "bauteil": part["bauteil"],
                "material": part["material"],
                "querschnitt_mm": section,
                "laenge_mm": length,
                "anzahl": 0,
                "volume_mm3": Decimal(0),
            }
        rows[key]["anzahl"] += 1
        rows[key]["volume_mm3"] += part["volume_mm3"]
    return [
        {
            "bauteil": row["bauteil"],
            "material": row["material"],
            "querschnitt_mm": row["querschnitt_mm"],
            "laenge_mm": row["laenge_mm"],
            "anzahl": row["anzahl"],
            "volumen_m3": to_m3_text(row["volume_mm3"]),
        }
        for row in rows.values()
    ]


def _count(parts, kind):
    return sum(1 for part in parts if part["bauteil"] == kind)


def expected_counts(params, expected_rafters):
    """Wie viele Bauteile je Art im Modell stehen müssen (Aufbau wie im Makro v2, Teil A).

    Pfosten: vorne und hinten je Achse (1 Stellplatz: 2 Achsen, 2 Stellplätze: 3).
    Querträger: vorne und hinten. Kopfbänder: je Querträger eines an jedem äußeren Pfosten,
    bei 2 Stellplätzen zwei am mittleren. Sparren: wie das Bauskript sie bauen wollte.
    Dachplatte: eine.
    """
    axes = 2 if params["stellplaetze"] == 1 else 3
    return {
        "Pfosten": 2 * axes,
        "Querträger": 2,
        "Kopfband": 2 * (2 * axes - 2),
        "Sparren": expected_rafters,
        "Dachplatte": 1,
    }


def count_problems(parts, params, expected_rafters):
    """Abweichende Anzahl bei Querträgern, Kopfbändern und Dachplatte (deutsche Sätze).

    Pfosten und Sparren haben eigene Prüfungen (pfosten_anzahl, sparren_anzahl) in make_checks.
    """
    expected = expected_counts(params, expected_rafters)
    problems = []
    for kind in ("Querträger", "Kopfband", "Dachplatte"):
        found = _count(parts, kind)
        if found != expected[kind]:
            problems.append("Im Modell stehen {} Bauteile „{}“, erwartet sind {}.".format(found, kind, expected[kind]))
    return problems


def _sheet_mm(doc, alias):
    """Berechneten Wert der Modelltabelle `Params` lesen, gerundet auf mm."""
    return round_mm(_value(doc.getObject("Params").get(alias)))


def read_kennwerte(doc, parts):
    """Kennwerte des gebauten Modells (Beispiel: result_ok_1_stellplatz.json).

    Maße aus den Formeln der Modelltabelle, Anzahlen, Unterkante Kopfband und Gesamthöhe
    (höchster Punkt aller Bauteile) aus den Bauteilen, Volumen als Summe aus Shape.Volume.
    """
    braces = [part["z_min"] for part in parts if part["bauteil"] == "Kopfband"]
    tops = [part["z_max"] for part in parts]
    wood = sum((part["volume_mm3"] for part in parts if part["material"] == WOOD), Decimal(0))
    total = sum((part["volume_mm3"] for part in parts), Decimal(0))
    return {
        "aussenbreite_pfosten_mm": _sheet_mm(doc, "aussenbreite_pfosten"),
        "aussentiefe_pfosten_mm": _sheet_mm(doc, "aussentiefe_pfosten"),
        "dachbreite_mm": _sheet_mm(doc, "dachbreite"),
        "dachtiefe_nenn_mm": _sheet_mm(doc, "dachtiefe_nenn"),
        "lichte_breite_pro_platz_mm": _sheet_mm(doc, "lichte_breite_pro_platz"),
        "hoehe_hinterer_pfosten_mm": _sheet_mm(doc, "hoehe_hinterer_pfosten"),
        "gesamthoehe_mm": round_mm(max(tops)) if tops else None,
        "anzahl_pfosten": _count(parts, "Pfosten"),
        "anzahl_sparren": _count(parts, "Sparren"),
        "unterkante_kopfband_mm": round_mm(min(braces)) if braces else None,
        "volumen_holz_m3": to_m3_text(wood),
        "volumen_gesamt_m3": to_m3_text(total),
    }


def _check(check_id, ok, meldung):
    return {"id": check_id, "ok": ok, "meldung": meldung}


def make_checks(params, kennwerte, expected_rafters, problems, wrong_volumes):
    """Prüfungen am Modell (Beispiel: result_ok_1_stellplatz.json) und die daraus folgenden Fehler.

    Ergebnis: (checks, errors). Abweichende Bauteilanzahl, falsches Volumen und nicht erfasste
    Objekte sind laut Vertrag `bom_mismatch`; der Kopfband-Hinweis ist nur ein Hinweis.
    """
    checks = []
    errors = []

    spaces = params["stellplaetze"]
    spaces_text = "1 Stellplatz" if spaces == 1 else "{} Stellplätze".format(spaces)
    expected_posts = expected_counts(params, expected_rafters)["Pfosten"]
    posts = kennwerte["anzahl_pfosten"]
    if posts == expected_posts:
        checks.append(_check("pfosten_anzahl", True, "{} Pfosten für {}.".format(posts, spaces_text)))
    else:
        meldung = "Im Modell stehen {} Pfosten, für {} sind {} nötig.".format(posts, spaces_text, expected_posts)
        checks.append(_check("pfosten_anzahl", False, meldung))
        errors.append({"code": "bom_mismatch", "meldung": meldung})

    rafters = kennwerte["anzahl_sparren"]
    spacing = params["sparren_abstand_max"]
    if rafters == expected_rafters:
        checks.append(_check("sparren_anzahl", True, "{} Sparren bei {} mm Dachbreite und höchstens {} mm Abstand.".format(
            rafters, kennwerte["dachbreite_mm"], spacing)))
    else:
        meldung = "Im Modell liegen {} Sparren, bei {} mm Dachbreite und höchstens {} mm Abstand sind {} nötig.".format(
            rafters, kennwerte["dachbreite_mm"], spacing, expected_rafters)
        checks.append(_check("sparren_anzahl", False, meldung))
        errors.append({"code": "bom_mismatch", "meldung": meldung})

    if not wrong_volumes:
        checks.append(_check("volumen_passt", True, "CAD-Volumen aller Bauteile passt zu den Bauteilmaßen."))
    else:
        meldung = "CAD-Volumen passt nicht zu den Bauteilmaßen bei: {}.".format(", ".join(wrong_volumes))
        checks.append(_check("volumen_passt", False, meldung))
        errors.append({"code": "bom_mismatch", "meldung": meldung})

    if not problems:
        checks.append(_check("alle_bauteile_erfasst", True, "Alle Geometrieobjekte stehen in der Stückliste."))
    else:
        checks.append(_check("alle_bauteile_erfasst", False, " ".join(problems)))
        errors.extend({"code": "bom_mismatch", "meldung": problem} for problem in problems)

    # Hinweis zu offenem Punkt 2: kein Fehler, nur ok: false.
    clear_height = params["lichte_hoehe"]
    lowest = kennwerte["unterkante_kopfband_mm"]
    if lowest is not None and lowest < clear_height:
        checks.append(_check("kopfband_unter_lichter_hoehe", False,
                             "Die Kopfbänder reichen an den Pfosten bis {} mm herab, also {} mm unter die lichte "
                             "Höhe von {} mm.".format(lowest, clear_height - lowest, clear_height)))
    else:
        checks.append(_check("kopfband_unter_lichter_hoehe", True,
                             "Die Kopfbänder reichen nicht unter die lichte Höhe von {} mm.".format(clear_height)))
    return checks, errors


def read_bom(doc, params, expected_rafters):
    """Stückliste, Kennwerte, Prüfungen und Fehler aus dem gebauten Modell.

    `expected_rafters` ist die Anzahl, die das Bauskript bauen wollte (build_carport.rafter_count);
    gezählt wird im Modell. Ergebnis: (bom, kennwerte, checks, errors).
    """
    parts, problems = read_parts(doc)
    problems += count_problems(parts, params, expected_rafters)
    wrong_volumes = volume_mismatches(parts)
    rows = group_rows(parts)
    kennwerte = read_kennwerte(doc, parts)
    checks, errors = make_checks(params, kennwerte, expected_rafters, problems, wrong_volumes)
    return rows, kennwerte, checks, errors
