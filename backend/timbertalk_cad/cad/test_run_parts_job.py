"""Auftrag mit Bauteilliste: Prüfung ohne FreeCAD, Bau bis zu allen vier Dateien mit FreeCAD."""

import csv
import json
import re

import pytest

from timbertalk_cad.cad import adapter, run_parts_job
from timbertalk_cad.cad.test_run_job_freecad import EXAMPLES, assert_glb_matches_parts, read_glb
from timbertalk_cad.conftest import make_part, terrace_parts
from timbertalk_cad.features.assistant import asking


def make_job(tmp_path, parts, changes={}):
    job = {"job_version": 1, "design_id": 4, "parts": parts, "outputs": ["fcstd", "csv", "pdf", "glb"],
           "out_dir": str(tmp_path)}
    return {**job, **changes}


@pytest.mark.parametrize("changes, message", [
    ({"parts": []}, "keine Bauteile"),
    ({"parts": [{"name": "A"}]}, "Es fehlt"),
    ({"parts": None}, "Liste"),
    ({"outputs": ["exe"]}, "outputs"),
    ({"out_dir": "relativ"}, "out_dir"),
    ({"job_version": 2}, "job_version"),
])
def test_invalid_job(tmp_path, changes, message):
    path = tmp_path / "job.json"
    path.write_text(json.dumps(make_job(tmp_path, terrace_parts(), changes)), encoding="utf-8")
    _, result = run_parts_job.run(path, "1.1.3")
    assert result["ok"] is False
    assert {error["code"] for error in result["errors"]} == {"job_invalid"}
    assert message in result["errors"][0]["meldung"]


def build(tmp_path, parts):
    return adapter.run_job(make_job(tmp_path, parts), script="run_parts_job.py")


@pytest.mark.freecad
def test_terrace_roof(tmp_path):
    result = build(tmp_path, terrace_parts())
    assert result["ok"], result["errors"]
    rows = [(r["bauteil"], r["querschnitt_mm"], r["laenge_mm"], r["anzahl"], r["volumen_m3"]) for r in result["bom"]]
    assert rows == [  # wie im Zielbild
        ("Pfosten", [120, 120], 2200, 3, "0.095040"), ("Pfosten", [120, 120], 2700, 3, "0.116640"),
        ("Pfette", [120, 200], 4000, 2, "0.192000"), ("Sparren", [80, 160], 3654, 6, "0.280616"),
        ("Kopfband", [80, 100], 679, 2, "0.010861"),
    ]
    assert {r["material"] for r in result["bom"]} == {"KVH Fichte"}
    assert result["kennwerte"] == {"laenge_x_mm": 4000, "tiefe_y_mm": 3627, "hoehe_z_mm": 3123,
                                   "anzahl_bauteile": 16, "volumen_gesamt_m3": "0.695157"}
    assert {check["id"]: check["ok"] for check in result["checks"]} == {
        "bauteile_verbunden": True, "keine_durchdringung": True,
        "auf_dem_boden": True, "auflager": True, "auflageflaeche": True}
    assert result["befunde"] == []
    assert set(result["files"]) == {"fcstd", "csv", "pdf", "glb"}
    assert result["files"]["fcstd"].endswith("/modell.FCStd") and result["files"]["glb"].endswith("/modell.glb")
    assert_glb_matches_parts(read_glb(tmp_path / result["files"]["glb"]), result["parts"])
    # Bis auf die Reihenfolge und laenge_mm genau die bestellten Bauteile.
    built = sorted(({key: part[key] for key in part if key != "laenge_mm"} for part in result["parts"]), key=lambda p: p["name"])
    assert built == sorted(terrace_parts(), key=lambda p: p["name"])
    assert {p["laenge_mm"] for p in result["parts"] if p["bauteil"] == "Sparren"} == {3654}


@pytest.mark.freecad
def test_hints_odd_names_and_labels(tmp_path):
    parts = [
        make_part("Sparren", (0, 0, 0), (1000, 0, 0), kind="Sparren"),  # heißt wie seine Bauteilart
        make_part("Sparren 木", (500, 0, 0), (1500, 0, 0), kind="Sparren", material="Lärche 木"),
        make_part("Schwebt", (0, 0, 3000), (1000, 0, 3000), kind="=1+1", roll=45),
        make_part("Schräg", (900, 0, 0), (900, 700, -500), kind="Sparren", roll=-120),  # Gruppe vor „=1+1“
    ]
    result = build(tmp_path, parts)
    assert result["ok"], result["errors"]
    checks = {check["id"]: check for check in result["checks"]}
    assert checks["bauteile_verbunden"] == {
        "id": "bauteile_verbunden", "ok": False, "meldung": "Ohne Verbindung zum übrigen Modell: Schwebt."}
    assert "Sparren mit Sparren 木" in checks["keine_durchdringung"]["meldung"]
    found = [(finding["pruefung"], finding["teile"]) for finding in result["befunde"]]
    assert ("bauteile_verbunden", ["Schwebt"]) in found and ("keine_durchdringung", ["Sparren", "Sparren 木"]) in found
    assert [(r["bauteil"], r["material"], r["anzahl"]) for r in result["bom"]] == [
        ("Sparren", "KVH Fichte", 1), ("Sparren", "Lärche 木", 1), ("Sparren", "KVH Fichte", 1), ("=1+1", "KVH Fichte", 1)]
    # Namen, Lage und Drehung kommen unverändert zurück, geordnet nach Gruppen wie im GLB.
    assert [{key: p[key] for key in p if key != "laenge_mm"} for p in result["parts"]] == [parts[i] for i in (0, 1, 3, 2)]
    assert_glb_matches_parts(read_glb(tmp_path / result["files"]["glb"]), result["parts"])
    with (tmp_path / result["files"]["csv"]).open(encoding="utf-8-sig", newline="") as stream:
        assert [line["material"] for line in csv.DictReader(stream, delimiter=";")][1] == "Lärche 木"


@pytest.mark.freecad
def test_200_parts(tmp_path):
    # Zwölf Terrassendächer im Abstand von 100 mm und acht Schwellen.
    parts = []
    for number in range(12):
        for part in terrace_parts():
            start, end = ({**part[key], "y": part[key]["y"] + 3800 * (number - 6)} for key in ("start", "ende"))
            parts.append({**part, "name": f"{part['name']} / {number}", "start": start, "ende": end})
    parts += [make_part(f"Schwelle {n}", (0, 0, -1000 - 200 * n), (4000, 0, -1000 - 200 * n)) for n in range(8)]
    result = build(tmp_path, parts)
    assert result["ok"], result["errors"]
    assert result["kennwerte"]["anzahl_bauteile"] == 200
    assert result["checks"][0]["meldung"].endswith("und 174 weitere.")  # größte Gruppe: ein Dach mit 16 Teilen
    assert sum(finding["pruefung"] == "bauteile_verbunden" for finding in result["befunde"]) == 184
    assert_glb_matches_parts(read_glb(tmp_path / result["files"]["glb"]), result["parts"])
    assert len(result["parts"]) == 200


def hints(tmp_path, parts):
    """Baut das Modell und gibt nur die Hinweise zurück: {Kennung: Meldung}."""
    result = adapter.run_job(make_job(tmp_path, parts, {"outputs": ["glb"]}), script="run_parts_job.py")
    assert result["ok"], result["errors"]
    assert len(result["checks"]) == 5
    return {check["id"]: check["meldung"] for check in result["checks"] if not check["ok"]}


@pytest.mark.freecad
def test_example_in_system_text_has_no_hint(tmp_path):
    [example] = re.findall(r"```json\n(.*?)```", asking.SYSTEM_FILE.read_text(encoding="utf-8"), re.DOTALL)
    assert hints(tmp_path, json.loads(example)["teile"]) == {}


@pytest.mark.freecad
def test_missing_supports_do_not_abort_the_build(tmp_path):
    parts = [make_part("Pfosten 1", (60, 0, 500), (60, 0, 2700), (120, 120)),
             make_part("Pfette 1", (0, 0, 2800), (6000, 0, 2800), (120, 200))]
    assert hints(tmp_path, parts) == {
        "auf_dem_boden": "Das Modell schwebt: Der tiefste Punkt liegt 500 mm über dem Boden.",
        "auflager": "Ohne ausreichendes Auflager: Pfette 1 (nur an einer Stelle).",
    }


@pytest.mark.freecad
def test_carport_as_free_model(tmp_path):
    """In der Vorlage enden die Querträger an den Außenpfosten, die äußeren Sparren liegen daneben."""
    job = json.loads((EXAMPLES / "job_1_stellplatz_5grad.json").read_text(encoding="utf-8"))
    carport = adapter.run_job({**job, "outputs": ["glb"], "out_dir": str(tmp_path / "carport")})
    assert carport["ok"], carport["errors"]
    parts = [{key: part[key] for key in part if key != "laenge_mm"} for part in carport["parts"]]

    found = hints(tmp_path / "frei", parts)
    # Die Kopfbänder der Vorlage stecken in den Pfosten, das meldet schon die vorhandene Prüfung.
    assert list(found) == ["keine_durchdringung", "auflager"]
    assert re.findall(r"Sparren \d+", found["auflager"]) == ["Sparren 01", "Sparren 07"]
    assert found["auflager"].count("(") == 2

    overhang = job["params"]["dach_ueberstand"]
    for part in parts:
        if part["bauteil"] == "Querträger":
            part["start"]["x"] -= overhang
            part["ende"]["x"] += overhang
    assert list(hints(tmp_path / "lang", parts)) == ["keine_durchdringung"]
