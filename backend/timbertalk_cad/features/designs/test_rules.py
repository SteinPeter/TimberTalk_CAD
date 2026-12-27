"""Tests für die Prüfung der Antworten (reines Python, ohne Datenbank)."""

from decimal import Decimal

import pytest

from timbertalk_cad.conftest import DEMO_ONE, DEMO_TWO
from timbertalk_cad.features.designs.rules import evaluate


def answered(values: dict, confirmed: tuple = ()) -> dict:
    return {node_id: {"value": value, "confirmed": node_id in confirmed} for node_id, value in values.items()}


def codes(problems: list[dict]) -> list[tuple]:
    return [(p["node"], p["code"]) for p in problems]


def test_demo_one_parking_space_is_complete(carport):
    result = evaluate(carport, answered(DEMO_ONE))

    assert result["errors"] == []
    assert result["warnings"] == []
    assert result["complete"] is True


def test_demo_two_parking_spaces_is_complete_after_confirmation(carport):
    result = evaluate(carport, answered(DEMO_TWO, confirmed=("inner_width",)))

    assert result["errors"] == []
    assert result["complete"] is True


def test_width_for_two_spaces_needs_confirmation(carport):
    result = evaluate(carport, answered(DEMO_TWO))

    assert codes(result["errors"]) == [("inner_width", "confirmation_required")]
    assert "6200 mm" in result["errors"][0]["meldung"]
    assert result["complete"] is False


def test_invalid_option(carport):
    result = evaluate(carport, answered({**DEMO_ONE, "roof_fall_direction": "diagonal"}))

    assert codes(result["errors"]) == [("roof_fall_direction", "invalid_option")]


def test_value_below_minimum(carport):
    result = evaluate(carport, answered({**DEMO_ONE, "inner_depth": 0}))

    assert codes(result["errors"]) == [("inner_depth", "below_minimum")]
    assert result["errors"][0]["meldung"] == "Lichte Innentiefe: Der Wert muss mindestens 1 mm betragen."


def test_roof_overhang_zero_is_allowed_because_minimum_is_inclusive(carport):
    result = evaluate(carport, answered({**DEMO_ONE, "roof_overhang": 0}))

    assert result["complete"] is True


def test_maximum_is_inclusive(carport):
    carport["nodes"][3]["bounds"]["maximum"] = 6000  # inner_depth, nur im Test
    assert carport["nodes"][3]["id"] == "inner_depth"

    assert evaluate(carport, answered({**DEMO_ONE, "inner_depth": 6000}))["complete"] is True
    result = evaluate(carport, answered({**DEMO_ONE, "inner_depth": 6001}))
    assert codes(result["errors"]) == [("inner_depth", "above_maximum")]


def test_limited_width_requires_outer_max_width(carport):
    result = evaluate(carport, answered({**DEMO_ONE, "width_limit_status": "limited"}))

    assert "outer_max_width" in result["visible_nodes"]
    assert codes(result["errors"]) == [("outer_max_width", "required_missing")]


def test_outer_max_width_hidden_when_unlimited(carport):
    result = evaluate(carport, answered(DEMO_ONE))

    assert "outer_max_width" not in result["visible_nodes"]


def test_answer_on_hidden_node_does_not_count(carport):
    # ridge_direction ist nur beim Satteldach sichtbar.
    result = evaluate(carport, answered({**DEMO_ONE, "ridge_direction": "diagonal"}))

    assert "ridge_direction" not in result["visible_nodes"]
    assert result["errors"] == []  # auch ein ungültiger Wert zählt nicht
    assert codes(result["warnings"]) == [("ridge_direction", "hidden_answer_ignored")]
    assert result["complete"] is True


def test_hidden_answer_does_not_feed_conditions(carport):
    # outer_max_width ist unsichtbar → Regel outer_width_below_inner greift nicht.
    result = evaluate(carport, answered({**DEMO_ONE, "outer_max_width": 100}))

    assert codes(result["warnings"]) == [("outer_max_width", "hidden_answer_ignored")]


def test_plausibility_warning_outer_width_below_inner(carport):
    values = {**DEMO_ONE, "width_limit_status": "limited", "outer_max_width": 3000}
    result = evaluate(carport, answered(values))

    assert codes(result["warnings"]) == [(None, "outer_width_below_inner")]
    assert result["complete"] is True  # Warnungen blockieren nicht


def test_unconfirmed_width_does_not_feed_plausibility_rule(carport):
    values = {**DEMO_TWO, "width_limit_status": "limited", "outer_max_width": 6000}

    unconfirmed = evaluate(carport, answered(values))
    confirmed = evaluate(carport, answered(values, confirmed=("inner_width",)))

    assert (None, "outer_width_below_inner") not in codes(unconfirmed["warnings"])
    assert (None, "outer_width_below_inner") in codes(confirmed["warnings"])


def test_defaults_of_asked_nodes_are_only_proposals(carport):
    values = dict(DEMO_ONE)
    del values["intended_use"]  # hat default vehicle_parking

    result = evaluate(carport, answered(values))

    assert codes(result["errors"]) == [("intended_use", "required_missing")]


@pytest.mark.parametrize("value", [3200.5, "3200,5", "breit", True, None, [3200]])
def test_integer_rejects_non_integers(carport, value):
    result = evaluate(carport, answered({**DEMO_ONE, "inner_width": value}))

    assert codes(result["errors"]) == [("inner_width", "wrong_type")]


@pytest.mark.parametrize("value", ["3.000", "3,000", "3200.0", "3e3", "3_000"])
def test_integer_text_allows_only_digits(carport, value):
    # "3.000" wurde früher unbemerkt zu 3 mm.
    result = evaluate(carport, answered({**DEMO_ONE, "inner_clear_height": value}))

    assert codes(result["errors"]) == [("inner_clear_height", "wrong_type")]
    assert "ohne Punkt und Komma eingeben (in Millimeter)" in result["errors"][0]["meldung"]
    assert result["complete"] is False


@pytest.mark.parametrize("value", [3200, 3200.0, "3200", " 3200 "])
def test_integer_accepts_whole_numbers(carport, value):
    assert evaluate(carport, answered({**DEMO_ONE, "inner_width": value}))["complete"] is True


@pytest.mark.parametrize("value", [5, 5.5, "5,5", "5.5", Decimal("5.5")])
def test_number_accepts_decimals(carport, value):
    assert evaluate(carport, answered({**DEMO_ONE, "roof_pitch": value}))["complete"] is True


def test_number_rejects_nan(carport):
    result = evaluate(carport, answered({**DEMO_ONE, "roof_pitch": "NaN"}))

    assert codes(result["errors"]) == [("roof_pitch", "wrong_type")]


def test_option_not_buildable_is_warning(carport):
    values = {**DEMO_ONE, "roof_form": "gable", "ridge_direction": "along_width"}
    del values["roof_fall_direction"]

    result = evaluate(carport, answered(values))

    assert codes(result["warnings"]) == [("roof_form", "cad_not_supported")]
    assert result["complete"] is True


def test_parking_spaces_outside_cad_values_is_warning(carport):
    result = evaluate(carport, answered({**DEMO_ONE, "parking_spaces": 3}, confirmed=("inner_width",)))

    assert codes(result["warnings"]) == [("parking_spaces", "cad_not_supported")]
    assert "1 oder 2" in result["warnings"][0]["meldung"]


def test_not_asked_nodes_are_not_in_visible_nodes(carport):
    result = evaluate(carport, answered(DEMO_ONE))

    assert "rafter_width" not in result["visible_nodes"]
    assert result["visible_nodes"][0] == "intended_use"


def test_shared_alias_with_equal_values_gives_no_warning(carport):
    # post_section_width und post_section_depth teilen den cad_alias pfosten.
    result = evaluate(carport, answered({**DEMO_ONE, "post_section_width": 160, "post_section_depth": 160}))

    assert result["warnings"] == []
    assert result["complete"] is True


def test_shared_alias_with_different_values_is_warning(carport):
    # Offener Punkt 1: beide Pfostenmaße bleiben eigene Antworten; job.json kann
    # aber nur einen Wert für pfosten tragen. complete bleibt davon unberührt.
    result = evaluate(carport, answered({**DEMO_ONE, "post_section_width": 140, "post_section_depth": 160}))

    assert result["warnings"] == [
        {
            "node": "post_section_depth",
            "code": "cad_not_supported",
            "meldung": "Pfostenquerschnitt: 140 × 160 mm wird als Wunsch festgehalten, "
            "das CAD-Modell baut bisher nur gleiche Werte (z. B. 140 × 140 mm).",
        }
    ]
    assert result["complete"] is True


def test_shared_alias_rule_comes_from_the_tree(carport):
    # Keine Sonderregel für Pfosten: zwei andere Knoten mit gemeinsamem Alias
    # und eigenen Bezeichnungen werden genauso gemeldet.
    for node in carport["nodes"]:
        if node["id"] == "beam_section_height":
            node["cad_alias"] = "traeger_tiefe"
            node["terminology"]["term_de"] = "Querträgerhöhe"

    result = evaluate(carport, answered(DEMO_ONE))

    assert result["warnings"] == [
        {
            "node": "beam_section_height",
            "code": "cad_not_supported",
            "meldung": "Querträgerdicke / Querträgerhöhe: 140 × 220 mm wird als Wunsch festgehalten, "
            "das CAD-Modell baut bisher nur gleiche Werte (z. B. 140 × 140 mm).",
        }
    ]


def test_shared_alias_ignores_answers_that_do_not_count(carport):
    # Ungültiger zweiter Wert: nur der Fehler, keine zusätzliche Warnung.
    result = evaluate(carport, answered({**DEMO_ONE, "post_section_depth": 0}))

    assert codes(result["errors"]) == [("post_section_depth", "below_minimum")]
    assert result["warnings"] == []
