"""Wunsch am Carport: KI fragen, Entscheidung prüfen, ausführen lassen."""

import json
from pathlib import Path

from sqlmodel import Session, col, select

from timbertalk_cad.errors import problem
from timbertalk_cad.features.assistant import asking, providers
from timbertalk_cad.features.assistant import service as assistant
from timbertalk_cad.features.assistant.decision import DECISION_SCHEMA, parse_decision
from timbertalk_cad.features.designs import changes, service
from timbertalk_cad.features.designs.models import DECISION_FORM, DECISION_FREE, CadDesign, CadDesignChange
from timbertalk_cad.features.designs.rules import term
from timbertalk_cad.features.usage import recording

SYSTEM_FILE = Path(asking.__file__).resolve().parent / "systemtext_carport.md"
MAX_HISTORY = 10
INVALID_TEXT = "Die KI hat keine Änderung gefunden, die zum Carport passt. Bitte beschreiben Sie den Wunsch genauer oder wählen Sie eine andere KI."


def describe_nodes(tree: dict, stored: dict[str, dict], visible_nodes: list[str]) -> list[dict]:
    """Alle Knoten aus der Datenbank mit ihrem aktuellen Wert, für die KI."""
    result = []
    for node in tree["nodes"]:
        entry = {
            "id": node["id"], "begriff": term(node), "frage": node["question_de"], "einheit": node["unit"],
            "wert": stored[node["id"]]["value"] if node["id"] in stored else None,
            "gefragt": node["asked"],
            # Nicht gefragte Werte zählen immer.
            "sichtbar": not node["asked"] or node["id"] in visible_nodes,
        }
        if node["options"]:
            entry["auswahl"] = [
                {"wert": option["value"], "text": option["label_de"], "cad_supported": option["cad_supported"]}
                for option in node["options"]
            ]
        if node["cad_supported_values"]:
            entry["cad_baut_nur"] = node["cad_supported_values"]
        result.append(entry)
    return result


def history(session: Session, design: CadDesign) -> list[dict]:
    """Die letzten Änderungen als Paare aus Nutzer und Antwort."""
    rows = session.exec(
        select(CadDesignChange).where(CadDesignChange.design_pk == design.id)
        .order_by(col(CadDesignChange.id).desc()).limit(MAX_HISTORY)
    ).all()
    messages = []
    for change in reversed(rows):
        note = " (Vom Nutzer rückgängig gemacht.)" if change.undone_at else ""
        messages += [{"role": "user", "content": assistant.wish(change.text, change.part_name)},
                     {"role": "assistant", "content": change.message + note}]
    return messages


def question(session: Session, design: CadDesign, tree: dict, build: dict, text: str, part: dict | None) -> list[dict]:
    """Verlauf und neuer Wunsch mit allem, was die KI zum Entscheiden braucht."""
    def as_json(value) -> str:
        return json.dumps(value, ensure_ascii=False)

    visible = service.check_design(session, design, tree)["visible_nodes"]
    lines = [assistant.wish(text, part["name"] if part else None)]
    if part:
        shown = {key: part[key] for key in ("name", "bauteil", "material", "breite_mm", "hoehe_mm", "laenge_mm")}
        lines.append(f"Angeklicktes Bauteil (JSON):\n{as_json(shown)}")
    lines += [
        f"Knoten des Fragebogens (JSON):\n{as_json(describe_nodes(tree, changes.stored_values(session, design, tree), visible))}",
        f"Stückliste des gebauten Carports (JSON):\n{as_json(build['bom'])}",
        f"Kennwerte des gebauten Carports (JSON):\n{as_json(build['kennwerte'])}",
    ]
    return [*history(session, design), {"role": "user", "content": "\n\n".join(lines)}]


def change_design(session: Session, design: CadDesign, text: str, model_id: str, part_name: str | None) -> tuple[int, dict]:
    """Fragt die KI, prüft ihre Entscheidung mit den Regeln des Fragebogens und führt sie aus. Baut nicht."""
    text = text.strip()
    invalid = assistant.text_problem(text)
    if invalid:
        return 422, {"errors": [invalid]}
    build = service.load_build(design)
    if not build or not build["ok"]:
        return 409, {"errors": [problem(None, "not_built", "Bitte bauen Sie das Modell zuerst. Ändern lässt sich nur ein gebauter Carport.")]}
    if "parts" not in build:
        return 409, {"errors": [problem(None, "not_built", "Bitte bauen Sie das Modell einmal neu, um Bauteile zu ändern.")]}
    part = next((part for part in build["parts"] if part["name"] == part_name), None)
    if part_name is not None and part is None:
        return 422, {"errors": [assistant.part_unknown(part_name)]}

    tree = service.design_tree(session, design)
    stored = changes.stored_values(session, design, tree)
    parts, too_big = changes.free_parts(build["parts"])

    def parse(answer_text: str) -> tuple[dict | None, list[str]]:
        answer, problems = parse_decision(answer_text)
        if answer is None:
            return None, problems
        values = {}
        if answer["entscheidung"] == DECISION_FORM:
            values, problems = changes.check_values(tree, stored, [(v["knoten"], v["wert"]) for v in answer["werte"]])
        elif answer["entscheidung"] == DECISION_FREE and too_big:
            problems = ["Dieser Carport lässt sich nicht als freies Modell übernehmen.", *too_big]
        return (None, problems) if problems else ({**answer, "values": values}, [])

    design_id, seen = design.id, design.updated_at
    try:
        entry = providers.find_model(model_id)
        messages = question(session, design, tree, build, text, part)
        # Lesetransaktion beenden: Die KI braucht bis zu vier Minuten.
        session.rollback()
        answer, sent, received = asking.ask(
            entry, messages, system_file=SYSTEM_FILE, schema=DECISION_SCHEMA, parse=parse, invalid_text=INVALID_TEXT,
            on_usage=recording.recorder(CadDesign, design_id))
    except providers.AiError as error:
        return error.status, {"errors": [problem(None, error.code, error.meldung)]}
    return changes.save_change(
        session, design, seen, text=text, part_name=part_name, decision=answer["entscheidung"],
        message=answer["nachricht"], values=answer["values"], parts=parts,
        model_id=entry["id"], input_tokens=sent, output_tokens=received,
    )
