"""Tests für build_carport.py ohne FreeCAD: Prüfung der Werte und Sparrenanzahl."""

import json
from pathlib import Path

import pytest

from timbertalk_cad.cad import build_carport, run_job

EXAMPLES = Path(__file__).resolve().parents[3] / "docs" / "schnittstellen" / "beispiele"


def params(name="job_1_stellplatz_5grad.json", **changes):
    values = json.loads((EXAMPLES / name).read_text(encoding="utf-8"))["params"]
    values.update(changes)
    return values


def test_table_has_every_alias_once():
    aliases = [alias for alias, _, _ in build_carport.INPUT_ROWS]

    assert sorted(aliases) == sorted(run_job.PARAM_ALIASES)
    # Bedienhilfen des Makros sind weg (schnittstellen.md, Abschnitt 5, Hinweis 1).
    assert not {"breite_eins", "breite_zwei", "winkel_eins", "winkel_zwei"} & set(aliases)


def test_formulas_use_aliases_not_cells():
    for alias, _, formula in build_carport.FORMULA_ROWS:
        assert formula.startswith("="), alias
        assert "B" not in formula.replace("breite", ""), alias  # keine Zellnummern wie B7


@pytest.mark.parametrize("name", ["job_1_stellplatz_5grad.json", "job_2_stellplaetze_25grad.json"])
def test_examples_are_buildable(name):
    assert build_carport.check_values(params(name)) == []


def test_too_narrow_matches_example_message():
    example = json.loads((EXAMPLES / "result_fehler.json").read_text(encoding="utf-8"))

    errors = build_carport.check_values(params(lichte_breite=260))

    assert errors == example["errors"]


def test_width_exactly_two_posts_is_too_narrow():
    # Das Makro verlangt "größer als", nicht "größer oder gleich".
    assert build_carport.check_values(params(lichte_breite=280)) != []
    assert build_carport.check_values(params(lichte_breite=281)) == []


def test_too_shallow():
    errors = build_carport.check_values(params(lichte_tiefe=200))

    assert [e["code"] for e in errors] == ["params_invalid"]
    assert errors[0]["meldung"].startswith("Die lichte Tiefe von 200 mm")


@pytest.mark.parametrize("spaces", [0, 3])
def test_only_one_or_two_spaces(spaces):
    errors = build_carport.check_values(params(stellplaetze=spaces))

    assert [e["code"] for e in errors] == ["params_invalid"]
    assert "1 oder 2 Stellplätze" in errors[0]["meldung"]


def test_lengths_must_be_positive():
    errors = build_carport.check_values(params(sparren_abstand_max=0))

    assert [e["code"] for e in errors] == ["params_invalid"]
    assert "Sparrenabstand" in errors[0]["meldung"]


def test_overhang_may_be_zero_but_not_negative():
    assert build_carport.check_values(params(dach_ueberstand=0)) == []
    assert build_carport.check_values(params(dach_ueberstand=-1)) != []


@pytest.mark.parametrize("name, changes, expected", [
    # Rechenweg in schnittstellen.md, Abschnitt 2: 3980 mm Dachbreite → 7 Sparren.
    ("job_1_stellplatz_5grad.json", {}, 7),
    ("job_2_stellplaetze_25grad.json", {}, 12),
    # Abnahme B02: lichte_breite 3200 → 4200 ändert die Sparrenanzahl (4980 mm → 9).
    ("job_1_stellplatz_5grad.json", {"lichte_breite": 4200}, 9),
])
def test_rafter_count(name, changes, expected):
    assert build_carport.rafter_count(params(name, **changes)) == expected


def test_invalid_values_build_nothing(tmp_path):
    # Läuft ohne FreeCAD: Die Prüfung kommt vor dem Bau, es entsteht keine Datei.
    job = json.loads((EXAMPLES / "job_1_stellplatz_5grad.json").read_text(encoding="utf-8"))
    job["out_dir"] = str(tmp_path)
    job["params"]["lichte_breite"] = 260
    job_path = tmp_path / "job.json"
    job_path.write_text(json.dumps(job), encoding="utf-8")

    _, result = run_job.run(job_path, "1.1.0")

    assert result["ok"] is False
    assert [e["code"] for e in result["errors"]] == ["params_invalid"]
    assert not (tmp_path / "carport.FCStd").exists()


@pytest.mark.parametrize("angle", [-1, 90, 120])
def test_invalid_roof_pitch_rejected_before_build(angle):
    assert [error["code"] for error in build_carport.check_values(params(dachwinkel=angle))] == ["params_invalid"]
