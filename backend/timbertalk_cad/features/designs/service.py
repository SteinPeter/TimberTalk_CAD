"""Entwürfe anlegen, Antworten speichern und prüfen."""

import json
from datetime import UTC, datetime

from sqlmodel import Session, select

from timbertalk_cad.errors import problem
from timbertalk_cad.features.designs.models import SOURCE_DEFAULT, SOURCE_USER, CadAnswer, CadDesign
from timbertalk_cad.features.designs.rules import evaluate, show, term
from timbertalk_cad.features.templates.models import CadTemplate
from timbertalk_cad.features.templates.service import current_template, load_tree
from timbertalk_cad.features.templates.validation import coerce_value, value_to_text


def now() -> datetime:
    return datetime.now(UTC)


def raw_to_text(node: dict, raw) -> str:
    """Gültige Werte in Normalform, ungültige so, wie sie kamen (für die Fehlermeldung)."""
    try:
        return value_to_text(coerce_value(node["type"], raw))
    except ValueError:
        return raw if isinstance(raw, str) else json.dumps(raw, ensure_ascii=False)


def text_to_value(node: dict, text: str):
    """Gespeicherter Text → Wert für die Antwort (ungültige bleiben Text)."""
    try:
        return coerce_value(node["type"], text)
    except ValueError:
        return text


def create_design(session: Session, template_id: str) -> CadDesign | None:
    """Legt einen Entwurf zur aktuellen Revision an. None, wenn es die Vorlage nicht gibt.

    Nicht gefragte Knoten bekommen sofort ihren Standardwert (Quelle "default").
    """
    template = current_template(session, template_id)
    if template is None:
        return None
    timestamp = now()
    design = CadDesign(
        template_pk=template.id,
        template_id=template.template_id,
        template_revision=template.template_revision,
        created_at=timestamp,
        updated_at=timestamp,
    )
    session.add(design)
    session.flush()
    for node in load_tree(session, template)["nodes"]:
        if not node["asked"]:
            session.add(
                CadAnswer(
                    design_pk=design.id,
                    decision_pk=node["pk"],
                    value_text=raw_to_text(node, node["default"]),
                    source=SOURCE_DEFAULT,
                    confirmed=False,
                    updated_at=timestamp,
                )
            )
    session.commit()
    session.refresh(design)
    return design


def get_design(session: Session, design_id: int) -> CadDesign | None:
    return session.get(CadDesign, design_id)


def design_tree(session: Session, design: CadDesign) -> dict:
    # Immer der Baum der Revision des Entwurfs, nicht der aktuelle.
    return load_tree(session, session.get(CadTemplate, design.template_pk))


def stored_answers(session: Session, design: CadDesign) -> list[CadAnswer]:
    return list(session.exec(select(CadAnswer).where(CadAnswer.design_pk == design.id)))


def put_answers(session: Session, design: CadDesign, answers: dict, confirmations: list[str]) -> dict:
    """Ersetzt alle Antworten des Nutzers und gibt das Prüfergebnis zurück.

    - null als Wert = keine Antwort.
    - Unbekannte Knoten und nicht gefragte Knoten werden nicht gespeichert
      und als Fehler gemeldet (nur in dieser Antwort).
    - Ungültige Werte werden gespeichert und als Fehler gemeldet.
    - confirmations: Knoten, deren mitgesendeten Wert der Nutzer bestätigt.
    """
    tree = design_tree(session, design)
    nodes = {node["id"]: node for node in tree["nodes"]}
    request_errors = []
    new_values: dict[str, str] = {}

    for node_id, raw in answers.items():
        node = nodes.get(node_id)
        if node is None:
            request_errors.append(problem(node_id, "unknown_node", f"Die Frage „{node_id}“ gibt es in diesem Fragebogen nicht."))
        elif raw is None:
            continue
        elif not node["asked"]:
            default = coerce_value(node["type"], node["default"])
            request_errors.append(
                problem(node_id, "not_asked", f"{term(node)} wird nicht abgefragt; es gilt der Standardwert {show(node, default)}.")
            )
        else:
            new_values[node_id] = raw_to_text(node, raw)
    for node_id in dict.fromkeys(confirmations):
        if node_id not in nodes:
            request_errors.append(problem(node_id, "unknown_node", f"Die Frage „{node_id}“ gibt es in diesem Fragebogen nicht."))

    timestamp = now()
    pk_to_id = {node["pk"]: node["id"] for node in tree["nodes"]}
    existing = {pk_to_id[a.decision_pk]: a for a in stored_answers(session, design) if a.source == SOURCE_USER}
    for node_id, answer in existing.items():
        if node_id not in new_values:
            session.delete(answer)
    for node_id, text in new_values.items():
        answer = existing.get(node_id) or CadAnswer(
            design_pk=design.id, decision_pk=nodes[node_id]["pk"], source=SOURCE_USER, value_text=text, updated_at=timestamp
        )
        answer.value_text = text
        answer.confirmed = node_id in confirmations
        answer.updated_at = timestamp
        session.add(answer)
    design.updated_at = timestamp
    session.add(design)
    session.commit()
    session.refresh(design)

    result = check_design(session, design, tree)
    result["errors"] = request_errors + result["errors"]
    result["complete"] = not result["errors"]
    return result


def check_design(session: Session, design: CadDesign, tree: dict | None = None) -> dict:
    tree = tree or design_tree(session, design)
    pk_to_id = {node["pk"]: node["id"] for node in tree["nodes"]}
    answers = {
        pk_to_id[a.decision_pk]: {"value": a.value_text, "confirmed": a.confirmed} for a in stored_answers(session, design)
    }
    return evaluate(tree, answers)


def design_response(session: Session, design: CadDesign) -> dict:
    """Antwort von POST /designs und GET /designs/{id}."""
    tree = design_tree(session, design)
    nodes_by_pk = {node["pk"]: node for node in tree["nodes"]}
    order = {node["id"]: node["order"] for node in tree["nodes"]}
    answers, fixed_values, confirmations = {}, {}, []
    for answer in sorted(stored_answers(session, design), key=lambda a: order[nodes_by_pk[a.decision_pk]["id"]]):
        node = nodes_by_pk[answer.decision_pk]
        value = text_to_value(node, answer.value_text)
        if answer.source == SOURCE_DEFAULT:
            fixed_values[node["id"]] = value
        else:
            answers[node["id"]] = value
            if answer.confirmed:
                confirmations.append(node["id"])
    return {
        "id": design.id,
        "template_id": design.template_id,
        "template_revision": design.template_revision,
        "status": design.status,
        "created_at": design.created_at.isoformat(),
        "updated_at": design.updated_at.isoformat(),
        "answers": answers,
        "confirmations": confirmations,
        "fixed_values": fixed_values,
        **check_design(session, design, tree),
        "build": None,  # kommt mit B02
    }


# --- Bau-Ergebnisse (Platzhalter bis B02) ------------------------------------

# Dateiarten von GET /designs/{id}/files/{art} (docs/schnittstellen.md, Abschnitt 3).
FILE_KINDS = ("fcstd", "csv", "pdf", "glb")


def is_file_kind(art: str) -> bool:
    return art in FILE_KINDS


def is_built(design: CadDesign) -> bool:
    """Platzhalter: Vor B02 gibt es keinen Bau, also ist kein Entwurf gebaut.

    B02 ersetzt das durch die echte Prüfung (gespeichertes Bau-Ergebnis).
    """
    return False
