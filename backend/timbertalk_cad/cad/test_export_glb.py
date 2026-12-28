"""Prüft GLB-Validierungsfehler ohne FreeCAD."""

import json
import struct

import pytest

from timbertalk_cad.cad.export_glb import _validate_glb, add_materials



def glb(model) -> bytes:
    text = json.dumps(model).encode()
    text += b" " * (-len(text) % 4)
    data = struct.pack("<I4s", len(text), b"JSON") + text
    data += struct.pack("<I4s", 4, b"BIN\x00") + b"\x01\x02\x03\x04"
    return struct.pack("<4sII", b"glTF", 2, 12 + len(data)) + data


def valid_model(meshes=(0, 1)) -> dict:
    primitive = {"attributes": {"POSITION": 0}, "material": 0}
    return {
        "nodes": [{"name": "Wurzel", "children": [1, 2]}, *({"mesh": mesh, "name": "Träger"} for mesh in meshes)],
        "meshes": [{"primitives": [dict(primitive), dict(primitive)]} for _ in range(2)],
        "accessors": [{"count": 24}], "materials": [{"name": "grau"}],
    }


@pytest.mark.parametrize(
    ("nodes", "materials", "message"),
    [
        ([], 1, "0 Mesh-Knoten"),
        ([{"mesh": 1}], 1, "fehlendes Mesh"),
        ([{"mesh": 0}], 0, "0 Materialien"),
    ],
)
def test_rejects_glb_without_expected_meshes(tmp_path, nodes, materials, message):
    path = tmp_path / "carport.glb"
    path.write_bytes(glb({"nodes": nodes, "meshes": [{}], "materials": [{}] * materials}))

    with pytest.raises(ValueError, match=message):
        _validate_glb(path, expected_count=1)


def test_every_part_gets_its_own_material(tmp_path):
    before = glb(valid_model(meshes=(1, 0)))  # Knoten und Meshes in verschiedener Reihenfolge
    path = tmp_path / "carport.glb"
    path.write_bytes(before)
    with pytest.raises(ValueError, match="1 Materialien"):
        _validate_glb(path, expected_count=2)

    data = add_materials(before)

    path.write_bytes(data)
    _validate_glb(path, expected_count=2)  # prüft auch beide Längen
    length = struct.unpack_from("<I", data, 12)[0]
    assert length % 4 == 0 and data[20 + length:] == before[-12:]
    model = json.loads(data[20:20 + length])
    assert [[p["material"] for p in mesh["primitives"]] for mesh in model["meshes"]] == [[1, 1], [0, 0]]
    assert model["materials"][0]["pbrMetallicRoughness"]["baseColorFactor"] == [0.42, 0.24, 0.11, 1]


def test_shared_mesh_is_rejected():
    with pytest.raises(ValueError, match="teilen"):
        add_materials(glb(valid_model(meshes=(0, 0))))
