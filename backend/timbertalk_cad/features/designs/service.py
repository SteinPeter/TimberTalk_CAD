"""Entwürfe anlegen, Antworten speichern und prüfen."""

import json
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import update
from sqlmodel import Session, col, select

from timbertalk_cad.cad import adapter, run_job
from timbertalk_cad.errors import problem
from timbertalk_cad.settings import get_settings
from timbertalk_cad.features.builds import (
    BUILD_OUTPUTS, build_summary, file_of_build, read_build, store_build,
)
from timbertalk_cad.features.designs.models import (
    DECISION_FORM, SOURCE_DEFAULT, SOURCE_USER, CadAnswer, CadDesign, CadDesignChange,
)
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
    # Zuerst ein UPDATE ohne Wirkung: Wer in SQLite nach dem Lesen schreibt, bekommt bei einem
    # gleichzeitigen Schreiber (Übertragung des Verbrauchs) sofort einen Fehler, statt zu warten.
    session.exec(update(CadTemplate).where(CadTemplate.template_id == template_id).values(template_id=CadTemplate.template_id))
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
    design_id = design.id
    session.rollback()  # neue Transaktion, das UPDATE zuerst, wie in create_design
    session.exec(update(CadDesign).where(CadDesign.id == design_id).values(status=CadDesign.status))
    tree = design_tree(session, design)
    nodes = {node["id"]: node for node in tree["nodes"]}
    pk_to_id = {node["pk"]: node["id"] for node in tree["nodes"]}
    stored = {pk_to_id[a.decision_pk]: a for a in stored_answers(session, design)}
    request_errors = []
    new_values: dict[str, str] = {}

    for node_id, raw in answers.items():
        node = nodes.get(node_id)
        if node is None:
            request_errors.append(problem(node_id, "unknown_node", f"Die Frage „{node_id}“ gibt es in diesem Fragebogen nicht."))
        elif raw is None:
            continue
        elif not node["asked"]:
            current = text_to_value(node, stored[node_id].value_text)
            request_errors.append(
                problem(node_id, "not_asked", f"{term(node)} wird nicht abgefragt; es gilt {show(node, current)}.")
            )
        else:
            new_values[node_id] = raw_to_text(node, raw)
    for node_id in dict.fromkeys(confirmations):
        if node_id not in nodes:
            request_errors.append(problem(node_id, "unknown_node", f"Die Frage „{node_id}“ gibt es in diesem Fragebogen nicht."))

    timestamp = now()
    # Entscheidend ist, ob gefragt wird, nicht die Quelle: Auch die KI ändert gefragte Antworten.
    existing = {node_id: answer for node_id, answer in stored.items() if nodes[node_id]["asked"]}
    changed = set(existing) != set(new_values)
    for node_id, answer in existing.items():
        if node_id not in new_values:
            session.delete(answer)
    for node_id, text in new_values.items():
        answer = existing.get(node_id) or CadAnswer(
            design_pk=design.id, decision_pk=nodes[node_id]["pk"], source=SOURCE_USER, value_text=text, updated_at=timestamp
        )
        confirmed = node_id in confirmations
        if node_id in existing and answer.value_text == text and answer.confirmed == confirmed:
            continue
        changed = True
        if answer.value_text != text:
            answer.source = SOURCE_USER
        answer.value_text = text
        answer.confirmed = confirmed
        answer.updated_at = timestamp
        session.add(answer)
    if changed:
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
    answers, fixed_values, changed_fixed_values, confirmations = {}, {}, [], []
    for answer in sorted(stored_answers(session, design), key=lambda a: order[nodes_by_pk[a.decision_pk]["id"]]):
        node = nodes_by_pk[answer.decision_pk]
        value = text_to_value(node, answer.value_text)
        if not node["asked"]:
            fixed_values[node["id"]] = value
            default = coerce_value(node["type"], node["default"])
            if value != default:
                changed_fixed_values.append({
                    "node": node["id"], "term": term(node), "value": show(node, value), "default": show(node, default),
                })
        else:
            answers[node["id"]] = value
            if answer.confirmed:
                confirmations.append(node["id"])
    build = load_build(design)
    return {
        "id": design.id,
        "template_id": design.template_id,
        "template_revision": design.template_revision,
        "status": design.status,
        "project_code": design.project_code,
        "created_at": design.created_at.isoformat(),
        "updated_at": design.updated_at.isoformat(),
        "answers": answers,
        "confirmations": confirmations,
        "fixed_values": fixed_values,
        "changed_fixed_values": changed_fixed_values,
        "last_change": change_summary(tree, design, last_change(session, design)),
        **check_design(session, design, tree),
        "build": build_summary(build) if build is not None else None,
    }


def last_change(session: Session, design: CadDesign) -> CadDesignChange | None:
    """Letzte Änderung am Fragebogen, None, wenn es keine gibt oder sie schon rückgängig gemacht ist."""
    change = session.exec(
        select(CadDesignChange)
        .where(CadDesignChange.design_pk == design.id, CadDesignChange.decision == DECISION_FORM)
        .order_by(col(CadDesignChange.id).desc())
    ).first()
    return change if change and change.undone_at is None else None


def is_unchanged_since(design: CadDesign, change: CadDesignChange) -> bool:
    # SQLite gibt Zeiten ohne Zeitzone zurück.
    return design.updated_at.replace(tzinfo=None) == change.created_at.replace(tzinfo=None)


def changed_values(tree: dict, before: dict, after: dict) -> list[dict]:
    """Alte und neue Werte als Text. Gleichlautende Zeilen (beide Pfostenmaße) nur einmal."""
    rows = []
    for node in tree["nodes"]:
        if node["id"] not in after:
            continue
        old, new = (show(node, text_to_value(node, values[node["id"]]["value"])) if values[node["id"]] else None
                    for values in (before, after))
        row = {"term": term(node), "before": old, "after": new}
        if row not in rows:
            rows.append(row)
    return rows


def change_summary(tree: dict, design: CadDesign, change: CadDesignChange | None) -> dict | None:
    if change is None:
        return None
    return {
        "id": change.id, "text": change.text, "part": change.part_name, "message": change.message,
        "created_at": change.created_at.isoformat(),
        "values": changed_values(tree, json.loads(change.before_json), json.loads(change.after_json)),
        "can_undo": is_unchanged_since(design, change),
    }


VOLUME_KEYS = ("volumen_holz_m3", "volumen_gesamt_m3")


def build_directory(design: CadDesign) -> Path:
    # Jeder Antwortstand bekommt eigene Ergebnisse. Ein alter Bau kann nach
    # parallelem Speichern keinen neueren Stand als gebaut erscheinen lassen.
    revision = design.updated_at.strftime("%Y%m%dT%H%M%S%f")
    return get_settings().designs_dir.resolve() / str(design.id) / revision


def load_build(design: CadDesign) -> dict | None:
    return read_build(build_directory(design), VOLUME_KEYS)


# Begrenzte Außenmaße: (Antwort mit der Grenze, Kennwert des Modells, id der Prüfung, Wort in der Meldung).
OUTER_LIMITS = (
    ("outer_max_width", "dachbreite_mm", "aussenbreite_im_rahmen", "breit"),
    ("outer_max_depth", "dachtiefe_nenn_mm", "aussentiefe_im_rahmen", "tief"),
    ("outer_max_height", "gesamthoehe_mm", "gesamthoehe_im_rahmen", "hoch"),
)


def outer_limit_checks(answers: dict, kennwerte: dict) -> list[dict]:
    """Vergleicht das gebaute Modell mit den erlaubten Außenmaßen. Nur Hinweise, kein Abbruch.

    answers enthält nur zählende (sichtbare) Antworten. Ohne Grenze kein Eintrag; gleich groß ist erlaubt.
    """
    checks = []
    for node_id, key, check_id, word in OUTER_LIMITS:
        limit, actual = answers.get(node_id), kennwerte.get(key)
        if limit is None or actual is None:
            continue
        meldung = f"Der Carport ist {actual} mm {word}, erlaubt sind höchstens {limit} mm."
        checks.append({"id": check_id, "ok": actual <= limit, "meldung": meldung})
    return checks


def cad_params(tree: dict, answers: dict, visible_nodes: list[str]) -> dict:
    """`params` für job.json aus den Werten je Knoten. Unsichtbare Antworten zählen nicht."""
    return {
        node["cad_alias"]: answers[node["id"]] for node in tree["nodes"]
        if node.get("cad_alias") and node["id"] in answers and (not node["asked"] or node["id"] in visible_nodes)
    }


def build_design(session: Session, design: CadDesign) -> tuple[int, dict]:
    tree = design_tree(session, design)
    data = design_response(session, design)
    errors = data["errors"] + [warning for warning in data["warnings"] if warning["code"] == "cad_not_supported"]
    if errors:
        return 409, {"errors": errors}

    answers = {**data["fixed_values"], **{key: data["answers"][key] for key in data["visible_nodes"] if key in data["answers"]}}
    directory = build_directory(design)
    job = {
        "job_version": run_job.JOB_VERSION, "design_id": design.id,
        "template": design.template_id, "template_revision": design.template_revision,
        "params": cad_params(tree, answers, data["visible_nodes"]), "outputs": list(BUILD_OUTPUTS), "out_dir": str(directory),
    }
    # SQLite-Lesetransaktion vor dem separaten FreeCAD-Prozess beenden.
    session.rollback()
    result = adapter.run_job(job)
    if result["ok"]:
        result["checks"] = result["checks"] + outer_limit_checks(answers, result["kennwerte"])
    return store_build(directory, result)


def bom_response(design: CadDesign) -> dict | None:
    result = load_build(design)
    if not result or not result["ok"]:
        return None
    return {
        "design_id": design.id, "template_revision": design.template_revision, "rows": result["bom"],
        **{key: result["kennwerte"][key] for key in VOLUME_KEYS},
    }


def built_file(design: CadDesign, art: str) -> Path | None:
    return file_of_build(build_directory(design), load_build(design), art)
