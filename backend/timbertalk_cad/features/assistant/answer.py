"""Antwortformat der KI: Schema und Prüfung.

Das Schema hilft der KI, die Prüfung entscheidet. Grenzen stehen nicht im Schema, weil Claude
minimum, maxItems usw. mit Fehler 400 ablehnt.
"""

from timbertalk_cad.cad import build_parts
from timbertalk_cad.cad.run_job import parse_job_text

MAX_TITLE = 100


def object_schema(properties: dict) -> dict:
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


TEXT, INTEGER = {"type": "string"}, {"type": "integer"}
POINT = object_schema(dict.fromkeys(build_parts.AXES, INTEGER))
PART = object_schema({
    **dict.fromkeys(build_parts.TEXT_FIELDS, TEXT),
    **dict.fromkeys(build_parts.SECTION_FIELDS, INTEGER),
    **dict.fromkeys(build_parts.POINT_FIELDS, POINT),
    "drehung_grad": INTEGER,
})
SCHEMA = object_schema({"titel": TEXT, "nachricht": TEXT, "teile": {"type": "array", "items": PART}})


def is_storable(text) -> bool:
    """Text, den SQLite und JSON unverändert speichern: keine halben Unicode-Paare, kein Nullzeichen."""
    return isinstance(text, str) and not any(char == "\0" or "\ud800" <= char <= "\udfff" for char in text)


def parse_answer(text: str) -> tuple[dict | None, list[str]]:
    """Prüft eine Antwort. Ergebnis: ({titel, nachricht, teile}, []) oder (None, Verstöße)."""
    try:
        answer = parse_job_text(text)
    except (ValueError, RecursionError) as exc:
        return None, [f"Die Antwort ist kein gültiges JSON: {exc}"]
    if not isinstance(answer, dict) or set(answer) != set(SCHEMA["required"]):
        return None, ["Die Antwort muss ein JSON-Objekt mit genau den Feldern titel, nachricht und teile sein."]
    problems = []
    if not is_storable(answer["titel"]):
        problems.append("titel muss ein Text sein.")
    if not is_storable(answer["nachricht"]) or not answer["nachricht"].strip():
        problems.append("nachricht muss ein nicht leerer Text sein.")
    problems += build_parts.part_problems(answer["teile"])
    if problems:
        return None, problems
    return {
        "titel": answer["titel"].strip()[:MAX_TITLE],
        "nachricht": answer["nachricht"].strip(),
        "teile": answer["teile"],
    }, []
