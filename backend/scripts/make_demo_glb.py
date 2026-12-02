"""Erzeugt das Demo-Modell frontend/demo/carport_demo.glb.

Aufruf im Ordner backend/:  uv run python scripts/make_demo_glb.py

Nur Standardbibliothek (json, struct, math). Grobe Geometrie nach dem Demo-Fall
„1 Stellplatz, 5°“ aus docs/schnittstellen.md, ohne Kopfbänder. Kein Ergebnis
von FreeCAD und nicht maßhaltig: nur ein Platzhalter für das Frontend, bis B03
echte Modelle liefert.

Koordinaten: gerechnet wird wie in FreeCAD in mm mit Z nach oben (x = Breite,
y = Tiefe, vorne bei y = 0). Für glTF wird umgerechnet in Meter mit Y nach oben:
(x, y, z) in FreeCAD → (x, z, −y) / 1000 in glTF. Das Modell steht auf dem Boden
(y = 0) und ist in der Grundfläche um den Ursprung zentriert.

Das Skript schreibt immer dieselben Bytes; ein Test vergleicht die eingecheckte
Datei mit der Ausgabe des Skripts.
"""

import json
import math
import struct
from pathlib import Path

OUTPUT = Path(__file__).resolve().parents[2] / "frontend" / "demo" / "carport_demo.glb"

# Demo-Fall „1 Stellplatz, 5°“ (job_1_stellplatz_5grad.json), alle Längen in mm.
INNER_WIDTH = 3200
INNER_DEPTH = 5000
INNER_HEIGHT = 2500
ROOF_PITCH_DEG = 5
POST = 140
BEAM_DEPTH = 140
BEAM_HEIGHT = 220
OVERHANG = 250
ROOF_THICKNESS = 70
RAFTER_WIDTH = 80
RAFTER_HEIGHT = 160
RAFTER_COUNT = 7

# Farben (linear, wie glTF sie erwartet): Holz und eine graue Dachplatte.
WOOD = {"name": "Holz", "color": [0.578, 0.352, 0.159, 1.0]}
ROOF = {"name": "Dachplatte", "color": [0.102, 0.115, 0.133, 1.0]}


# --- Geometrie in FreeCAD-Koordinaten (mm, Z oben) ------------------------------


def carport_parts() -> list[dict]:
    """Bauteile als Quader: Name, Mittelpunkt, Größe (x, y, z), Neigung um X, Material."""
    pitch = math.radians(ROOF_PITCH_DEG)
    outer_width = INNER_WIDTH + 2 * POST  # 3480 = Länge der Querträger
    outer_depth = INNER_DEPTH + 2 * POST
    back_height = round(INNER_HEIGHT + (INNER_DEPTH + POST) * math.tan(pitch))  # 2950

    parts = []
    post_x = {"links": POST / 2, "rechts": outer_width - POST / 2}
    post_y = {"vorne": (POST / 2, INNER_HEIGHT), "hinten": (outer_depth - POST / 2, back_height)}
    for side_y, (y, height) in post_y.items():
        for side_x, x in post_x.items():
            parts.append(box(f"Pfosten {side_y} {side_x}", (x, y, height / 2), (POST, POST, height), 0, WOOD))
    for side_y, (y, height) in post_y.items():
        center = (outer_width / 2, y, height + BEAM_HEIGHT / 2)
        parts.append(box(f"Querträger {side_y}", center, (outer_width, BEAM_DEPTH, BEAM_HEIGHT), 0, WOOD))

    # Sparren liegen auf der Linie der Trägeroberkanten und ragen um den Überstand hinaus.
    front_y, back_y = post_y["vorne"][0], post_y["hinten"][0]
    front_top = INNER_HEIGHT + BEAM_HEIGHT
    slope = (back_height - INNER_HEIGHT) / (back_y - front_y)

    def on_rafter_bed(y: float, offset: float) -> tuple[float, float]:
        """Punkt im Abstand offset senkrecht über der Auflagelinie bei Tiefe y."""
        z = front_top + (y - front_y) * slope
        return y - offset * math.sin(pitch), z + offset * math.cos(pitch)

    roof_width = outer_width + 2 * OVERHANG  # 3980
    roof_span = outer_depth + 2 * OVERHANG  # waagerecht
    roof_length = roof_span / math.cos(pitch)  # entlang der Neigung, ≈ 5802
    mid_y = outer_depth / 2
    spacing = (roof_width - RAFTER_WIDTH) / (RAFTER_COUNT - 1)
    for number in range(RAFTER_COUNT):
        x = -OVERHANG + RAFTER_WIDTH / 2 + number * spacing
        y, z = on_rafter_bed(mid_y, RAFTER_HEIGHT / 2)
        parts.append(box(f"Sparren {number + 1}", (x, y, z), (RAFTER_WIDTH, roof_length, RAFTER_HEIGHT), pitch, WOOD))
    y, z = on_rafter_bed(mid_y, RAFTER_HEIGHT + ROOF_THICKNESS / 2)
    parts.append(box("Dachplatte", (outer_width / 2, y, z), (roof_width, roof_length, ROOF_THICKNESS), pitch, ROOF))

    # Grundfläche um den Ursprung zentrieren, Boden bei z = 0.
    for part in parts:
        x, y, z = part["center"]
        part["center"] = (x - outer_width / 2, y - outer_depth / 2, z)
    return parts


def box(name: str, center: tuple, size: tuple, tilt: float, material: dict) -> dict:
    return {"name": name, "center": center, "size": size, "tilt": tilt, "material": material}


def tilt_x(vector: tuple, angle: float) -> tuple:
    """Dreht um die X-Achse; positiver Winkel hebt +y nach oben (Dach steigt nach hinten)."""
    x, y, z = vector
    c, s = math.cos(angle), math.sin(angle)
    return (x, y * c - z * s, y * s + z * c)


def to_gltf(vector: tuple, scale: float = 1 / 1000) -> tuple:
    """FreeCAD (mm, Z oben) → glTF (m, Y oben). Eine Drehung, die Umlaufrichtung bleibt."""
    x, y, z = vector
    return (x * scale, z * scale, -y * scale)


def box_mesh(part: dict) -> tuple[list, list, list]:
    """24 Ecken (je Fläche eigene Normale) und 36 Indizes, relativ zum Mittelpunkt."""
    half = [s / 2 for s in part["size"]]
    positions, normals, indices = [], [], []
    for axis in range(3):
        for sign in (1, -1):
            normal = [0, 0, 0]
            normal[axis] = sign
            # Tangenten u, v mit u × v = normal, damit die Dreiecke gegen den Uhrzeigersinn laufen.
            u_axis, v_axis = (axis + 1) % 3, (axis + 2) % 3
            u, v = [0, 0, 0], [0, 0, 0]
            u[u_axis] = sign * half[u_axis]
            v[v_axis] = half[v_axis]
            start = len(positions)
            for du, dv in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                corner = [normal[i] * half[i] + du * u[i] + dv * v[i] for i in range(3)]
                positions.append(to_gltf(tilt_x(corner, part["tilt"])))
                normals.append(to_gltf(tilt_x(normal, part["tilt"]), scale=1))
            indices += [start, start + 1, start + 2, start, start + 2, start + 3]
    return positions, normals, indices


# --- glTF / GLB schreiben --------------------------------------------------------


def build_glb() -> bytes:
    parts = carport_parts()
    materials = [WOOD, ROOF]
    gltf = {
        "asset": {"version": "2.0", "generator": "TimberTalk scripts/make_demo_glb.py"},
        "scene": 0,
        "scenes": [{"name": "Carport Demo", "nodes": [0]}],
        "nodes": [{"name": "Carport (Demo)", "children": list(range(1, len(parts) + 1))}],
        "meshes": [],
        "materials": [
            {"name": m["name"], "pbrMetallicRoughness": {"baseColorFactor": m["color"], "metallicFactor": 0.0, "roughnessFactor": 0.8}}
            for m in materials
        ],
        "accessors": [],
        "bufferViews": [],
        "buffers": [],
    }
    binary = bytearray()

    def add_view(data: bytes, target: int) -> int:
        while len(binary) % 4:
            binary.append(0)
        gltf["bufferViews"].append({"buffer": 0, "byteOffset": len(binary), "byteLength": len(data), "target": target})
        binary.extend(data)
        return len(gltf["bufferViews"]) - 1

    def add_accessor(view: int, component: int, count: int, kind: str, **extra) -> int:
        gltf["accessors"].append({"bufferView": view, "componentType": component, "count": count, "type": kind, **extra})
        return len(gltf["accessors"]) - 1

    for part in parts:
        positions, normals, indices = box_mesh(part)
        # Erst auf float32 runden, dann min/max daraus bilden (muss exakt passen).
        positions = [struct.unpack("<3f", struct.pack("<3f", *p)) for p in positions]
        position_data = b"".join(struct.pack("<3f", *p) for p in positions)
        normal_data = b"".join(struct.pack("<3f", *n) for n in normals)
        index_data = struct.pack(f"<{len(indices)}H", *indices)
        array_buffer, element_buffer, float32, uint16 = 34962, 34963, 5126, 5123
        position = add_accessor(
            add_view(position_data, array_buffer), float32, len(positions), "VEC3",
            min=[min(p[i] for p in positions) for i in range(3)], max=[max(p[i] for p in positions) for i in range(3)],
        )
        normal = add_accessor(add_view(normal_data, array_buffer), float32, len(normals), "VEC3")
        index = add_accessor(add_view(index_data, element_buffer), uint16, len(indices), "SCALAR")
        gltf["meshes"].append(
            {
                "name": part["name"],
                "primitives": [
                    {"attributes": {"POSITION": position, "NORMAL": normal}, "indices": index,
                     "material": materials.index(part["material"])}
                ],
            }
        )
        translation = [round(value, 6) for value in to_gltf(part["center"])]
        gltf["nodes"].append({"name": part["name"], "mesh": len(gltf["meshes"]) - 1, "translation": translation})

    while len(binary) % 4:
        binary.append(0)
    gltf["buffers"].append({"byteLength": len(binary)})

    json_chunk = json.dumps(gltf, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    json_chunk += b" " * (-len(json_chunk) % 4)
    total = 12 + 8 + len(json_chunk) + 8 + len(binary)
    return b"".join(
        [
            struct.pack("<4sII", b"glTF", 2, total),
            struct.pack("<I4s", len(json_chunk), b"JSON"),
            json_chunk,
            struct.pack("<I4s", len(binary), b"BIN\0"),
            bytes(binary),
        ]
    )


def main() -> None:
    data = build_glb()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_bytes(data)
    print(f"{OUTPUT} geschrieben ({len(data)} Bytes)")


if __name__ == "__main__":
    main()
