"""Bauskript: Parameter aus job.json → FreeCAD-Modell des Carports, ohne Oberfläche.

Übernommen aus Teil A des Makros v2 (TimberTalk_Gesamt_Carport_Stueckliste_v2.FCMacro).
Geometrie, Formeln und Objektnamen sind unverändert. Geändert (docs/schnittstellen.md, Abschnitt 5):
- Jeder Bau beginnt in einem NEUEN Dokument; gespeichert wird nur mit saveAs nach out_dir.
  Die Vorlage wird nie geöffnet, also auch nie überschrieben (Hinweis 4).
- `lichte_breite` und `dachwinkel` stehen als Wert in der Tabelle; die Bedienhilfen
  breite_eins/zwei und winkel_eins/zwei entfallen (Hinweis 1).
- Die Prüfung nimmt `lichte_breite` statt B3/B4 (Hinweis 2), läuft VOR dem Bau
  und liefert deutsche Meldungen mit Code `params_invalid` statt ValueError.
- Kein Gui, kein ViewObject (Farben), keine Dialoge (Hinweis 3).
- Tabellenformeln verwenden Aliase statt Zellnummern (=lichte_breite + 2 * pfosten),
  damit sie nicht vom Zeilenaufbau abhängen.

Nur build_model(), save_model() und close_model() brauchen FreeCAD. Sie importieren es
selbst; die übrigen Funktionen laufen auch in CI ohne FreeCAD.

Objektnamen (PfostenVorneLinks, Sparren01, ...) und Gruppen (PfostenGruppe, ...) bleiben
wie im Makro, weil die Stückliste (read_bom.py) die Bauteile über sie findet.
"""

from pathlib import Path

DOC_NAME = "TimberTalk_Carport"
FCSTD_NAME = "carport.FCStd"

# Eingaben aus job.json: (Alias, Beschriftung in der Tabelle, Einheit in FreeCAD).
INPUT_ROWS = (
    ("stellplaetze", "Stellplätze (1 oder 2)", ""),
    ("lichte_breite", "Lichte Gesamtbreite zwischen den Außenpfosten", "mm"),
    ("dachwinkel", "Dachwinkel", "deg"),
    ("lichte_tiefe", "Lichte Tiefe", "mm"),
    ("lichte_hoehe", "Lichte Höhe bis Unterseite vorderer Querträger", "mm"),
    ("pfosten", "Pfostenquerschnitt (quadratisch)", "mm"),
    ("traeger_hoehe", "Querträger: Höhe", "mm"),
    ("traeger_tiefe", "Querträger: Tiefe", "mm"),
    ("dach_ueberstand", "Dachüberstand ab äußerer Pfostenkante", "mm"),
    ("dach_dicke", "Dachplatte: Dicke", "mm"),
    ("sparren_breite", "Sparren: Breite", "mm"),
    ("sparren_hoehe", "Sparren: Höhe", "mm"),
    ("sparren_abstand_max", "Maximaler Sparrenabstand", "mm"),
    ("kopfband_ausladung", "Kopfband: Ausladung", "mm"),
    ("kopfband_breite", "Kopfband: Breite", "mm"),
    ("kopfband_staerke", "Kopfband: Stärke", "mm"),
)

# Berechnete Werte (Makro B22–B27), Formeln mit Aliasen statt Zellnummern.
FORMULA_ROWS = (
    ("aussenbreite_pfosten", "Äußere Pfostenbreite", "=lichte_breite + 2 * pfosten"),
    ("aussentiefe_pfosten", "Äußere Pfostentiefe", "=lichte_tiefe + 2 * pfosten"),
    ("dachbreite", "Dachbreite", "=aussenbreite_pfosten + 2 * dach_ueberstand"),
    ("dachtiefe_nenn", "Nominale Dachtiefe", "=aussentiefe_pfosten + 2 * dach_ueberstand"),
    ("lichte_breite_pro_platz", "Lichte Breite pro Stellplatz",
     "=stellplaetze == 2 ? (lichte_breite - pfosten) / 2 : lichte_breite"),
    ("hoehe_hinterer_pfosten", "Höhe hinterer Pfosten",
     "=lichte_hoehe + (lichte_tiefe + pfosten) * tan(dachwinkel)"),
)

# Längen, die größer als 0 sein müssen (der Dachüberstand darf 0 sein).
POSITIVE_LENGTHS = tuple(
    alias for alias, _, unit in INPUT_ROWS if unit == "mm" and alias != "dach_ueberstand"
)


def _error(meldung):
    return {"code": "params_invalid", "meldung": meldung}


def check_values(params):
    """Fehlerliste (`params_invalid`), wenn die Werte nicht zum Modell passen.

    Gleiche Regeln wie das Makro (ausfuehren(), Zeilen 180–195), aber mit lichte_breite
    statt B3/B4 und mit allen Fehlern statt nur dem ersten. Erwartet geprüfte Typen
    (run_job.check_params).
    """
    errors = []
    labels = {alias: label for alias, label, _ in INPUT_ROWS}

    spaces = params["stellplaetze"]
    if spaces not in (1, 2):
        errors.append(_error("{} Stellplätze wurden eingegeben. Wählen Sie 1 oder 2 Stellplätze, um den Carport zu erzeugen.".format(spaces)))

    for alias in POSITIVE_LENGTHS:
        if params[alias] <= 0:
            errors.append(_error("{}: {} mm sind eingegeben. Geben Sie mindestens 1 mm ein.".format(labels[alias], params[alias])))
    if params["dach_ueberstand"] < 0:
        errors.append(_error("Dachüberstand: {} mm sind eingegeben. Geben Sie 0 mm für ein Dach ohne Überstand oder einen positiven Wert ein.".format(params["dach_ueberstand"])))

    angle = params["dachwinkel"]
    if not 0 <= angle <= 89.9:
        errors.append(_error("Wählen Sie für die Dachneigung einen Wert von 0° bis 89,9°. Bei 0° ist das Dach waagerecht."))

    post = params["pfosten"]
    if post > 0:
        for alias, word in (("lichte_breite", "Breite"), ("lichte_tiefe", "Tiefe")):
            if params[alias] <= 2 * post:
                errors.append(_error(
                    "Die lichte {} von {} mm ist für {} mm breite Pfosten zu klein. "
                    "Erhöhen Sie die lichte {} auf mindestens {} mm oder wählen Sie schmalere Pfosten.".format(word, params[alias], post, word, 2 * post + 1)
                ))
    return errors


def rafter_count(params):
    """Wie viele Sparren gebaut werden (Makro, Zeile 199), mit ganzen Zahlen gerechnet.

    Das ist eine EINGABE für den Bau. Die Stückliste zählt die Sparren später im Modell.
    """
    roof_width = params["lichte_breite"] + 2 * params["pfosten"] + 2 * params["dach_ueberstand"]
    span = roof_width - params["sparren_breite"]
    ceil_div = -(-span // params["sparren_abstand_max"])  # Aufrunden ohne float
    return max(2, ceil_div + 1)


def _cell_value(value, unit):
    """Wert für eine Tabellenzelle, z. B. '3200 mm', '5 deg' oder '1'."""
    return "{} {}".format(value, unit) if unit else str(value)


def build_model(params):
    """Neues FreeCAD-Dokument mit Parametertabelle und allen Bauteilen. Gibt das Dokument zurück.

    Vorher check_values() aufrufen. Wirft RuntimeError, wenn die Neuberechnung scheitert.
    """
    import FreeCAD as App

    doc = App.newDocument(DOC_NAME)
    sheet = doc.addObject("Spreadsheet::Sheet", "Params")
    sheet.Label = "Parameter"
    sheet.set("A1", "Parameter")
    sheet.set("B1", "Wert")
    rows = [(alias, label, _cell_value(params[alias], unit)) for alias, label, unit in INPUT_ROWS]
    rows += list(FORMULA_ROWS)
    for number, (alias, label, content) in enumerate(rows, start=2):
        sheet.set("A{}".format(number), label)
        sheet.set("B{}".format(number), content)
        sheet.setAlias("B{}".format(number), alias)
    doc.recompute()

    spaces = params["stellplaetze"]
    _add_parts(doc, spaces, rafter_count(params))
    doc.recompute()

    broken = [obj.Name for obj in doc.Objects if not obj.isValid()]
    if broken:
        raise RuntimeError("Das Modell lässt sich nicht neu berechnen. Betroffen: " + ", ".join(broken))
    return doc


def _add_parts(doc, spaces, rafters):
    """Gruppen und Quader wie im Makro (Teil A, Zeilen 210–360). Maße bleiben Formeln auf `Params`."""
    post_group = doc.addObject("App::DocumentObjectGroup", "PfostenGruppe")
    post_group.Label = "01 Pfosten"
    beam_group = doc.addObject("App::DocumentObjectGroup", "TraegerGruppe")
    beam_group.Label = "02 Querträger"
    brace_group = doc.addObject("App::DocumentObjectGroup", "KopfbandGruppe")
    brace_group.Label = "03 Kopfbänder"
    rafter_group = doc.addObject("App::DocumentObjectGroup", "SparrenGruppe")
    rafter_group.Label = "04 Sparren"
    roof_group = doc.addObject("App::DocumentObjectGroup", "DachGruppe")
    roof_group.Label = "05 Dach"

    def add_box(name, label, group, x, y, z, length, width, height, axis="0; 0; 1", angle="0 deg"):
        """Quader, dessen Maße und Lage über Formeln an die Tabelle gebunden sind."""
        obj = doc.addObject("Part::Box", name)
        obj.Label = label
        obj.setExpression("Length", length)
        obj.setExpression("Width", width)
        obj.setExpression("Height", height)
        obj.setExpression(
            "Placement",
            "placement(vector({}; {}; {}); rotation(vector({}); {}))".format(x, y, z, axis, angle),
        )
        group.addObject(obj)
        return obj

    # X = Breite; Y = Tiefe (Dach steigt nach hinten); Z = Höhe.
    # Äußere linke Pfostenkante x = 0, rechte x = lichte_breite + pfosten.
    x_left = "0 mm"
    x_right = "Params.lichte_breite + Params.pfosten"
    x_middle = "(Params.lichte_breite + Params.pfosten) / 2"

    # Vordere Pfosten y = 0..P; hintere Pfosten y = P+T..2P+T.
    y_front = "0 mm"
    y_back = "Params.lichte_tiefe + Params.pfosten"

    # Unterseite der Querträger auf der Pfosten-Oberkante.
    z_front = "Params.lichte_hoehe"
    z_back = "Params.lichte_hoehe + (Params.lichte_tiefe + Params.pfosten) * tan(Params.dachwinkel)"

    # Querträger über den Pfostenachsen zentriert.
    beam_y_front = "(Params.pfosten - Params.traeger_tiefe) / 2"
    beam_y_back = "Params.lichte_tiefe + Params.pfosten + (Params.pfosten - Params.traeger_tiefe) / 2"

    positions = [("Links", x_left)]
    if spaces == 2:
        positions.append(("Mitte", x_middle))
    positions.append(("Rechts", x_right))

    for side, x in positions:
        add_box("PfostenVorne" + side, "Pfosten vorne " + side, post_group, x, y_front, "0 mm",
                "Params.pfosten", "Params.pfosten", z_front)
        add_box("PfostenHinten" + side, "Pfosten hinten " + side, post_group, x, y_back, "0 mm",
                "Params.pfosten", "Params.pfosten", z_back)

    for side, beam_y, z in (("Vorne", beam_y_front, z_front), ("Hinten", beam_y_back, z_back)):
        add_box("Traeger" + side, "Querträger " + side.lower(), beam_group, "0 mm", beam_y, z,
                "Params.lichte_breite + 2 * Params.pfosten", "Params.traeger_tiefe", "Params.traeger_hoehe")

    def add_brace(name, label, post_x, beam_y, z, direction):
        """Schematisches 45°-Kopfband in der X/Z-Ebene."""
        angle = "-45 deg" if direction == "plus" else "-135 deg"
        x = "({}) + Params.pfosten / 2".format(post_x)
        bottom = "({}) - Params.kopfband_ausladung".format(z)
        if direction == "minus":
            # Gespiegelte Box: lokale Z-Kante kehrt relativ zur Spiegelung um.
            # Ursprung um die Projektion der Stärke nach rechts und oben versetzen.
            x += " + Params.kopfband_staerke / sqrt(2)"
            bottom += " + Params.kopfband_staerke / sqrt(2)"
        add_box(
            name, label, brace_group,
            x,
            "({}) + (Params.traeger_tiefe - Params.kopfband_breite) / 2".format(beam_y),
            bottom,
            "Params.kopfband_ausladung * sqrt(2)", "Params.kopfband_breite", "Params.kopfband_staerke",
            axis="0; 1; 0", angle=angle,
        )

    for side, beam_y, z in (("Vorne", beam_y_front, z_front), ("Hinten", beam_y_back, z_back)):
        add_brace("Kopfband" + side + "Links", "Kopfband " + side + " links", x_left, beam_y, z, "plus")
        if spaces == 2:
            add_brace("Kopfband" + side + "MitteLinks", "Kopfband " + side + " Mitte links", x_middle, beam_y, z, "minus")
            add_brace("Kopfband" + side + "MitteRechts", "Kopfband " + side + " Mitte rechts", x_middle, beam_y, z, "plus")
        add_brace("Kopfband" + side + "Rechts", "Kopfband " + side + " rechts", x_right, beam_y, z, "minus")

    # Sparren liegen mit der Unterkante auf beiden Querträgern; Drehung um X ergibt die Neigung.
    rafter_y = "-Params.dach_ueberstand + Params.sparren_hoehe * sin(Params.dachwinkel)"
    rafter_z = (
        "Params.lichte_hoehe + Params.traeger_hoehe + "
        "({} - Params.pfosten / 2) * tan(Params.dachwinkel)".format(rafter_y)
    )
    rafter_length = (
        "(Params.lichte_tiefe + 2 * Params.pfosten + 2 * Params.dach_ueberstand) / cos(Params.dachwinkel)"
    )
    roof_width = "Params.lichte_breite + 2 * Params.pfosten + 2 * Params.dach_ueberstand"

    for index in range(rafters):
        share = float(index) / (rafters - 1)
        x = "-Params.dach_ueberstand + ({:.12g}) * ({} - Params.sparren_breite)".format(share, roof_width)
        add_box("Sparren{:02d}".format(index + 1), "Sparren {:02d}".format(index + 1), rafter_group,
                x, rafter_y, rafter_z, "Params.sparren_breite", rafter_length, "Params.sparren_hoehe",
                axis="1; 0; 0", angle="Params.dachwinkel")

    # Die Dachplatte liegt auf der Oberseite der Sparren.
    roof_z = "({}) + Params.sparren_hoehe * cos(Params.dachwinkel)".format(rafter_z)
    add_box("Dachplatte", "Dachplatte (Pultdach)", roof_group,
            "-Params.dach_ueberstand", "-Params.dach_ueberstand", roof_z,
            roof_width, rafter_length, "Params.dach_dicke",
            axis="1; 0; 0", angle="Params.dachwinkel")


def save_model(doc, out_dir):
    """Modell als carport.FCStd nach out_dir speichern (nur saveAs). Gibt den Dateinamen zurück."""
    target = Path(out_dir) / FCSTD_NAME
    doc.saveAs(str(target))
    if not target.is_file():
        raise OSError("{} wurde nicht geschrieben.".format(target))
    return FCSTD_NAME


def close_model(doc):
    """Dokument schließen, damit freecadcmd nichts im Speicher behält."""
    import FreeCAD as App

    App.closeDocument(doc.Name)
