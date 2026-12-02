"""Tests für das Demo-Modell frontend/demo/carport_demo.glb."""

import importlib.util
import json
import struct
from collections import Counter
from pathlib import Path

import pytest

from timbertalk_cad.main import FRONTEND_DIR

DEMO_GLB = FRONTEND_DIR / "demo" / "carport_demo.glb"
SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "make_demo_glb.py"


def glb_json(data: bytes) -> dict:
    json_length, chunk_type = struct.unpack("<I4s", data[12:20])
    assert chunk_type == b"JSON"
    return json.loads(data[20 : 20 + json_length])


def test_demo_glb_header_and_size():
    data = DEMO_GLB.read_bytes()

    magic, version, length = struct.unpack("<4sII", data[:12])
    assert magic == b"glTF"
    assert version == 2
    assert length == len(data)
    assert len(data) < 200 * 1024


def test_demo_glb_has_named_parts():
    names = [node.get("name", "") for node in glb_json(DEMO_GLB.read_bytes())["nodes"]]
    parts = Counter(name.split(" ")[0] for name in names)

    assert parts["Pfosten"] == 4
    assert parts["Querträger"] == 2
    assert parts["Sparren"] == 7
    assert parts["Dachplatte"] == 1
    assert len(names) >= 14
    assert "Pfosten vorne links" in names


def test_demo_glb_matches_script():
    # Wer das Skript ändert, muss die GLB neu erzeugen und mit einchecken.
    spec = importlib.util.spec_from_file_location("make_demo_glb", SCRIPT)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)

    # Vergleich mit Toleranz statt Byte für Byte: sin/cos können je nach
    # Betriebssystem in der letzten Stelle abweichen.
    expected, actual = glb_json(script.build_glb()), glb_json(DEMO_GLB.read_bytes())
    hint = "Demo-GLB veraltet. Bitte im Ordner backend/: uv run python scripts/make_demo_glb.py"
    assert [n["name"] for n in actual["nodes"]] == [n["name"] for n in expected["nodes"]], hint
    assert actual["materials"] == expected["materials"], hint
    for got, want in zip(actual["nodes"], expected["nodes"]):
        assert got.get("translation") == pytest.approx(want.get("translation"), abs=1e-5), hint
    for got, want in zip(actual["accessors"], expected["accessors"], strict=True):
        assert got.get("max") == pytest.approx(want.get("max"), abs=1e-5), hint


def test_demo_glb_is_served(client):
    response = client.get("/demo/carport_demo.glb")

    assert response.status_code == 200
    assert response.headers["content-type"] == "model/gltf-binary"
    assert response.content == DEMO_GLB.read_bytes()
