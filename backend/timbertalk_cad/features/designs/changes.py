"""Änderungen am Carport: Werte prüfen, speichern und rückgängig machen, freies Modell anlegen.

Woher die Werte kommen, ist hier egal. Es gelten dieselben Regeln wie beim Ausfüllen von Hand.
"""

import json
from datetime import datetime

from sqlalchemy import update
from sqlmodel import Session

from timbertalk_cad.cad import build_carport, build_parts, run_job
from timbertalk_cad.errors import problem
from timbertalk_cad.features.assistant import service as assistant
from timbertalk_cad.features.designs import service
from timbertalk_cad.features.designs.models import (
    DECISION_FORM, DECISION_FREE, SOURCE_AI, CadAnswer, CadDesign, CadDesignChange,
)
from timbertalk_cad.features.designs.rules import check_value, evaluate
from timbertalk_cad.features.templates.validation import value_to_text


def stored_values(session: Session, design: CadDesign, tree: dict) -> dict[str, dict]:
    """Gespeicherter Stand je Knoten: {"value", "source", "confirmed"}."""
    pk_to_id = {node["pk"]: node["id"] for node in tree["nodes"]}
    return {
        pk_to_id[a.decision_pk]: {"value": a.value_text, "source": a.source, "confirmed": a.confirmed}
        for a in service.stored_answers(session, design)
    }


def check_values(tree: dict, stored: dict[str, dict], wanted: list[tuple[str, str]]) -> tuple[dict[str, str], list[str]]:
    """Neue Werte probeweise mit allen übrigen prüfen. Ergebnis: (geänderte Werte als Text, Probleme).

    Fehlende Bestätigungen sind kein Problem: Die gibt danach der Nutzer.
    """
    nodes = {node["id"]: node for node in tree["nodes"]}
    values, problems, seen = {}, [], set()
    for node_id, raw in wanted:
        node = nodes.get(node_id)
        if node is None:
            problems.append(f"Den Knoten „{node_id}“ gibt es nicht.")
            continue
        if node_id in seen:
            problems.append(f"Der Knoten „{node_id}“ kommt mehrfach vor.")
            continue
        seen.add(node_id)
        # Einzeln prüfen: evaluate() nimmt bei nicht gefragten Knoten statt eines ungültigen Werts still den Standardwert.
        value, error = check_value(node, raw)
        if error:
            problems.append(f"{node_id}: {error['meldung']}")
        elif node_id not in stored or stored[node_id]["value"] != value_to_text(value):
            values[node_id] = value_to_text(value)
    if problems:
        return {}, problems
    if not values:
        return {}, ["Mit diesen Werten ändert sich nichts."]

    # Alles als bestätigt annehmen, sonst zählten unbestätigte Werte nicht mit.
    answers = {node_id: {"value": answer["value"], "confirmed": True} for node_id, answer in stored.items()}
    answers.update({node_id: {"value": text, "confirmed": True} for node_id, text in values.items()})
    result = evaluate(tree, answers)
    problems = [error["meldung"] for error in result["errors"]]
    problems += [
        warning["meldung"] for warning in result["warnings"]
        if warning["code"] == "cad_not_supported"
        or (warning["code"] == "hidden_answer_ignored" and warning["node"] in values)
    ]
    if not problems:
        typed = {node_id: service.text_to_value(nodes[node_id], answer["value"]) for node_id, answer in answers.items()}
        params = service.cad_params(tree, typed, result["visible_nodes"])
        errors = run_job.check_representable(params) or build_carport.check_values(params)
        problems = [error["meldung"] for error in errors]
    return ({}, problems) if problems else (values, [])


def claim(session: Session, design_id: int, updated_at: datetime) -> bool:
    """Ab hier warten andere Schreiber. False, wenn der Entwurf nicht mehr der erwartete ist.

    Die Transaktion muss mit diesem UPDATE beginnen: Wer vorher liest, bekommt von SQLite bei
    einem gleichzeitigen Schreiber sofort „database is locked“, statt zu warten.
    """
    session.rollback()
    result = session.exec(
        update(CadDesign).where(CadDesign.id == design_id, CadDesign.updated_at == updated_at).values(updated_at=updated_at)
    )
    return result.rowcount == 1


def design_changed() -> tuple[int, dict]:
    return 409, {"errors": [problem(None, "design_changed", "Der Entwurf wurde inzwischen geändert. Bitte prüfen Sie den neuen Stand und versuchen Sie es erneut.")]}


def set_values(session: Session, design: CadDesign, tree: dict, values: dict[str, dict | None], timestamp: datetime) -> None:
    """Antworten auf genau diese Stände setzen; None löscht die Antwort."""
    nodes = {node["id"]: node for node in tree["nodes"]}
    rows = {answer.decision_pk: answer for answer in service.stored_answers(session, design)}
    for node_id, wanted in values.items():
        pk = nodes[node_id]["pk"]
        row = rows.get(pk)
        if wanted is None:
            if row is not None:
                session.delete(row)
            continue
        row = row or CadAnswer(design_pk=design.id, decision_pk=pk, value_text="", source="", updated_at=timestamp)
        row.value_text, row.source, row.confirmed = wanted["value"], wanted["source"], wanted["confirmed"]
        row.updated_at = timestamp
        session.add(row)
    design.updated_at = timestamp
    session.add(design)


def undo_change(session: Session, design: CadDesign) -> tuple[int, dict]:
    """Werte vor der letzten Änderung wiederherstellen, samt Bestätigungen."""
    change = service.last_change(session, design)
    if change is None or not service.is_unchanged_since(design, change):
        return design_changed()
    design_id, updated_at = design.id, design.updated_at
    if not claim(session, design_id, updated_at):
        session.rollback()
        return design_changed()
    timestamp = service.now()
    set_values(session, design, service.design_tree(session, design), json.loads(change.before_json), timestamp)
    change.undone_at = timestamp
    session.add(change)
    session.commit()
    session.refresh(design)
    return 200, service.design_response(session, design)


def free_parts(parts: list[dict]) -> tuple[list[dict], list[str]]:
    """Bauteile eines Baus als Bauteilliste eines freien Modells. Ergebnis: (Bauteile, Probleme)."""
    result = [{field: part[field] for field in build_parts.PART_FIELDS} for part in parts]
    return result, build_parts.part_problems(result)


def save_change(session: Session, design: CadDesign, updated_at: datetime, *, text: str, part_name: str | None,
                decision: str, message: str, values: dict[str, str], parts: list[dict],
                model_id: str, input_tokens: int, output_tokens: int) -> tuple[int, dict]:
    """Geprüfte Entscheidung ausführen und den Vorgang speichern. Gebaut wird hier nicht.

    `updated_at` ist der Stand, zu dem entschieden wurde. `values` nur bei "fragebogen",
    `parts` (Bauteile des Carports) nur bei "freies_modell".
    """
    design_id = design.id
    if not claim(session, design_id, updated_at):
        session.rollback()
        return design_changed()
    session.refresh(design)
    tree = service.design_tree(session, design)
    timestamp = service.now()
    change = CadDesignChange(
        design_pk=design.id, text=text, part_name=part_name, decision=decision, message=message, model_id=model_id,
        input_tokens=input_tokens, output_tokens=output_tokens, created_at=timestamp,
    )
    rows = []
    if decision == DECISION_FORM:
        before = stored_values(session, design, tree)
        # Nie selbst bestätigen; Bestätigungen geänderter Werte verfallen.
        after = {node_id: {"value": value, "source": SOURCE_AI, "confirmed": False} for node_id, value in values.items()}
        before = {node_id: before.get(node_id) for node_id in values}
        set_values(session, design, tree, after, timestamp)
        change.before_json = json.dumps(before, ensure_ascii=False)
        change.after_json = json.dumps(after, ensure_ascii=False)
        rows = service.changed_values(tree, before, after)
    elif decision == DECISION_FREE:
        # Der Carport bleibt, wie er ist.
        change.ai_design_pk = assistant.adopt_carport(session, design.id, parts, design.project_code)
    session.add(change)
    session.commit()
    session.refresh(design)
    return 200, {
        "decision": decision, "message": message, "values": rows, "ai_design_id": change.ai_design_pk,
        "design": service.design_response(session, design),
    }
