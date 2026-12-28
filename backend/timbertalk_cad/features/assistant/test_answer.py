"""Prüfung der KI-Antwort und des Systemtexts."""

import json

import pytest

from timbertalk_cad.conftest import answer_text, make_part, terrace_parts
from timbertalk_cad.features.assistant.answer import SCHEMA, parse_answer
from timbertalk_cad.features.assistant.asking import SYSTEM_FILE


def test_valid_answers():
    answer, problems = parse_answer(answer_text(terrace_parts(), "Fertig."))
    assert problems == [] and answer["teile"] == terrace_parts() and answer["nachricht"] == "Fertig."
    assert parse_answer(answer_text())[0]["teile"] == []


@pytest.mark.parametrize("text", [
    "", "Gerne!", '{"titel": "x"', "[]", "null", "[" * 100000, '{"titel": "x", "nachricht": "y"}',
    '{"titel": "x", "nachricht": "y", "teile": [], "code": "import os"}',
    '{"titel": "x", "nachricht": " ", "teile": []}',
    '{"titel": 1, "nachricht": "y", "teile": []}',
    '{"titel": "x", "nachricht": "\\ud800", "teile": []}',
    '{"titel": "x", "titel": "y", "nachricht": "y", "teile": []}',
    '{"titel": "x", "nachricht": "y", "teile": null}',
    '{"titel": "x", "nachricht": "y", "teile": [NaN]}',
    answer_text([{**make_part("A", (0, 0, 0), (0, 0, 9)), "breite_mm": 80.5}]),
    answer_text([make_part("A", (0, 0, 0), (0, 0, 9))] * 2),
])
def test_invalid_answers(text):
    answer, problems = parse_answer(text)
    assert answer is None and problems


def test_schema_has_only_allowed_keywords():
    def walk(schema):
        assert set(schema) <= {"type", "properties", "required", "additionalProperties", "items"}
        if schema["type"] == "object":
            assert schema["additionalProperties"] is False
            assert schema["required"] == list(schema["properties"])
            for child in schema["properties"].values():
                walk(child)
        if schema["type"] == "array":
            walk(schema["items"])

    walk(SCHEMA)


def test_example_in_system_text_is_valid():
    text = SYSTEM_FILE.read_text(encoding="utf-8")
    example = text.split("```json\n")[1].split("```")[0]
    answer, problems = parse_answer(example)
    assert problems == []
    posts, purlin = answer["teile"][:2], answer["teile"][2]
    assert all(post["ende"]["z"] == purlin["start"]["z"] - purlin["hoehe_mm"] / 2 for post in posts)
    assert "JSON" in text and json.loads(example)
