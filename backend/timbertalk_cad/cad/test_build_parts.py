"""Lage und Prüfung der Bauteilliste, ohne FreeCAD."""

import itertools
import math

import pytest

from timbertalk_cad.cad.build_parts import part_axes, part_corner, part_problems
from timbertalk_cad.conftest import make_part, terrace_parts


def outer_size(start, end, width, height, roll=0):
    """Außenmaße aus den acht Ecken der Box, wie build_model sie platziert."""
    length, ex, ey, ez = part_axes(start, end, roll)
    corner = part_corner(start, width, height, ey, ez)
    points = [
        [c + a * x + b * y + d * z for c, x, y, z in zip(corner, ex, ey, ez)]
        for a, b, d in itertools.product((0, length), (0, width), (0, height))
    ]
    return length, [(min(axis), max(axis)) for axis in zip(*points)]


@pytest.mark.parametrize("start, end, roll, expected", [
    # senkrecht: Breite entlang X, Höhe entlang Y
    ((0, 0, 0), (0, 0, 2000), 0, [(-40, 40), (-80, 80), (0, 2000)]),
    # waagerecht entlang X und Y: Höhe steht hoch
    ((0, 0, 0), (3000, 0, 0), 0, [(0, 3000), (-40, 40), (-80, 80)]),
    ((0, 0, 0), (0, 3000, 0), 0, [(-40, 40), (0, 3000), (-80, 80)]),
    # um 90° gedreht: Breite steht hoch
    ((0, 0, 0), (3000, 0, 0), 90, [(0, 3000), (-80, 80), (-40, 40)]),
])
def test_position(start, end, roll, expected):
    length, size = outer_size(start, end, 80, 160, roll)
    assert length == pytest.approx(math.dist(start, end))
    for axis, wanted in zip(size, expected):
        assert axis == pytest.approx(wanted)


def test_sloped_part_keeps_width_level():
    length, size = outer_size((0, 0, 0), (0, 3000, 3000), 80, 160)
    assert length == pytest.approx(3000 * math.sqrt(2))
    assert size[0] == pytest.approx((-40, 40))
    reach = 80 / math.sqrt(2)
    assert size[1] == pytest.approx((-reach, 3000 + reach))
    assert size[2] == pytest.approx((-reach, 3000 + reach))


@pytest.mark.parametrize("roll", [0, 30, -180])
@pytest.mark.parametrize("end", [(0, 0, -500), (300, -200, 700), (0, -900, 0)])
def test_axes_are_right_handed(end, roll):
    _, ex, ey, ez = part_axes((0, 0, 0), end, roll)
    cross = [ex[1] * ey[2] - ex[2] * ey[1], ex[2] * ey[0] - ex[0] * ey[2], ex[0] * ey[1] - ex[1] * ey[0]]
    assert cross == pytest.approx(ez)
    assert math.hypot(*ez) == pytest.approx(1)


def test_valid_parts():
    assert part_problems(terrace_parts()) == []
    edge = make_part("x" * 40, (-30000, 30000, 0), (0, 0, 0), (1, 30000), roll=-180)
    assert part_problems([edge]) == []


@pytest.mark.parametrize("changes, message", [
    ({"name": " "}, "name"),
    ({"name": "x" * 41}, "name"),
    ({"bauteil": "a\nb"}, "bauteil"),
    ({"material": "Holz\u202e"}, "material"),
    ({"material": "\ud800"}, "material"),
    ({"material": None}, "material"),
    ({"breite_mm": 0}, "breite_mm"),
    ({"breite_mm": True}, "breite_mm"),
    ({"hoehe_mm": 30001}, "hoehe_mm"),
    ({"hoehe_mm": 80.5}, "hoehe_mm"),
    ({"hoehe_mm": "80"}, "hoehe_mm"),
    ({"start": {"x": -30001, "y": 0, "z": 0}}, "start.x"),
    ({"ende": {"x": 0, "y": 0, "z": 30001}}, "ende.z"),
    ({"ende": {"x": 0, "y": 0}}, "ende: Es fehlt z"),
    ({"ende": [0, 0, 1]}, "ende muss ein JSON-Objekt"),
    ({"ende": {"x": 0, "y": 0, "z": 0}}, "keine Länge"),
    ({"drehung_grad": 181}, "drehung_grad"),
    ({"drehung_grad": -181}, "drehung_grad"),
    ({"pfad": "/etc"}, "Erlaubt sind nur"),
])
def test_invalid_part(changes, message):
    problems = part_problems([{**make_part("A", (0, 0, 0), (0, 0, 1000)), **changes}])
    assert len(problems) == 1
    assert message in problems[0]


def test_invalid_lists():
    part = make_part("A", (0, 0, 0), (0, 0, 1000))
    assert "mehrfach" in part_problems([part, {**part, "name": "A "}])[0]
    assert "höchstens 200" in part_problems([part] * 201)[0]
    assert part_problems({"teile": []}) and part_problems(["Pfosten"])
    missing = dict(part)
    del missing["ende"]
    assert "Es fehlt ende" in part_problems([missing])[0]
