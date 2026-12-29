"""Hinweise und Fehler beim Lesen freier Modelle, mit nachgebauten Formen."""

from decimal import Decimal
from types import SimpleNamespace

from timbertalk_cad.cad import read_parts
from timbertalk_cad.cad.test_supports import BAD, box_of, frame, model, post, purlin


SUPPORT_CHECKS = ["auf_dem_boden", "auflager", "auflageflaeche"]


class Shape:
    """Achsparalleler Quader mit den Funktionen, die read_parts von FreeCAD nutzt."""

    def __init__(self, low, high):
        self.low, self.high = low, high
        self.BoundBox = SimpleNamespace(**{f"{axis}Min": v for axis, v in zip("XYZ", low)},
                                        **{f"{axis}Max": v for axis, v in zip("XYZ", high)})
        self.Volume = (high[0] - low[0]) * (high[1] - low[1]) * (high[2] - low[2])

    def common(self, other):
        low = [max(a, b) for a, b in zip(self.low, other.low)]
        return Shape(low, [max(l, min(a, b)) for l, a, b in zip(low, self.high, other.high)])

    def distToShape(self, other):
        gaps = [max(0, a - d, c - b) for a, b, c, d in zip(self.low, self.high, other.low, other.high)]
        return (sum(gap * gap for gap in gaps) ** 0.5,)


def part(label, low, high):
    shape = Shape(low, high)
    return {"label": label, "shape": shape, "volume_mm3": Decimal(shape.Volume)}


def cubes(*positions):
    return [part(f"T{n}", (x, 0, 0), (x + 100, 100, 100)) for n, x in enumerate(positions, start=1)]


def test_one_millimetre_gap_is_connected():
    assert read_parts.compare_parts(cubes(0, 101, 202)) == ([], [], True)
    assert read_parts.compare_parts(cubes(0, 101, 203))[0] == ["T3"]


def test_overlap_only_above_ten_percent():
    assert read_parts.compare_parts(cubes(0, 90))[1] == []
    assert read_parts.compare_parts(cubes(0, 89))[1] == [("T1", "T2")]


def test_hints_name_at_most_ten():
    connected, separate = read_parts.make_hints(cubes(0, 100, *range(1000, 13000, 1000)))
    assert connected["ok"] is False and separate["ok"] is True
    assert connected["meldung"].endswith("T12 und 2 weitere.")


def test_no_time_left_is_reported_not_hidden():
    clock = iter([0] + [100] * 10).__next__
    assert read_parts.compare_parts(cubes(0, 50), clock=clock)[2] is False


def test_failing_geometry_does_not_abort(monkeypatch):
    def broken(self, other):
        raise RuntimeError("BRep")

    monkeypatch.setattr(Shape, "distToShape", broken)
    assert [check["ok"] for check in read_parts.make_hints(cubes(0, 100))] == [False, False]


# --- Auflager ---------------------------------------------------------------------


def messages(parts):
    """Meldungen der drei Lageprüfungen; None = in Ordnung."""
    checks = read_parts.make_support_hints(model(parts))
    assert [check["id"] for check in checks] == SUPPORT_CHECKS
    return [None if check["ok"] else check["meldung"] for check in checks]


def test_good_frame_has_no_support_hint():
    assert messages(frame()) == [None, None, None]


def test_model_above_and_below_ground():
    floating = [post(1, 60, top=2700, bottom=500), post(2, 2940, top=2700, bottom=500), purlin(bottom=2700)]
    assert messages(floating) == ["Das Modell schwebt: Der tiefste Punkt liegt 500 mm über dem Boden.", None, None]
    sunk = [post(1, 60, bottom=-60), post(2, 2940), purlin()]
    assert messages(sunk) == ["Das Modell reicht 60 mm unter den Boden.", None, None]


def test_missing_support_names_part_and_reason():
    parts, _, _ = BAD["Endpfosten 50 mm zu kurz"]
    assert messages(parts) == [
        None, "Ohne ausreichendes Auflager: Pfosten 2 (endet 50 mm unter Pfette 1), Pfette 1 (nur an einer Stelle).", None]


def test_edge_support_names_both_parts():
    parts, _, _ = BAD["Pfette nur an der Kante"]
    assert messages(parts) == [None, None, "Nur an der Kante aufgelegt: Pfette 1 auf Pfosten 1, Pfosten 2."]


def test_support_hints_name_at_most_ten():
    parts = [post(n, 1000 * n, bottom=0 if n == 0 else 500) for n in range(13)]
    assert messages(parts)[1].endswith("Pfosten 10 (steht auf nichts) und 2 weitere.")


def test_failing_calculation_is_a_hint():
    box = {**box_of(purlin()), "axes": None}
    checks = read_parts.make_support_hints([{"label": "Pfette 1", "box": box}])
    assert [check["id"] for check in checks] == SUPPORT_CHECKS
    assert not any(check["ok"] for check in checks)
    assert all(check["meldung"].endswith("konnte nicht geprüft werden.") for check in checks)
