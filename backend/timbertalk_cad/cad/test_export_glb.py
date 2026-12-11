"""Prüft GLB-Validierungsfehler ohne FreeCAD."""

import json
import struct

import pytest

from timbertalk_cad.cad.export_glb import _validate_glb


@pytest.mark.parametrize(
    ("nodes", "message"),
    [
        ([], "0 Mesh-Knoten"),
        ([{"mesh": 1}], "fehlendes Mesh"),
    ],
)
def test_rejects_glb_without_expected_meshes(tmp_path, nodes, message):
    model = json.dumps({"nodes": nodes, "meshes": [{}]}).encode()
    model += b" " * (-len(model) % 4)
    data = struct.pack("<I4s", len(model), b"JSON") + model
    data += struct.pack("<I4s", 4, b"BIN\x00") + b"\x00" * 4
    path = tmp_path / "carport.glb"
    path.write_bytes(struct.pack("<4sII", b"glTF", 2, 12 + len(data)) + data)

    with pytest.raises(ValueError, match=message):
        _validate_glb(path, expected_count=1)
