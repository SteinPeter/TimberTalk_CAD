"""Headless-Export der Stücklistenbauteile als GLB."""

import json
import struct
from pathlib import Path
from tempfile import TemporaryDirectory

from timbertalk_cad.cad import read_bom

FILENAME = "carport.glb"
TESSELLATION_MM = 0.1
WOOD_MATERIAL = {
    "pbrMetallicRoughness": {"baseColorFactor": [0.42, 0.24, 0.11, 1], "metallicFactor": 0, "roughnessFactor": 0.85},
}


def add_materials(data):
    """GLB (bytes) um ein eigenes Material je Mesh-Knoten ergänzen: Index des Materials = Index des Bauteils.

    Die Oberfläche erkennt daran das angeklickte Bauteil. Namen wären unsicher, weil FreeCAD
    doppelte Beschriftungen ändert.
    """
    json_length = struct.unpack_from("<I", data, 12)[0]
    model = json.loads(data[20:20 + json_length])
    meshes = [node["mesh"] for node in model["nodes"] if "mesh" in node]
    if len(set(meshes)) != len(meshes):
        raise ValueError("Mehrere Bauteile teilen sich ein GLB-Mesh.")
    for index, mesh in enumerate(meshes):
        for primitive in model["meshes"][mesh]["primitives"]:
            primitive["material"] = index
    model["materials"] = [WOOD_MATERIAL] * len(meshes)
    text = json.dumps(model, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    text += b" " * (-len(text) % 4)
    rest = data[20 + json_length:]
    return struct.pack("<4sIII4s", b"glTF", 2, 20 + len(text) + len(rest), len(text), b"JSON") + text + rest


def _validate_glb(path, expected_count):
    data = path.read_bytes()
    if len(data) < 20 or struct.unpack_from("<4sII", data) != (b"glTF", 2, len(data)):
        raise ValueError("FreeCAD hat keine gültige GLB-2-Datei erzeugt.")

    json_length, chunk_type = struct.unpack_from("<I4s", data, 12)
    binary_offset = 20 + json_length
    if chunk_type != b"JSON" or binary_offset + 8 > len(data):
        raise ValueError("Dem GLB fehlen die Modell- oder Geometriedaten.")

    binary_length, binary_type = struct.unpack_from("<I4s", data, binary_offset)
    if binary_type != b"BIN\x00" or binary_length == 0 or binary_offset + 8 + binary_length != len(data):
        raise ValueError("Das GLB enthält keine gültigen binären Geometriedaten.")

    model = json.loads(data[20:binary_offset])
    mesh_nodes = [node for node in model.get("nodes", []) if "mesh" in node]
    if len(mesh_nodes) != expected_count:
        raise ValueError(f"GLB enthält {len(mesh_nodes)} Mesh-Knoten, erwartet wurden {expected_count}.")

    meshes = model.get("meshes", [])
    accessors = model.get("accessors", [])
    if len(model.get("materials", [])) != expected_count:
        raise ValueError(f"GLB enthält {len(model.get('materials', []))} Materialien, erwartet wurden {expected_count}.")
    for index, node in enumerate(mesh_nodes):
        mesh_index = node["mesh"]
        if not isinstance(mesh_index, int) or not 0 <= mesh_index < len(meshes):
            raise ValueError("Ein GLB-Knoten verweist auf ein fehlendes Mesh.")
        primitives = meshes[mesh_index].get("primitives", [])
        if not primitives:
            raise ValueError("Ein GLB-Mesh enthält keine Geometrie.")
        for primitive in primitives:
            if primitive.get("material") != index:
                raise ValueError("Ein GLB-Bauteil hat nicht sein eigenes Material.")
            position = primitive.get("attributes", {}).get("POSITION")
            if not isinstance(position, int) or not 0 <= position < len(accessors):
                raise ValueError("Einem GLB-Mesh fehlen die Positionsdaten.")
            if accessors[position].get("count", 0) < 3:
                raise ValueError("Ein GLB-Mesh enthält weniger als drei Eckpunkte.")


def export_glb(doc, target_dir, parts=None, filename=FILENAME):
    """Exportiert die Bauteile als GLB und gibt den relativen Dateinamen zurück.

    Ohne `parts` werden die Bauteile aus den Carport-Gruppen gelesen.

    Bei Fehlern wird eine Exception ausgelöst. Der Runner meldet sie als
    export_failed und nimmt die Datei erst nach Erfolg in result.json auf.
    """
    import Import  # Nur im FreeCAD-Prozess verfügbar.

    if parts is None:
        parts, problems = read_bom.read_parts(doc)
        if problems:
            raise ValueError(" ".join(problems))
    if not parts:
        raise ValueError("Das Modell enthält keine exportierbaren Stücklistenbauteile.")

    objects = [doc.getObject(part["name"]) for part in parts]
    for obj in objects:
        # Der native Export benötigt das Netz der bestehenden Form im Headless-Modus.
        _, triangles = obj.Shape.tessellate(TESSELLATION_MM)
        if not triangles:
            raise ValueError(f"{obj.Label} konnte nicht tesselliert werden.")

    target_dir = Path(target_dir)
    with TemporaryDirectory(prefix="glb-", dir=target_dir) as temporary_dir:
        temporary_file = Path(temporary_dir) / filename
        Import.export(objects, str(temporary_file))
        temporary_file.write_bytes(add_materials(temporary_file.read_bytes()))
        _validate_glb(temporary_file, len(objects))
        temporary_file.replace(target_dir / filename)
    return filename
