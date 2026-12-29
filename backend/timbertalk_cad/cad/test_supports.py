"""Berührungen und Auflager freier Modelle: gute und schlechte Konstruktionen, ohne FreeCAD."""

import math

import pytest

from timbertalk_cad.cad import build_parts, supports
from timbertalk_cad.conftest import make_part


def box_of(part):
    """Quader eines Bauteils aus der Bauteilliste, wie build_parts.build_model() ihn baut."""
    start, end = ([part[field][axis] for axis in "xyz"] for field in ("start", "ende"))
    length, ex, ey, ez = build_parts.part_axes(start, end, part["drehung_grad"])
    width, height = part["breite_mm"], part["hoehe_mm"]
    return {"corner": build_parts.part_corner(start, width, height, ey, ez), "axes": [ex, ey, ez],
            "sizes": [length, width, height]}


def touch(a, b):
    return supports.find_contact(box_of(a), box_of(b))


# --- Bauteile ---------------------------------------------------------------------


def post(number, x, y=0, top=2200, bottom=0):
    return make_part(f"Pfosten {number}", (x, y, bottom), (x, y, top), (120, 120), "Pfosten")


def purlin(number=1, x0=0, x1=3000, y=0, bottom=2200, section=(120, 200)):
    z = bottom + section[1] // 2
    return make_part(f"Pfette {number}", (x0, y, z), (x1, y, z), section, "Pfette")


def gable_roof(degrees, ridge=True):
    """Satteldach quer zu Y. Die Sparren berühren die Pfetten nur in einer Linie, es gibt keine Kerven."""
    pitch = math.radians(degrees)
    rise = round(2000 * math.tan(pitch))
    parts = [post(1, 60, -2000), post(2, 2940, -2000), post(3, 60, 2000), post(4, 2940, 2000),
             purlin(1, y=-2000), purlin(2, y=2000)]
    if ridge:
        parts += [post(5, 60, 0, 2200 + rise), post(6, 2940, 0, 2200 + rise), purlin(3, y=0, bottom=2200 + rise)]

    def on_axis(y):  # Mittelachse des linken Sparrens: Unterseite durch die äußere Oberkante der Pfette
        return 2400 + (y + 2060) * math.tan(pitch) + 80 / math.cos(pitch)

    for number, x in enumerate((40, 1000, 2000, 2960), start=1):
        for side, sign in (("links", 1), ("rechts", -1)):
            parts.append(make_part(f"Sparren {side} {number}", (x, sign * -2400, round(on_axis(-2400))),
                                   (x, 0, round(on_axis(0))), (80, 160), "Sparren"))
    return parts


# --- Eine einzelne Berührung --------------------------------------------------------


def test_contact_direction_size_and_place():
    contact = touch(post(1, 60), purlin())
    assert contact["normal"] == pytest.approx([0, 0, 1])  # vom ersten zum zweiten Teil
    assert contact["width"] == pytest.approx(120)
    xs = [point[0] for point in contact["points"]]
    assert (min(xs), max(xs)) == pytest.approx((0, 120), abs=supports.CONTACT_MM)


def test_two_millimetre_gap_is_contact():
    assert touch(post(1, 60, top=2198), purlin())
    assert touch(post(1, 60, top=2197), purlin()) is None


def test_edge_contact_has_no_width():
    assert touch(post(1, 60), purlin(y=120))["width"] == pytest.approx(0, abs=1e-6)


def test_sloped_rafter_has_full_width_on_purlin():
    parts = {part["name"]: part for part in gable_roof(35)}
    contact = touch(parts["Sparren links 1"], parts["Pfette 1"])
    assert contact["width"] == pytest.approx(80)
    assert contact["normal"][2] == pytest.approx(-math.cos(math.radians(35)), abs=0.001)
