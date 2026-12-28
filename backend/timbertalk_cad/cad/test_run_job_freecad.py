"""Bau mit echtem freecadcmd als eigenem Prozess (wie später der Adapter).

Die gebaute carport.FCStd wird in einem ZWEITEN freecadcmd-Prozess geöffnet und vermessen.
So prüft der Test das gespeicherte Modell, nicht den Code, der es gebaut hat.

Genauigkeit wie im Vertrag (docs/schnittstellen.md, Abschnitt 2): Längen kaufmännisch auf
ganze mm gerundet (offener Punkt 3), Volumen aus Shape.Volume auf 6 Stellen in m³.

Ohne FreeCAD werden diese Tests übersprungen (conftest.py, Marker `freecad`).
"""

import json
import os
import struct
import subprocess
from collections import Counter
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import pytest

from timbertalk_cad.cad import adapter
from timbertalk_cad.settings import find_freecadcmd

CAD_DIR = Path(__file__).resolve().parent
EXAMPLES = CAD_DIR.parents[2] / "docs" / "schnittstellen" / "beispiele"
TIMEOUT_S = 120  # offener Punkt 5

# Messskript für den zweiten Prozess. Eigener Dateiname, der kein Python-Modul verdeckt:
# freecadcmd lädt Skripte als Modul ihres Dateinamens (ein "inspect.py" liefe gar nicht).
MEASURE_SCRIPT = '''
import json, os
import FreeCAD as App
doc = App.openDocument(os.environ["TT_MEASURE_FCSTD"])
parts = []
for group in ("PfostenGruppe", "TraegerGruppe", "KopfbandGruppe", "SparrenGruppe", "DachGruppe"):
    for obj in doc.getObject(group).Group:
        parts.append({
            "group": group, "name": obj.Name, "valid": obj.isValid(),
            "length": obj.Length.Value, "width": obj.Width.Value, "height": obj.Height.Value,
            "volume_mm3": obj.Shape.Volume,
        })
with open(os.environ["TT_MEASURE_OUT"], "w", encoding="utf-8") as f:
    json.dump(parts, f)
App.closeDocument(doc.Name)
'''

# Welche Box-Kante die Bauteillänge ist (Makro v2, Teil B, _geometrie()).
LENGTH_EDGE = {
    "PfostenGruppe": "height",
    "TraegerGruppe": "length",
    "KopfbandGruppe": "length",
    "SparrenGruppe": "width",
    "DachGruppe": "width",
}


def freecad(tmp_path, script, env):
    command = [
        str(find_freecadcmd()),
        # Eigene Einstellungsdateien je Lauf, damit FreeCAD die lokale Installation nicht ändert.
        "--user-cfg", str(tmp_path / "user.cfg"),
        "--system-cfg", str(tmp_path / "system.cfg"),
        str(script),
    ]
    # stdout ist unter Windows in der ANSI-Codepage (z. B. GBK): als Bytes lesen, nicht als Text.
    process = subprocess.run(command, env={**os.environ, **env}, capture_output=True, timeout=TIMEOUT_S, check=False)
    output = (process.stdout + process.stderr).decode("utf-8", errors="replace")
    assert process.returncode == 0, output
    return output


def run_freecad(tmp_path, name, out_dir=None, with_glb=True, **changes):
    """Beispiel-Auftrag nach out_dir (Standard: tmp_path) kopieren, freecadcmd starten, result.json lesen.

    with_glb=False nimmt "glb" aus outputs. Die B02-Tests laufen ohne GLB, damit ein Fehler
    im GLB-Export (B03) nicht als B02-Fehler erscheint: B02 und GLB schlagen getrennt fehl.

    Die cfg-Dateien bleiben in tmp_path: Liegen sie in einem Pfad mit Nicht-ASCII-Zeichen,
    startet freecadcmd gar nicht (Exit 101).
    """
    out_dir = out_dir or tmp_path
    job = json.loads((EXAMPLES / name).read_text(encoding="utf-8"))
    job["out_dir"] = str(out_dir)
    if not with_glb:
        job["outputs"].remove("glb")
    job["params"].update(changes)
    job_path = out_dir / "job.json"
    job_path.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")

    freecad(tmp_path, CAD_DIR / "run_job.py", {"TIMBERTALK_JOB": str(job_path)})
    return json.loads((out_dir / "result.json").read_text(encoding="utf-8"))


def mm(value):
    """Kaufmännisch auf ganze mm (wie die Beispiele: 777,8 → 778, 2949,7 → 2950)."""
    return int(Decimal(repr(value)).to_integral_value(rounding=ROUND_HALF_UP))


def m3(volume_mm3):
    return str((Decimal(repr(volume_mm3)) / Decimal(10) ** 9).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP))


def measure(tmp_path):
    """carport.FCStd im zweiten Prozess öffnen; Liste der Bauteile mit Länge in mm."""
    script = tmp_path / "tt_measure_model.py"
    script.write_text(MEASURE_SCRIPT, encoding="utf-8")
    out = tmp_path / "measured.json"
    freecad(tmp_path, script, {"TT_MEASURE_FCSTD": str(tmp_path / "carport.FCStd"), "TT_MEASURE_OUT": str(out)})
    parts = json.loads(out.read_text(encoding="utf-8"))
    for part in parts:
        part["length_mm"] = mm(part[LENGTH_EDGE[part["group"]]])
    assert all(part["valid"] for part in parts)
    return parts


def lengths(parts, group):
    """Counter {Länge in mm: Anzahl} einer Gruppe."""
    return Counter(part["length_mm"] for part in parts if part["group"] == group)


def count(parts, group):
    return sum(1 for part in parts if part["group"] == group)


@pytest.mark.freecad
def test_one_space_5_degrees(tmp_path):
    result = run_freecad(tmp_path, "job_1_stellplatz_5grad.json", with_glb=False)
    assert result["ok"] is True, result["errors"]
    assert result["files"]["fcstd"] == "carport.FCStd"

    parts = measure(tmp_path)

    assert (count(parts, "PfostenGruppe"), count(parts, "KopfbandGruppe"), count(parts, "SparrenGruppe")) == (4, 4, 7)
    assert lengths(parts, "PfostenGruppe") == {2500: 2, 2950: 2}  # hinterer Pfosten 2950 mm
    assert lengths(parts, "TraegerGruppe") == {3480: 2}
    assert lengths(parts, "KopfbandGruppe") == {778: 4}
    assert lengths(parts, "SparrenGruppe") == {5802: 7}
    assert lengths(parts, "DachGruppe") == {5802: 1}


@pytest.mark.freecad
def test_one_space_volumes_match_example(tmp_path):
    # Volumen je Zeile wie in result_ok_1_stellplatz.json: Summe aus Shape.Volume, 6 Stellen.
    example = json.loads((EXAMPLES / "result_ok_1_stellplatz.json").read_text(encoding="utf-8"))
    run_freecad(tmp_path, "job_1_stellplatz_5grad.json", with_glb=False)

    parts = measure(tmp_path)

    sums = {}
    for part in parts:
        key = (part["group"], part["length_mm"])
        sums[key] = sums.get(key, 0.0) + part["volume_mm3"]
    measured = sorted(m3(volume) for volume in sums.values())
    expected = sorted(row["volumen_m3"] for row in example["bom"])
    assert measured == expected
    wood = sum(part["volume_mm3"] for part in parts if part["group"] != "DachGruppe")
    assert m3(wood) == example["kennwerte"]["volumen_holz_m3"]
    assert m3(sum(part["volume_mm3"] for part in parts)) == example["kennwerte"]["volumen_gesamt_m3"]


@pytest.mark.freecad
def test_one_space_result_matches_example(tmp_path):
    # read_bom.py: bom, Kennwerte und Prüfungen in result.json wie im Beispiel.
    example = json.loads((EXAMPLES / "result_ok_1_stellplatz.json").read_text(encoding="utf-8"))

    result = run_freecad(tmp_path, "job_1_stellplatz_5grad.json", with_glb=False)

    assert result["errors"] == []
    assert result["bom"] == example["bom"]
    assert result["parts"] == example["parts"]
    brace_keys = {"unterkante_kopfband_mm"}
    assert {k: v for k, v in result["kennwerte"].items() if k not in brace_keys} == \
        {k: v for k, v in example["kennwerte"].items() if k not in brace_keys}
    assert [c for c in result["checks"] if c["id"] != "kopfband_unter_lichter_hoehe"] == \
        [c for c in example["checks"] if c["id"] != "kopfband_unter_lichter_hoehe"]


@pytest.mark.freecad
@pytest.mark.parametrize("name, height", [
    ("job_1_stellplatz_5grad.json", 3428), ("job_2_stellplaetze_25grad.json", 5506),
])
def test_total_height(tmp_path, name, height):
    result = run_freecad(tmp_path, name, with_glb=False)

    assert result["kennwerte"]["gesamthoehe_mm"] == height


@pytest.mark.freecad
def test_one_space_brace_bottom_matches_example(tmp_path):
    example = json.loads((EXAMPLES / "result_ok_1_stellplatz.json").read_text(encoding="utf-8"))

    result = run_freecad(tmp_path, "job_1_stellplatz_5grad.json", with_glb=False)

    assert result["kennwerte"]["unterkante_kopfband_mm"] == example["kennwerte"]["unterkante_kopfband_mm"]


@pytest.mark.freecad
def test_two_spaces_bom(tmp_path):
    # Abnahme B02 über die Stückliste selbst: 6 Pfosten, 8 Kopfbänder, 12 Sparren, hinten 4897 mm.
    result = run_freecad(tmp_path, "job_2_stellplaetze_25grad.json", with_glb=False)
    assert result["errors"] == []

    total = Counter()
    for row in result["bom"]:
        total[row["bauteil"]] += row["anzahl"]

    assert (total["Pfosten"], total["Kopfband"], total["Sparren"]) == (6, 8, 12)
    assert result["kennwerte"]["hoehe_hinterer_pfosten_mm"] == 4897
    assert [r["laenge_mm"] for r in result["bom"] if r["bauteil"] == "Pfosten"] == [2500, 4897]


@pytest.mark.freecad
def test_wider_carport_bom(tmp_path):
    result = run_freecad(tmp_path, "job_1_stellplatz_5grad.json", lichte_breite=4200, with_glb=False)

    beams = [(r["laenge_mm"], r["anzahl"]) for r in result["bom"] if r["bauteil"] == "Querträger"]
    rafters = sum(r["anzahl"] for r in result["bom"] if r["bauteil"] == "Sparren")
    assert beams == [(4480, 2)]
    assert rafters == 9


@pytest.mark.freecad
def test_two_spaces_25_degrees(tmp_path):
    result = run_freecad(tmp_path, "job_2_stellplaetze_25grad.json", with_glb=False)
    assert result["ok"] is True, result["errors"]

    parts = measure(tmp_path)

    assert (count(parts, "PfostenGruppe"), count(parts, "KopfbandGruppe"), count(parts, "SparrenGruppe")) == (6, 8, 12)
    assert lengths(parts, "PfostenGruppe") == {2500: 3, 4897: 3}  # hinterer Pfosten 4897 mm
    assert lengths(parts, "SparrenGruppe") == {6378: 12}  # schnittstellen.md, Rechenweg


@pytest.mark.freecad
def test_wider_carport_is_rebuilt(tmp_path):
    # Abnahme B02: lichte_breite 3200 → 4200 ändert Querträgerlänge UND Sparrenanzahl.
    # Das geht nur, weil jedes Mal neu gebaut wird (nicht nur Parameter + recompute).
    result = run_freecad(tmp_path, "job_1_stellplatz_5grad.json", lichte_breite=4200, with_glb=False)
    assert result["ok"] is True, result["errors"]

    parts = measure(tmp_path)

    assert lengths(parts, "TraegerGruppe") == {4480: 2}
    assert count(parts, "SparrenGruppe") == 9


@pytest.mark.freecad
def test_invalid_width_builds_nothing(tmp_path):
    example = json.loads((EXAMPLES / "result_fehler.json").read_text(encoding="utf-8"))

    result = run_freecad(tmp_path, "job_1_stellplatz_5grad.json", lichte_breite=260, with_glb=False)

    assert result["ok"] is False
    assert result["errors"] == example["errors"]
    assert not (tmp_path / "carport.FCStd").exists()


@pytest.mark.freecad
def test_non_ascii_out_dir(tmp_path):
    # Ausgabeordner und TIMBERTALK_JOB mit Umlaut und chinesischen Zeichen funktionieren
    # (Skriptpfad und cfg-Dateien nicht, siehe docs/features/B02-stueckliste-aus-cad.md).
    folder = tmp_path / "Entwürfe_测试"
    folder.mkdir()

    result = run_freecad(tmp_path, "job_1_stellplatz_5grad.json", out_dir=folder, with_glb=False)

    assert result["ok"] is True, result["errors"]
    assert (folder / "carport.FCStd").is_file()


# --- GLB (B03) -------------------------------------------------------------------

def read_glb(path):
    """JSON-Teil eines GLB lesen (nur Standardbibliothek, wie scripts/make_demo_glb.py)."""
    data = path.read_bytes()
    magic, version, length = struct.unpack_from("<4sII", data, 0)
    assert (magic, version, length) == (b"glTF", 2, len(data))
    chunk_length, chunk_type = struct.unpack_from("<I4s", data, 12)
    assert chunk_type == b"JSON"
    return json.loads(data[20:20 + chunk_length])


def node_matrix(node):
    """Lokale 4×4-Matrix eines Knotens, spaltenweise wie in glTF."""
    if "matrix" in node:
        return node["matrix"]
    x, y, z, w = node.get("rotation", [0, 0, 0, 1])
    sx, sy, sz = node.get("scale", [1, 1, 1])
    tx, ty, tz = node.get("translation", [0, 0, 0])
    return [
        (1 - 2 * (y * y + z * z)) * sx, 2 * (x * y + z * w) * sx, 2 * (x * z - y * w) * sx, 0,
        2 * (x * y - z * w) * sy, (1 - 2 * (x * x + z * z)) * sy, 2 * (y * z + x * w) * sy, 0,
        2 * (x * z + y * w) * sz, 2 * (y * z - x * w) * sz, (1 - 2 * (x * x + y * y)) * sz, 0,
        tx, ty, tz, 1,
    ]


def multiply(a, b):
    return [sum(a[k * 4 + row] * b[col * 4 + k] for k in range(4)) for col in range(4) for row in range(4)]


def mesh_nodes(gltf):
    """(Knoten mit Mesh, Weltmatrix) für alle Knoten der Szene."""
    found = []

    def walk(index, parent):
        node = gltf["nodes"][index]
        world = multiply(parent, node_matrix(node))
        if "mesh" in node:
            found.append((node, world))
        for child in node.get("children", []):
            walk(child, world)

    identity = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]
    for root in gltf["scenes"][gltf.get("scene", 0)]["nodes"]:
        walk(root, identity)
    return found


def width_x_m(gltf):
    return extent_m(gltf, 0)


def depth_m(gltf):
    return extent_m(gltf, 2)


def extent_m(gltf, row):
    """Ausdehnung des Modells in einer Achse (Meter) aus den Eckpunkten der POSITION-Bereiche."""
    values = []
    for node, world in mesh_nodes(gltf):
        for primitive in gltf["meshes"][node["mesh"]]["primitives"]:
            accessor = gltf["accessors"][primitive["attributes"]["POSITION"]]
            low, high = accessor["min"], accessor["max"]
            for x in (low[0], high[0]):
                for y in (low[1], high[1]):
                    for z in (low[2], high[2]):
                        values.append(world[row] * x + world[4 + row] * y + world[8 + row] * z + world[12 + row])
    return max(values) - min(values)


@pytest.mark.freecad
@pytest.mark.parametrize("name", ["job_1_stellplatz_5grad.json", "job_2_stellplaetze_25grad.json"])
def test_glb_has_one_mesh_per_bom_part(tmp_path, name):
    # Abnahme B03: Anzahl Objekte im GLB = Summe `anzahl` der Stückliste.
    result = run_freecad(tmp_path, name)
    assert result["ok"] is True, result["errors"]
    assert result["files"]["glb"] == "carport.glb"

    gltf = read_glb(tmp_path / result["files"]["glb"])

    assert len(mesh_nodes(gltf)) == sum(row["anzahl"] for row in result["bom"])


@pytest.mark.freecad
def test_glb_is_in_metres(tmp_path):
    # Abnahme B03: Breite in X (Meter) × 1000 = dachbreite_mm.
    result = run_freecad(tmp_path, "job_1_stellplatz_5grad.json")
    assert result["ok"] is True, result["errors"]

    gltf = read_glb(tmp_path / result["files"]["glb"])

    assert round(width_x_m(gltf) * 1000) == result["kennwerte"]["dachbreite_mm"]


# --- Bauteilliste und Materialien (docs/features/bauteil-anklicken.md) --------------

def assert_glb_matches_parts(gltf, parts):
    """Material i gehört zu genau einem Mesh, und dieses liegt dort, wo parts[i] liegt."""
    assert len(gltf["materials"]) == len(parts) > 0
    centres = {}
    for node, world in mesh_nodes(gltf):
        primitives = gltf["meshes"][node["mesh"]]["primitives"]
        [material] = {primitive["material"] for primitive in primitives}
        boxes = [gltf["accessors"][primitive["attributes"]["POSITION"]] for primitive in primitives]
        x, y, z = ((min(box["min"][i] for box in boxes) + max(box["max"][i] for box in boxes)) / 2 for i in range(3))
        centres[material] = [world[row] * x + world[4 + row] * y + world[8 + row] * z + world[12 + row] for row in range(3)]
    assert sorted(centres) == list(range(len(parts)))
    for index, part in enumerate(parts):
        x, y, z = ((part["start"][axis] + part["ende"][axis]) / 2 for axis in "xyz")
        expected = [x / 1000, z / 1000, -y / 1000]  # glTF: Y zeigt nach oben
        assert centres[index] == pytest.approx(expected, abs=0.0011), part["name"]


@pytest.mark.freecad
@pytest.mark.parametrize("name, changes", [
    ("job_1_stellplatz_5grad.json", {}),
    ("job_1_stellplatz_5grad.json", {"dachwinkel": 0, "lichte_breite": 3333}),
    ("job_2_stellplaetze_25grad.json", {}),
    ("job_2_stellplaetze_25grad.json", {"dachwinkel": 60, "sparren_hoehe": 60}),  # Sparren breiter als hoch
], ids=["1-5", "1-0", "2-25", "2-60"])
def test_carport_can_be_rebuilt_from_its_parts(tmp_path, name, changes):
    job = json.loads((EXAMPLES / name).read_text(encoding="utf-8"))
    job = {**job, "params": {**job["params"], **changes}, "outputs": ["fcstd", "glb"], "out_dir": str(tmp_path / "carport")}
    carport = adapter.run_job(job)
    assert carport["ok"], carport["errors"]
    assert_glb_matches_parts(read_glb(tmp_path / "carport" / carport["files"]["glb"]), carport["parts"])

    parts = [{key: part[key] for key in part if key != "laenge_mm"} for part in carport["parts"]]
    free = adapter.run_job({"job_version": 1, "design_id": 1, "parts": parts, "outputs": ["glb"],
                            "out_dir": str(tmp_path / "frei")}, script="run_parts_job.py")

    assert free["ok"], free["errors"]
    sizes = {key: free["kennwerte"][key] for key in ("laenge_x_mm", "hoehe_z_mm")}
    assert sizes == pytest.approx({
        "laenge_x_mm": carport["kennwerte"]["dachbreite_mm"], "hoehe_z_mm": carport["kennwerte"]["gesamthoehe_mm"]}, abs=1)
    depths = [depth_m(read_glb(tmp_path / folder / result["files"]["glb"]))
              for folder, result in (("carport", carport), ("frei", free))]
    assert depths[1] == pytest.approx(depths[0], abs=0.001)

    def counts(result):
        kinds = Counter()
        for row in result["bom"]:
            kinds[row["bauteil"]] += row["anzahl"]
        return kinds

    assert counts(free) == counts(carport) == Counter(part["bauteil"] for part in parts)
    # Querschnitt und Länge je Bauteil wie in der Stückliste des Carports.
    rows = Counter()
    for part in carport["parts"]:
        rows[(part["bauteil"], frozenset((part["breite_mm"], part["hoehe_mm"])), part["laenge_mm"])] += 1
    assert rows == Counter({(r["bauteil"], frozenset(r["querschnitt_mm"]), r["laenge_mm"]): r["anzahl"] for r in carport["bom"]})
