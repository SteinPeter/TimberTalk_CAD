"""Tests für read_bom.py ohne FreeCAD: nachgebaute Modellobjekte mit den Maßen von 1 Stellplatz / 5°.

Die Maße der Nachbauten folgen dem Rechenweg in docs/schnittstellen.md, Abschnitt 2. Ob das
echte Modell diese Maße hat, prüft test_run_job_freecad.py mit FreeCAD.
"""

import copy
import json
import math
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from timbertalk_cad.cad import read_bom

EXAMPLES = Path(__file__).resolve().parents[3] / "docs" / "schnittstellen" / "beispiele"
EXAMPLE = json.loads((EXAMPLES / "result_ok_1_stellplatz.json").read_text(encoding="utf-8"))
PARAMS = json.loads((EXAMPLES / "job_1_stellplatz_5grad.json").read_text(encoding="utf-8"))["params"]

TAN5 = math.tan(math.radians(5))
REAR_POST = 2500 + (5000 + 140) * TAN5  # 2949,69…
RAFTER = (5000 + 2 * 140 + 2 * 250) / math.cos(math.radians(5))  # 5802,08…
BRACE = 550 * math.sqrt(2)  # 777,82…


def quantity(value):
    return SimpleNamespace(Value=value)


def shape(volume, z_min=0.0, solids=1, valid=True):
    return SimpleNamespace(
        Volume=volume,
        Solids=[object()] * solids,
        BoundBox=SimpleNamespace(ZMin=z_min),
        isNull=lambda: False,
        isValid=lambda: valid,
    )


def box(name, length, width, height, z_min=0.0, volume=None):
    """Nachgebauter Part::Box mit Shape.Volume = Länge × Breite × Höhe (wenn nicht anders angegeben)."""
    return SimpleNamespace(
        Name=name, Label=name, TypeId="Part::Box",
        Length=quantity(length), Width=quantity(width), Height=quantity(height),
        Shape=shape(length * width * height if volume is None else volume, z_min),
    )


def group(name, members):
    return SimpleNamespace(Name=name, Label=name, TypeId="App::DocumentObjectGroup", Group=list(members))


def sheet():
    values = {
        "aussenbreite_pfosten": 3480.0, "aussentiefe_pfosten": 5280.0, "dachbreite": 3980.0,
        "dachtiefe_nenn": 5780.0, "lichte_breite_pro_platz": 3200.0, "hoehe_hinterer_pfosten": REAR_POST,
    }
    return SimpleNamespace(Name="Params", Label="Parameter", TypeId="Spreadsheet::Sheet",
                           get=lambda alias: quantity(values[alias]))


def make_doc(extra_objects=(), **group_overrides):
    """Modell wie build_carport.py es für job_1 baut: Gruppen, Quader, Tabelle `Params`."""
    groups = {
        "PfostenGruppe": [box("PfostenVorneLinks", 140, 140, 2500), box("PfostenHintenLinks", 140, 140, REAR_POST),
                          box("PfostenVorneRechts", 140, 140, 2500), box("PfostenHintenRechts", 140, 140, REAR_POST)],
        "TraegerGruppe": [box("TraegerVorne", 3480, 140, 220), box("TraegerHinten", 3480, 140, 220)],
        "KopfbandGruppe": [box("Kopfband{}".format(i), BRACE, 100, 100, z_min=1950.0) for i in range(4)],
        "SparrenGruppe": [box("Sparren{:02d}".format(i + 1), 80, RAFTER, 160) for i in range(7)],
        "DachGruppe": [box("Dachplatte", 3980, RAFTER, 70)],
    }
    groups.update(group_overrides)
    objects = [sheet()]
    for name, members in groups.items():
        objects.append(group(name, members))
        objects.extend(members)
    objects.extend(extra_objects)
    by_name = {obj.Name: obj for obj in objects}
    return SimpleNamespace(Objects=objects, getObject=by_name.get)


def bom_codes(errors):
    return [error["code"] for error in errors]


# --- Rundung und Format -------------------------------------------------------


@pytest.mark.parametrize("value, expected", [
    (2949.6917, 2950), (777.817, 778), (5802.08, 5802), (2949.5, 2950), (2.5, 3), (0.49, 0), (3480.0, 3480),
])
def test_round_mm_half_up(value, expected):
    assert read_bom.round_mm(value) == expected


def test_volume_text_has_six_places():
    assert read_bom.to_m3_text(Decimal(214368000)) == "0.214368"
    assert read_bom.to_m3_text(Decimal(98000000)) == "0.098000"
    assert read_bom.to_m3_text(Decimal("0.4")) == "0.000000"


# --- Stückliste wie im Beispiel ---------------------------------------------------


def test_bom_matches_example():
    rows, _, _, errors = read_bom.read_bom(make_doc(), PARAMS, 7)

    assert errors == []
    assert rows == EXAMPLE["bom"]


def test_rows_have_contract_types():
    rows, _, _, _ = read_bom.read_bom(make_doc(), PARAMS, 7)

    for row in rows:
        assert list(row) == ["bauteil", "material", "querschnitt_mm", "laenge_mm", "anzahl", "volumen_m3"]
        assert all(type(value) is int for value in row["querschnitt_mm"])
        assert type(row["laenge_mm"]) is int and type(row["anzahl"]) is int
        assert isinstance(row["volumen_m3"], str)


def test_beam_is_written_with_umlaut():
    rows, _, _, _ = read_bom.read_bom(make_doc(), PARAMS, 7)

    assert "Querträger" in [row["bauteil"] for row in rows]


def test_kennwerte_match_example():
    _, kennwerte, _, _ = read_bom.read_bom(make_doc(), PARAMS, 7)

    assert kennwerte == EXAMPLE["kennwerte"]


def test_checks_match_example():
    _, _, checks, _ = read_bom.read_bom(make_doc(), PARAMS, 7)

    assert checks == EXAMPLE["checks"]


def test_wider_beam_changes_rows():
    # Andere Länge → eigene Zeile, nicht mit der alten zusammengefasst.
    doc = make_doc(TraegerGruppe=[box("TraegerVorne", 4480, 140, 220), box("TraegerHinten", 3480, 140, 220)])

    rows, _, _, _ = read_bom.read_bom(doc, PARAMS, 7)

    beams = [(row["laenge_mm"], row["anzahl"]) for row in rows if row["bauteil"] == "Querträger"]
    assert beams == [(4480, 1), (3480, 1)]


# --- bom_mismatch ---------------------------------------------------------------


def test_object_outside_groups_is_mismatch():
    doc = make_doc(extra_objects=[box("Restklotz", 100, 100, 100)])

    _, _, checks, errors = read_bom.read_bom(doc, PARAMS, 7)

    assert bom_codes(errors) == ["bom_mismatch"]
    assert "Restklotz" in errors[0]["meldung"]
    assert {c["id"]: c["ok"] for c in checks}["alle_bauteile_erfasst"] is False


def test_object_in_two_groups_is_mismatch():
    twice = box("Sparren07", 80, RAFTER, 160)
    doc = make_doc(
        SparrenGruppe=[box("Sparren{:02d}".format(i + 1), 80, RAFTER, 160) for i in range(6)] + [twice],
        DachGruppe=[box("Dachplatte", 3980, RAFTER, 70), twice],
    )

    _, _, _, errors = read_bom.read_bom(doc, PARAMS, 7)

    assert "bom_mismatch" in bom_codes(errors)
    assert any("mehreren Gruppen" in e["meldung"] for e in errors)


def test_non_box_is_mismatch():
    cylinder = box("Rundholz", 100, 100, 100)
    cylinder.TypeId = "Part::Cylinder"
    doc = make_doc(DachGruppe=[box("Dachplatte", 3980, RAFTER, 70), cylinder])

    _, _, _, errors = read_bom.read_bom(doc, PARAMS, 7)

    assert any("kein Quader" in e["meldung"] for e in errors)


def test_missing_group_is_mismatch():
    doc = make_doc()
    doc.Objects = [obj for obj in doc.Objects if obj.Name != "DachGruppe"]
    by_name = {obj.Name: obj for obj in doc.Objects}
    doc.getObject = by_name.get

    _, _, _, errors = read_bom.read_bom(doc, PARAMS, 7)

    assert any("DachGruppe fehlt" in e["meldung"] for e in errors)


def test_wrong_volume_is_mismatch():
    # Shape.Volume weicht von Länge × Breite × Höhe ab (z. B. ein kaputter Körper).
    posts = [box("PfostenVorneLinks", 140, 140, 2500, volume=1.0)] + [
        box(n, 140, 140, h) for n, h in (("PfostenHintenLinks", REAR_POST), ("PfostenVorneRechts", 2500),
                                         ("PfostenHintenRechts", REAR_POST))
    ]

    _, _, checks, errors = read_bom.read_bom(make_doc(PfostenGruppe=posts), PARAMS, 7)

    assert bom_codes(errors) == ["bom_mismatch"]
    assert {c["id"]: c["ok"] for c in checks}["volumen_passt"] is False


def test_wrong_rafter_count_is_mismatch():
    _, _, checks, errors = read_bom.read_bom(make_doc(), PARAMS, 9)

    assert bom_codes(errors) == ["bom_mismatch"]
    assert {c["id"]: c["ok"] for c in checks}["sparren_anzahl"] is False


def test_wrong_post_count_is_mismatch():
    params = dict(PARAMS, stellplaetze=2)

    _, _, checks, errors = read_bom.read_bom(make_doc(), params, 7)

    assert "bom_mismatch" in bom_codes(errors)
    assert {c["id"]: c["ok"] for c in checks}["pfosten_anzahl"] is False


def test_brace_hint_is_no_error():
    # Offener Punkt 2: nur Hinweis (ok: false), kein Fehler.
    _, _, checks, errors = read_bom.read_bom(make_doc(), PARAMS, 7)

    assert errors == []
    assert {c["id"]: c["ok"] for c in checks}["kopfband_unter_lichter_hoehe"] is False


def test_brace_above_clear_height_is_ok():
    params = dict(PARAMS, lichte_hoehe=1900)

    _, _, checks, _ = read_bom.read_bom(make_doc(), params, 7)

    assert {c["id"]: c["ok"] for c in checks}["kopfband_unter_lichter_hoehe"] is True


def test_example_is_not_modified():
    before = copy.deepcopy(EXAMPLE)
    read_bom.read_bom(make_doc(), PARAMS, 7)
    assert EXAMPLE == before
