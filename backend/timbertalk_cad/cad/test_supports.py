"""Berührungen und Auflager freier Modelle: gute und schlechte Konstruktionen, ohne FreeCAD."""

import math
import random
import time

import pytest

from timbertalk_cad.cad import build_parts, supports
from timbertalk_cad.conftest import make_part, terrace_parts


def box_of(part):
    """Quader eines Bauteils aus der Bauteilliste, wie build_parts.build_model() ihn baut."""
    start, end = ([part[field][axis] for axis in "xyz"] for field in ("start", "ende"))
    length, ex, ey, ez = build_parts.part_axes(start, end, part["drehung_grad"])
    width, height = part["breite_mm"], part["hoehe_mm"]
    return {"corner": build_parts.part_corner(start, width, height, ey, ez), "axes": [ex, ey, ez],
            "sizes": [length, width, height]}


def model(parts):
    return [{"label": part["name"], "box": box_of(part)} for part in parts]


def touch(a, b):
    return supports.find_contact(box_of(a), box_of(b))


# --- Bauteile ---------------------------------------------------------------------


def post(number, x, y=0, top=2200, bottom=0):
    return make_part(f"Pfosten {number}", (x, y, bottom), (x, y, top), (120, 120), "Pfosten")


def purlin(number=1, x0=0, x1=3000, y=0, bottom=2200, section=(120, 200)):
    z = bottom + section[1] // 2
    return make_part(f"Pfette {number}", (x0, y, z), (x1, y, z), section, "Pfette")


def frame():
    """Das Beispiel aus systemtext.md."""
    return [post(1, 60), post(2, 2940), purlin()]


def braces(x, y=0, top=2200, reach=600):
    return [make_part(f"Kopfband {side}", (x + sign * 60, y, top - reach + 60), (x + sign * reach, y, top), (80, 100), "Kopfband")
            for side, sign in (("links", -1), ("rechts", 1))]


def flat_roof(rafter_x=(40, 1000, 2000, 2960)):
    """Zwei Rahmen mit liegenden Sparren 80 × 160, Oberkante 2560."""
    parts = [post(1, 60), post(2, 2940), post(3, 60, 3000), post(4, 2940, 3000), purlin(1), purlin(2, y=3000)]
    return parts + [make_part(f"Sparren {n}", (x, -300, 2480), (x, 3300, 2480), (80, 160), "Sparren")
                    for n, x in enumerate(rafter_x, start=1)]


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


GOOD = {
    "Rahmen": frame(),
    "Terrassendach": terrace_parts(),
    "ein Pfosten mit zwei Kopfbändern": [post(1, 1500), purlin(), *braces(1500)],
    "Pfosten von zwei Fußstreben gehalten": [
        *frame(), post(3, 1500, bottom=300),
        *(make_part(f"Strebe {n}", (1500 + sign * 860, 0, 36), (1500 + sign * 60, 0, 836), (80, 100))
          for n, sign in enumerate((-1, 1)))],
    "1 m Überstand auf beiden Seiten": [post(1, 1060), post(2, 3940), purlin(x1=5000)],
    "Riegel zwischen zwei Pfosten": [*frame(), make_part("Riegel", (120, 0, 1000), (2880, 0, 1000), (80, 120))],
    "Zange seitlich angesetzt": [*frame(), make_part("Zange", (0, 90, 1500), (3000, 90, 1500), (60, 160))],
    "Flachdach, Platte längs": [*flat_roof(), make_part("Platte", (1500, -300, 2571), (1500, 3300, 2571), (3000, 22))],
    "Flachdach, Platte quer": [*flat_roof(), make_part("Platte", (0, 1500, 2571), (3000, 1500, 2571), (3600, 22))],
    "Flachdach mit Latten": [*flat_roof(), *(make_part(f"Latte {n}", (0, y, 2575), (3000, y, 2575), (50, 30))
                                             for n, y in enumerate(range(-200, 3300, 400)))],
    "senkrechte Schalung": [
        *frame(), *(make_part(f"Riegel {n}", (120, 0, z), (2880, 0, z), (120, 80)) for n, z in enumerate((500, 1700))),
        *(make_part(f"Brett {n}", (x, 72, 100), (x, 72, 2150), (140, 24)) for n, x in enumerate(range(200, 2800, 150)))],
    "Schwelle auf dem Boden": [make_part("Schwelle", (0, 0, 50), (3000, 0, 50))],
    "Balken stecken auf gleicher Höhe ineinander": [
        *frame(), post(3, 1500, -1500), make_part("Querbalken", (1500, -1560, 2300), (1500, 1000, 2300), (120, 200))],
    **{f"Satteldach {degrees}°": gable_roof(degrees) for degrees in (10, 22, 35, 45, 55)},
    **{f"Satteldach {degrees}° ohne Firstpfette": gable_roof(degrees, ridge=False) for degrees in (10, 22, 35, 45, 55)},
}

ONE = "nur an einer Stelle"
SHORT_FRAME = [post(1, 60), post(2, 2940), post(3, 1500, top=2170), purlin()]
BAD = {  # Name: (Bauteile, unheld, edge_only)
    "Pfette 6 m auf einem Pfosten": ([post(1, 60), purlin(x1=6000)], {"Pfette 1": ONE}, {}),
    "dieselbe mit Sparren obendrauf": (
        [post(1, 60), purlin(x1=6000), post(2, 60, 3000), post(3, 5940, 3000), purlin(2, x1=6000, y=3000),
         *(make_part(f"Sparren {n}", (x, -300, 2480), (x, 3300, 2480), (80, 160)) for n, x in enumerate((40, 3000, 5960)))],
        {"Pfette 1": ONE}, {}),
    "ein Pfosten mittig ohne Kopfbänder": ([post(1, 1500), purlin()], {"Pfette 1": ONE}, {}),
    "Pfette nur an der Kante": (
        [post(1, 60), post(2, 2940), purlin(y=120)], {}, {"Pfette 1": ["Pfosten 1", "Pfosten 2"]}),
    "Pfette mit 10 mm Auflage": (
        [post(1, 60), post(2, 2940), purlin(y=110)], {}, {"Pfette 1": ["Pfosten 1", "Pfosten 2"]}),
    "mittlerer Pfosten 50 mm über dem Boden": (
        [post(1, 60), post(2, 2940), post(3, 1500, bottom=50), purlin()], {"Pfosten 3": "steht auf nichts"}, {}),
    "schwebender Pfosten mit zwei Kopfbändern": (
        [post(1, 60), post(2, 2940), post(3, 1500, bottom=50), purlin(), *braces(1500)],
        {"Pfosten 3": "steht auf nichts"}, {}),
    "schwebender Pfosten mit steilen Kopfbändern": (
        [post(1, 60), post(2, 2940), post(3, 1500, bottom=50), purlin(),
         *(make_part(f"Kopfband {n}", (1500 + sign * 60, 0, 1300), (1500 + sign * 400, 0, 2200), (80, 100))
           for n, sign in enumerate((-1, 1)))],
        {"Pfosten 3": "steht auf nichts"}, {}),
    "schwebender Eckpfosten im Terrassendach": (
        [{**part, "start": {**part["start"], "z": 50}} if part["name"] == "Pfosten vorne 1" else part for part in terrace_parts()],
        {"Pfosten vorne 1": "steht auf nichts"}, {}),
    "Pfosten 30 mm zu kurz": (SHORT_FRAME, {"Pfosten 3": "endet 30 mm unter Pfette 1"}, {}),
    "Endpfosten 50 mm zu kurz": (
        [post(1, 60), post(2, 2940, top=2150), purlin()],
        {"Pfette 1": ONE, "Pfosten 2": "endet 50 mm unter Pfette 1"}, {}),
    "Dachplatte auf einem Sparren": (
        [*flat_roof((1500,)), make_part("Platte", (1500, -300, 2571), (1500, 3300, 2571), (3000, 22))],
        {"Platte": ONE}, {}),
    "beide Pfosten auf einer Seite": (
        [post(1, 60), post(2, 1000), purlin(x1=6000)], {"Pfette 1": "Auflager nur auf einer Seite der Mitte"}, {}),
    "Balken schwebt neben dem Rahmen": (
        [*frame(), make_part("Balken", (0, 900, 1000), (3000, 900, 1000))], {"Balken": "ohne Auflager"}, {}),
}


@pytest.mark.parametrize("name", GOOD)
def test_good_construction_has_no_findings(name):
    assert supports.check_model(model(GOOD[name])) == {"lowest": pytest.approx(0), "unheld": {}, "edge_only": {}}


@pytest.mark.parametrize("name", BAD)
def test_bad_construction_is_found(name):
    parts, unheld, edge_only = BAD[name]
    found = supports.check_model(model(parts))
    assert found == {"lowest": pytest.approx(0), "unheld": unheld, "edge_only": edge_only}


def test_floating_frame_is_reported_once():
    parts = [post(1, 60, top=2700, bottom=500), post(2, 2940, top=2700, bottom=500), purlin(bottom=2700)]
    assert supports.check_model(model(parts)) == {"lowest": pytest.approx(500), "unheld": {}, "edge_only": {}}


def turned(parts, degrees):
    """Das ganze Modell um die Z-Achse gedreht und verschoben."""
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))

    def turn(v):
        return [c * v[0] - s * v[1], s * v[0] + c * v[1], v[2]]

    return [{"label": part["label"], "box": {
        "corner": [a + b for a, b in zip(turn(part["box"]["corner"]), (1234.5, -987.6, 0))],
        "axes": [turn(axis) for axis in part["box"]["axes"]], "sizes": part["box"]["sizes"],
    }} for part in parts]


@pytest.mark.parametrize("parts", [*GOOD.values(), *(case[0] for case in BAD.values())], ids=[*GOOD, *BAD])
def test_turned_and_shuffled_models_give_the_same_result(parts):
    parts = model(parts)
    expected = supports.check_model(parts)
    shuffled = random.Random(1).sample(parts, len(parts))
    for other in (parts[::-1], shuffled, turned(parts, 90), turned(parts, 33), turned(parts[::-1], 211)):
        found = supports.check_model(other)
        assert found["lowest"] == pytest.approx(expected["lowest"])
        assert found["unheld"] == expected["unheld"]
        assert {name: sorted(names) for name, names in found["edge_only"].items()} == expected["edge_only"]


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


def test_200_parts_take_less_than_five_seconds():
    parts = []
    for number in range(12):
        for part in terrace_parts():
            start, end = ({**part[key], "y": part[key]["y"] + 3600 * (number - 6)} for key in ("start", "ende"))
            parts.append({**part, "name": f"{part['name']} / {number}", "start": start, "ende": end})
    parts += [make_part(f"Schwelle {n}", (5000 + 200 * n, 0, 50), (5000 + 200 * n, 4000, 50)) for n in range(8)]
    assert len(parts) == 200
    begin = time.perf_counter()
    found = supports.check_model(model(parts))
    assert time.perf_counter() - begin < 5
    assert (found["unheld"], found["edge_only"]) == ({}, {})
