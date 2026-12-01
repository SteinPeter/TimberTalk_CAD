"""Entscheidungsbäume laden, speichern und auslesen.

Revisionen: Jede template_revision wird als eigene Zeile in cad_template
gespeichert, mit eigenen Knoten, Optionen und Regeln. Beim Laden gilt:
- Revision schon vorhanden, gleicher Inhalt → nichts tun (kein Duplikat).
- Revision schon vorhanden, anderer Inhalt → Fehler: template_revision erhöhen.
- Neue Revision → zusätzlich speichern und als aktuell markieren.
Entwürfe zeigen auf die Zeile ihrer Revision und behalten so ihren Baum.
"""

import hashlib
import json
import logging
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import yaml
from sqlmodel import Session, select

from timbertalk_cad.db import db_exists, get_engine
from timbertalk_cad.features.templates.models import CadDecision, CadOption, CadPlausibilityRule, CadTemplate
from timbertalk_cad.features.templates.validation import (
    TemplateError,
    coerce_value,
    value_to_text,
    validate_template,
)
from timbertalk_cad.migrations import run_migrations

SEEDS_DIR = Path(__file__).resolve().parents[2] / "seeds"

logger = logging.getLogger(__name__)


# --- Laden aus YAML ----------------------------------------------------------


def read_template_file(path: Path) -> dict:
    """Liest und prüft eine YAML-Datei. TemplateError mit Dateiname bei Fehlern."""
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as error:
        raise TemplateError(f"{path.name}: kein gültiges YAML: {error}") from error
    try:
        validate_template(data)
    except TemplateError as error:
        raise TemplateError(f"{path.name}: {error}") from error
    return data


def read_seed_files() -> list[dict]:
    return [read_template_file(path) for path in sorted(SEEDS_DIR.glob("*.yaml"))]


def content_hash(data: dict) -> str:
    # Über den geladenen Inhalt, nicht den Dateitext: Kommentare zählen nicht.
    canonical = json.dumps(data, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def to_json(value) -> str | None:
    return None if value is None else json.dumps(value, ensure_ascii=False)


def bound_text(bounds: dict | None, key: str) -> str | None:
    if not bounds or bounds.get(key) is None:
        return None
    return value_to_text(coerce_value("number", bounds[key]))


def seed_template(session: Session, data: dict) -> tuple[CadTemplate, bool]:
    """Speichert einen Baum. Gibt (Zeile, neu geladen ja/nein) zurück."""
    validate_template(data)
    digest = content_hash(data)
    template = session.exec(
        select(CadTemplate).where(
            CadTemplate.template_id == data["template_id"],
            CadTemplate.template_revision == data["template_revision"],
        )
    ).first()

    created = template is None
    if template is not None and template.content_hash != digest:
        raise TemplateError(
            f"Vorlage '{data['template_id']}': Revision {data['template_revision']} ist schon mit anderem "
            "Inhalt geladen. Bitte template_revision in der YAML erhöhen."
        )
    if template is None:
        template = insert_template(session, data, digest)

    for other in session.exec(select(CadTemplate).where(CadTemplate.template_id == data["template_id"])):
        other.is_current = other.id == template.id
        session.add(other)
    session.commit()
    session.refresh(template)
    return template, created


def insert_template(session: Session, data: dict, digest: str) -> CadTemplate:
    safety = data.get("safety") or {}
    template = CadTemplate(
        template_id=data["template_id"],
        template_revision=data["template_revision"],
        schema_version=data["schema_version"],
        status=data["status"],
        title=data["title"],
        locale=data["locale"],
        length_unit=data["length_unit"],
        notice_de=safety.get("notice_de"),
        defaults_policy=safety.get("defaults_policy"),
        extra_json=to_json({k: v for k, v in data.items() if k not in ("nodes", "plausibility_rules")}),
        content_hash=digest,
        is_current=True,
        loaded_at=datetime.now(UTC),
    )
    session.add(template)
    session.flush()

    for node in data["nodes"]:
        terminology = node.get("terminology") or {}
        decision = CadDecision(
            template_pk=template.id,
            node_id=node["id"],
            sort_order=node["order"],
            parameter=node["parameter"],
            cad_alias=node.get("cad_alias"),
            asked=node.get("asked", True),
            question_de=node.get("question_de"),
            label_de=node.get("label_de"),
            help_de=node.get("help_de"),
            type=node["type"],
            unit=node.get("unit"),
            dimension_reference=node.get("dimension_reference"),
            bound_min=bound_text(node.get("bounds"), "minimum"),
            bound_max=bound_text(node.get("bounds"), "maximum"),
            bounds_scope=(node.get("bounds") or {}).get("scope"),
            default_json=to_json(node.get("default")),
            required=node["required"],
            depends_on_json=to_json(node.get("depends_on") or []),
            visible_if_json=to_json(node.get("visible_if")),
            required_if_json=to_json(node.get("required_if")),
            confirm_if_json=to_json(node.get("confirm_if")),
            cad_supported_values_json=to_json(node.get("cad_supported_values")),
            term_de=terminology.get("term_de"),
            synonyms_json=to_json(terminology.get("synonyms_de") or []),
        )
        session.add(decision)
        session.flush()
        for position, option in enumerate(node.get("options") or []):
            session.add(
                CadOption(
                    decision_pk=decision.id,
                    position=position,
                    value=option["value"],
                    label_de=option["label_de"],
                    cad_supported=option.get("cad_supported", True),
                )
            )

    for rule in data.get("plausibility_rules") or []:
        session.add(
            CadPlausibilityRule(
                template_pk=template.id,
                rule_id=rule["id"],
                enabled=rule["enabled"],
                category=rule["category"],
                severity=rule["severity"],
                recheck_on_json=to_json(rule.get("recheck_on") or []),
                condition_json=to_json(rule.get("condition")),
                message_de=rule["message_de"],
                pending_review_json=to_json(rule.get("pending_review")),
            )
        )
    session.flush()
    return template


def load_seeds_at_startup() -> None:
    """Beim Start: YAML prüfen (immer), dann Migrationen und Laden (nur mit Datenbank).

    Eine fehlerhafte YAML bricht den Start ab. Fehlt die Datenbank-Datei,
    wird sie nicht angelegt; die Endpunkte melden dann 503.
    """
    seeds = read_seed_files()
    if not db_exists():
        logger.warning("Datenbank nicht gefunden – Entscheidungsbäume werden nicht geladen.")
        return
    engine = get_engine()
    for version in run_migrations(engine):
        logger.info("Migration %04d ausgeführt.", version)
    with Session(engine) as session:
        for data in seeds:
            template, created = seed_template(session, data)
            state = "geladen" if created else "unverändert"
            logger.info("Vorlage %s %s: %s", template.template_id, template.template_revision, state)


# --- Auslesen ------------------------------------------------------------------


def from_json(text: str | None):
    return None if text is None else json.loads(text)


def current_template(session: Session, template_id: str) -> CadTemplate | None:
    return session.exec(
        select(CadTemplate).where(CadTemplate.template_id == template_id, CadTemplate.is_current == True)  # noqa: E712
    ).first()


def load_tree(session: Session, template: CadTemplate) -> dict:
    """Baut den Baum einer Revision aus der Datenbank wieder in der Form der YAML auf.

    Zusätzlich je Knoten 'pk' (Zeilen-ID in cad_decision). Grenzen als Decimal.
    """
    decisions = session.exec(
        select(CadDecision).where(CadDecision.template_pk == template.id).order_by(CadDecision.sort_order)
    ).all()
    options_by_decision: dict[int, list[dict]] = {}
    decision_ids = [d.id for d in decisions]
    options = session.exec(
        select(CadOption).where(CadOption.decision_pk.in_(decision_ids)).order_by(CadOption.position)
    ).all()
    for option in options:
        options_by_decision.setdefault(option.decision_pk, []).append(
            {"value": option.value, "label_de": option.label_de, "cad_supported": option.cad_supported}
        )

    nodes = []
    for d in decisions:
        has_bounds = d.bound_min is not None or d.bound_max is not None or d.bounds_scope is not None
        nodes.append(
            {
                "pk": d.id,
                "id": d.node_id,
                "order": d.sort_order,
                "parameter": d.parameter,
                "cad_alias": d.cad_alias,
                "asked": d.asked,
                "question_de": d.question_de,
                "label_de": d.label_de,
                "help_de": d.help_de,
                "type": d.type,
                "unit": d.unit,
                "dimension_reference": d.dimension_reference,
                "bounds": {
                    "minimum": None if d.bound_min is None else Decimal(d.bound_min),
                    "maximum": None if d.bound_max is None else Decimal(d.bound_max),
                    "scope": d.bounds_scope,
                }
                if has_bounds
                else None,
                "default": from_json(d.default_json),
                "required": d.required,
                "depends_on": from_json(d.depends_on_json),
                "visible_if": from_json(d.visible_if_json),
                "required_if": from_json(d.required_if_json),
                "confirm_if": from_json(d.confirm_if_json),
                "cad_supported_values": from_json(d.cad_supported_values_json),
                "terminology": {"term_de": d.term_de, "synonyms_de": from_json(d.synonyms_json)},
                "options": options_by_decision.get(d.id, []) if d.type == "single_choice" else None,
            }
        )

    rules = session.exec(select(CadPlausibilityRule).where(CadPlausibilityRule.template_pk == template.id)).all()
    return {
        "template_id": template.template_id,
        "template_revision": template.template_revision,
        "status": template.status,
        "title": template.title,
        "locale": template.locale,
        "length_unit": template.length_unit,
        "notice_de": template.notice_de,
        "nodes": nodes,
        "plausibility_rules": [
            {
                "id": r.rule_id,
                "enabled": r.enabled,
                "category": r.category,
                "severity": r.severity,
                "recheck_on": from_json(r.recheck_on_json),
                "condition": from_json(r.condition_json),
                "message_de": r.message_de,
            }
            for r in rules
        ],
    }


# Felder, die das Frontend je Knoten bekommt. Bedingungen, cad_alias und
# nicht gefragte Knoten bleiben im Backend (docs/schnittstellen.md, Abschnitt 3).
PUBLIC_NODE_FIELDS = (
    "id", "order", "question_de", "help_de", "type", "unit", "options",
    "bounds", "default", "required", "cad_supported_values",
)


def questionnaire(tree: dict) -> dict:
    """Antwort von GET /templates/{id}."""
    nodes = []
    for node in tree["nodes"]:
        if not node["asked"]:
            continue
        public = {key: node[key] for key in PUBLIC_NODE_FIELDS if node.get(key) is not None}
        if "bounds" in public:
            public["bounds"] = {"minimum": node["bounds"]["minimum"], "maximum": node["bounds"]["maximum"]}
        if "default" not in public:
            public["default"] = None
        public["term_de"] = node["terminology"]["term_de"]
        nodes.append(public)
    return {
        "template_id": tree["template_id"],
        "template_revision": tree["template_revision"],
        "status": tree["status"],
        "title": tree["title"],
        "locale": tree["locale"],
        "length_unit": tree["length_unit"],
        "notice_de": tree["notice_de"],
        "nodes": nodes,
    }


def get_questionnaire(session: Session, template_id: str) -> dict | None:
    template = current_template(session, template_id)
    if template is None:
        return None
    return questionnaire(load_tree(session, template))
