"""Entwürfe anlegen, Antworten speichern und prüfen."""

import json
from datetime import UTC, datetime
from pathlib import Path

from sqlmodel import Session, select

from timbertalk_cad.cad import adapter, run_job
from timbertalk_cad.errors import problem
from timbertalk_cad.settings import get_settings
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
    build = load_build(design)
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
        "build": build_summary(build) if build is not None else None,
    }



FILE_KINDS = ("fcstd", "csv", "pdf", "glb")
BUILD_OUTPUTS = ("fcstd", "csv", "pdf", "glb")


def is_file_kind(art: str) -> bool:
    return art in FILE_KINDS


def build_directory(design: CadDesign) -> Path:
    # Jeder Antwortstand bekommt eigene Ergebnisse. Ein alter Bau kann nach
    # parallelem Speichern keinen neueren Stand als gebaut erscheinen lassen.
    revision = design.updated_at.strftime("%Y%m%dT%H%M%S%f")
    return get_settings().designs_dir.resolve() / str(design.id) / revision


def load_build(design: CadDesign) -> dict | None:
    try:
        result = json.loads((build_directory(design) / "result.json").read_text(encoding="utf-8"))
        if (
            not isinstance(result, dict)
            or not isinstance(result.get("built_at"), str)
            or not all(isinstance(result.get(key), kind) for key, kind in adapter.RESULT_FIELDS.items())
            or not all(
                isinstance(error, dict) and isinstance(error.get("code"), str)
                and isinstance(error.get("meldung"), str) for error in result["errors"]
            )
            or not all(isinstance(name, str) for name in result["files"].values())
            or (result["ok"] and not all(
                isinstance(result["kennwerte"].get(key), str)
                for key in ("volumen_holz_m3", "volumen_gesamt_m3")
            ))
        ):
            return None
        return result
    except (OSError, ValueError):
        return None


def build_summary(result: dict) -> dict:
    summary = {
        "status": "ok" if result["ok"] else "failed",
        "built_at": result["built_at"],
        "files": list(result["files"]) if result["ok"] else [],
        "errors": [problem(None, error["code"], error["meldung"]) for error in result["errors"]],
    }
    if result["ok"]:
        summary["kennwerte"] = result["kennwerte"]
        summary["checks"] = result["checks"]
    return summary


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


def build_design(session: Session, design: CadDesign) -> tuple[int, dict]:
    tree = design_tree(session, design)
    data = design_response(session, design)
    errors = data["errors"] + [warning for warning in data["warnings"] if warning["code"] == "cad_not_supported"]
    if errors:
        return 409, {"errors": errors}

    answers = {**data["fixed_values"], **{key: data["answers"][key] for key in data["visible_nodes"] if key in data["answers"]}}
    params = {}
    for node in tree["nodes"]:
        if node.get("cad_alias") and node["id"] in answers:
            params[node["cad_alias"]] = answers[node["id"]]

    directory = build_directory(design)
    job = {
        "job_version": run_job.JOB_VERSION, "design_id": design.id,
        "template": design.template_id, "template_revision": design.template_revision,
        "params": params, "outputs": list(BUILD_OUTPUTS), "out_dir": str(directory),
    }
    # SQLite-Lesetransaktion vor dem separaten FreeCAD-Prozess beenden.
    session.rollback()
    result = adapter.run_job(job)
    if result["ok"]:
        result["checks"] = result["checks"] + outer_limit_checks(answers, result["kennwerte"])
    result["built_at"] = now().isoformat()
    directory.mkdir(parents=True, exist_ok=True)
    run_job.write_result(directory, result)
    if not result["ok"]:
        errors = build_summary(result)["errors"]
        status = 504 if any(error["code"] == "freecad_timeout" for error in errors) else 422
        return status, {"errors": errors}
    return 200, {"ok": True, "files": list(result["files"]), "kennwerte": result["kennwerte"], "checks": result["checks"]}


def bom_response(design: CadDesign) -> dict | None:
    result = load_build(design)
    if not result or not result["ok"]:
        return None
    return {
        "design_id": design.id, "template_revision": design.template_revision, "rows": result["bom"],
        **{key: result["kennwerte"][key] for key in ("volumen_holz_m3", "volumen_gesamt_m3")},
    }


def built_file(design: CadDesign, art: str) -> Path | None:
    result = load_build(design)
    relative = result["files"].get(art) if result and result["ok"] else None
    if relative is None:
        return None
    directory = build_directory(design)
    path = (directory / relative).resolve()
    return path if path.is_relative_to(directory) and path.is_file() else None
