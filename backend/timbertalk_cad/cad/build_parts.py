"""Bauskript für freie Modelle: Bauteilliste aus job.json → FreeCAD-Modell.

Jedes Bauteil ist ein gerader Quader mit Querschnitt, Start- und Endpunkt auf der Mittelachse.
Die Bauteilliste stammt von einer KI. Texte daraus werden nur als Beschriftung und Eigenschaft
gespeichert, nie als Objektname, Pfad oder Formel benutzt.

part_problems() ist die einzige Prüfung der Bauteilliste: Das Backend prüft damit die Antwort
der KI, run_parts_job.py den Auftrag. Nur build_model() braucht FreeCAD.
"""

import math
import unicodedata

DOC_NAME = "TimberTalk_Modell"
FCSTD_NAME = "modell.FCStd"

# Technische Grenzen, keine Bauregeln.
MAX_PARTS = 200
MAX_TEXT = 40
MAX_SECTION_MM = 30000  # auch die Dachplatte eines Carports ist ein Bauteil, ihre Breite der Querschnitt
MAX_COORDINATE_MM = 30000
MAX_ROLL_DEG = 180

TEXT_FIELDS = ("name", "bauteil", "material")
SECTION_FIELDS = ("breite_mm", "hoehe_mm")
POINT_FIELDS = ("start", "ende")
AXES = ("x", "y", "z")
PART_FIELDS = TEXT_FIELDS + SECTION_FIELDS + POINT_FIELDS + ("drehung_grad",)


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def has_control_characters(text, allowed=""):
    """Steuer- und Formatzeichen, Zeilentrenner und halbe Unicode-Paare (nicht speicherbar)."""
    return any(unicodedata.category(char) in ("Cc", "Cf", "Cs", "Zl", "Zp") for char in text if char not in allowed)


def _field_problems(value, fields, where):
    """Fehlende und unbekannte Felder eines JSON-Objekts."""
    if not isinstance(value, dict):
        return ["{} muss ein JSON-Objekt sein.".format(where)]
    problems = []
    missing = [field for field in fields if field not in value]
    if missing:
        problems.append("{}: Es fehlt {}.".format(where, ", ".join(missing)))
    if any(field not in fields for field in value):
        problems.append("{}: Erlaubt sind nur die Felder {}.".format(where, ", ".join(fields)))
    return problems


def _range_problem(value, low, high, where):
    if _is_int(value) and low <= value <= high:
        return []
    return ["{} muss eine ganze Zahl von {} bis {} sein.".format(where, low, high)]


def _part_problems(part, where):
    problems = _field_problems(part, PART_FIELDS, where)
    if not isinstance(part, dict):
        return problems
    for field in TEXT_FIELDS:
        if field not in part:
            continue
        text = part[field]
        if not isinstance(text, str) or not text.strip() or len(text) > MAX_TEXT or has_control_characters(text):
            problems.append("{}: {} muss ein Text mit 1 bis {} Zeichen ohne Steuerzeichen sein.".format(where, field, MAX_TEXT))
    for field in SECTION_FIELDS:
        if field in part:
            problems += _range_problem(part[field], 1, MAX_SECTION_MM, "{}: {}".format(where, field))
    if "drehung_grad" in part:
        problems += _range_problem(part["drehung_grad"], -MAX_ROLL_DEG, MAX_ROLL_DEG, "{}: drehung_grad".format(where))
    for field in POINT_FIELDS:
        if field not in part:
            continue
        problems += _field_problems(part[field], AXES, "{}: {}".format(where, field))
        if isinstance(part[field], dict):
            for axis in AXES:
                if axis in part[field]:
                    problems += _range_problem(part[field][axis], -MAX_COORDINATE_MM, MAX_COORDINATE_MM,
                                               "{}: {}.{}".format(where, field, axis))
    if not problems and part["start"] == part["ende"]:
        problems.append("{}: start und ende sind gleich, das Bauteil hat keine Länge.".format(where))
    return problems


def part_problems(parts):
    """Alle Verstöße einer Bauteilliste als deutsche Sätze. Leere Liste = in Ordnung."""
    if not isinstance(parts, list):
        return ["teile muss eine Liste sein."]
    if len(parts) > MAX_PARTS:
        return ["Es sind {} Teile, erlaubt sind höchstens {}.".format(len(parts), MAX_PARTS)]
    problems = []
    seen = set()
    for number, part in enumerate(parts, start=1):
        problems += _part_problems(part, "Teil {}".format(number))
        name = part.get("name") if isinstance(part, dict) else None
        if isinstance(name, str):
            if name.strip() in seen:
                problems.append("Teil {}: Der name kommt mehrfach vor. Jeder name muss eindeutig sein.".format(number))
            seen.add(name.strip())
    return problems


def part_axes(start, end, roll_deg=0):
    """Länge, Richtung, Breitenachse und Höhenachse eines Bauteils (mm)."""
    delta = [e - s for s, e in zip(start, end)]
    length = math.sqrt(sum(d * d for d in delta))
    ex = [d / length for d in delta]
    if math.hypot(ex[0], ex[1]) < 1e-9:  # senkrecht: Breite entlang X
        ey = [1.0, 0.0, 0.0]
    else:  # sonst liegt die Breite waagerecht, quer zur Richtung
        norm = math.hypot(ex[0], ex[1])
        ey = [-ex[1] / norm, ex[0] / norm, 0.0]
    ez = [ex[1] * ey[2] - ex[2] * ey[1], ex[2] * ey[0] - ex[0] * ey[2], ex[0] * ey[1] - ex[1] * ey[0]]
    c, s = math.cos(math.radians(roll_deg)), math.sin(math.radians(roll_deg))
    ey, ez = [c * a + s * b for a, b in zip(ey, ez)], [c * b - s * a for a, b in zip(ey, ez)]
    return length, ex, ey, ez


def part_corner(start, width, height, ey, ez):
    """Ecke der Box: Der Startpunkt liegt in der Mitte des Querschnitts."""
    return [s - width / 2 * y - height / 2 * z for s, y, z in zip(start, ey, ez)]


def build_model(parts):
    """Neues FreeCAD-Dokument mit allen Bauteilen. Vorher part_problems() prüfen."""
    import FreeCAD as App

    doc = App.newDocument(DOC_NAME)
    members = {}
    for number, part in enumerate(parts, start=1):
        start, end = ([part[field][axis] for axis in AXES] for field in POINT_FIELDS)
        length, ex, ey, ez = part_axes(start, end, part["drehung_grad"])
        obj = doc.addObject("Part::Box", "Bauteil{:03d}".format(number))
        obj.Label = part["name"]
        obj.Length, obj.Width, obj.Height = length, part["breite_mm"], part["hoehe_mm"]
        corner = part_corner(start, part["breite_mm"], part["hoehe_mm"], ey, ez)
        obj.Placement = App.Placement(
            App.Vector(*corner), App.Rotation(App.Vector(*ex), App.Vector(*ey), App.Vector(*ez), "XYZ"))
        obj.addProperty("App::PropertyString", "Material", "TimberTalk", "Material des Bauteils")
        obj.Material = part["material"]
        # Der Name für result.json. Das Label ist nur Anzeige, FreeCAD ändert doppelte.
        obj.addProperty("App::PropertyString", "Bauteilname", "TimberTalk", "Name aus der Bauteilliste")
        obj.Bauteilname = part["name"]
        members.setdefault(part["bauteil"], []).append(obj)

    for number, (kind, objects) in enumerate(members.items(), start=1):
        group = doc.addObject("App::DocumentObjectGroup", "Gruppe{:02d}".format(number))
        group.Label = kind
        # FreeCAD ändert ein Label, das es schon gibt (Bauteil „Sparren“ in der Gruppe „Sparren“
        # → „Sparren001“). Gelesen wird die Bauteilart deshalb aus dieser Eigenschaft.
        group.addProperty("App::PropertyString", "Bauteilart", "TimberTalk", "Bauteilart in der Stückliste")
        group.Bauteilart = kind
        group.addObjects(objects)
    doc.recompute()

    broken = [obj.Label for obj in doc.Objects if not obj.isValid()]
    if broken:
        raise RuntimeError("Das Modell lässt sich nicht berechnen. Betroffen: " + ", ".join(broken))
    return doc
