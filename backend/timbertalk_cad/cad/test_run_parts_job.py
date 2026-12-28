"""Auftrag mit Bauteilliste: Prüfung ohne FreeCAD, Bau bis zu allen vier Dateien mit FreeCAD."""

import csv
import json
import struct

import pytest

from timbertalk_cad.cad import adapter, run_parts_job
from timbertalk_cad.conftest import make_part, terrace_parts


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


def glb_names(path):
    data = path.read_bytes()
    length = struct.unpack_from("<I", data, 12)[0]
    return [node["name"] for node in json.loads(data[20:20 + length])["nodes"] if "mesh" in node]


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
        "bauteile_verbunden": True, "keine_durchdringung": True}
    assert set(result["files"]) == {"fcstd", "csv", "pdf", "glb"}
    assert result["files"]["fcstd"].endswith("/modell.FCStd") and result["files"]["glb"].endswith("/modell.glb")
    assert len(glb_names(tmp_path / result["files"]["glb"])) == 16


@pytest.mark.freecad
def test_hints_odd_names_and_labels(tmp_path):
    parts = [
        make_part("Sparren", (0, 0, 0), (1000, 0, 0), kind="Sparren"),  # heißt wie seine Bauteilart
        make_part("Sparren 木", (500, 0, 0), (1500, 0, 0), kind="Sparren", material="Lärche 木"),
        make_part("Schwebt", (0, 0, 3000), (1000, 0, 3000), kind="=1+1", roll=45),
    ]
    result = build(tmp_path, parts)
    assert result["ok"], result["errors"]
    checks = {check["id"]: check for check in result["checks"]}
    assert checks["bauteile_verbunden"] == {
        "id": "bauteile_verbunden", "ok": False, "meldung": "Ohne Verbindung zum übrigen Modell: Schwebt."}
    assert "Sparren mit Sparren 木" in checks["keine_durchdringung"]["meldung"]
    assert [(r["bauteil"], r["material"]) for r in result["bom"]] == [
        ("Sparren", "KVH Fichte"), ("Sparren", "Lärche 木"), ("=1+1", "KVH Fichte")]
    # Der gedrehte Quader reicht 100/√2 mm über und unter seine Achse, der untere 50 mm unter Null.
    assert result["kennwerte"]["hoehe_z_mm"] == 3121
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
    assert len(glb_names(tmp_path / result["files"]["glb"])) == 200
