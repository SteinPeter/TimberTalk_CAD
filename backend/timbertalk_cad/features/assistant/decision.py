"""Entscheidung der KI zu einem Wunsch am Carport: Schema und Prüfung der Form.

Ob die Werte erlaubt sind, prüfen die Regeln des Fragebogens (designs/changes.py).
"""

from timbertalk_cad.cad.run_job import parse_job_text
from timbertalk_cad.features.assistant.answer import TEXT, is_storable, object_schema
from timbertalk_cad.features.designs.models import DECISION_FORM, DECISION_FREE, DECISION_QUESTION

DECISIONS = (DECISION_FORM, DECISION_FREE, DECISION_QUESTION)
VALUE = object_schema({"knoten": TEXT, "wert": TEXT})
DECISION_SCHEMA = object_schema({
    "entscheidung": {"type": "string", "enum": list(DECISIONS)},
    "nachricht": TEXT,
    "werte": {"type": "array", "items": VALUE},
})


def _is_value(value) -> bool:
    return isinstance(value, dict) and set(value) == set(VALUE["required"]) and all(is_storable(v) for v in value.values())


def parse_decision(text: str) -> tuple[dict | None, list[str]]:
    """Prüft die Form. Ergebnis: ({entscheidung, nachricht, werte}, []) oder (None, Verstöße)."""
    try:
        answer = parse_job_text(text)
    except (ValueError, RecursionError) as exc:
        return None, [f"Die Antwort ist kein gültiges JSON: {exc}"]
    if not isinstance(answer, dict) or set(answer) != set(DECISION_SCHEMA["required"]):
        return None, ["Die Antwort muss ein JSON-Objekt mit genau den Feldern entscheidung, nachricht und werte sein."]
    problems = []
    if answer["entscheidung"] not in DECISIONS:
        problems.append(f"entscheidung muss einer der Werte {', '.join(DECISIONS)} sein.")
    if not is_storable(answer["nachricht"]) or not answer["nachricht"].strip():
        problems.append("nachricht muss ein nicht leerer Text sein.")
    if not isinstance(answer["werte"], list) or not all(_is_value(value) for value in answer["werte"]):
        problems.append("werte muss eine Liste aus Objekten mit genau den Texten knoten und wert sein.")
    elif answer["werte"] and answer["entscheidung"] != DECISION_FORM:
        problems.append(f"werte darf nur bei {DECISION_FORM} gefüllt sein.")
    if problems:
        return None, problems
    return {**answer, "nachricht": answer["nachricht"].strip()}, []
