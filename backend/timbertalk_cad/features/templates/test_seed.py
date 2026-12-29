"""Tests für Migrationen und das Laden des Entscheidungsbaums."""

import sqlite3

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, func, select

from timbertalk_cad.db import get_engine
from timbertalk_cad.features.assistant.models import CadAiDesign, CadAiMessage
from timbertalk_cad.features.designs.models import CadAnswer, CadDesign, CadDesignChange
from timbertalk_cad.features.templates import service
from timbertalk_cad.features.templates.models import CadDecision, CadOption, CadPlausibilityRule, CadTemplate
from timbertalk_cad.features.templates.validation import TemplateError, check_template
from timbertalk_cad.features.usage.models import CadAiUsage
from timbertalk_cad.main import app
from timbertalk_cad.migrations import run_migrations

TABLES = [CadTemplate, CadDecision, CadOption, CadPlausibilityRule, CadDesign, CadAnswer, CadDesignChange, CadAiDesign, CadAiMessage,
          CadAiUsage]


def count(session: Session, model) -> int:
    return session.exec(select(func.count()).select_from(model)).one()


def test_start_loads_carport(client):
    with Session(get_engine()) as session:
        template = session.exec(select(CadTemplate)).one()
        assert (template.template_id, template.template_revision, template.is_current) == ("carport", "0.1.0-draft.7", True)
        assert count(session, CadDecision) == 27
        assert count(session, CadOption) == 17
        assert count(session, CadPlausibilityRule) == 5


def test_second_start_creates_no_duplicates(client):
    service.load_seeds_at_startup()
    with TestClient(app):
        pass

    with Session(get_engine()) as session:
        assert count(session, CadTemplate) == 1
        assert count(session, CadDecision) == 27
        assert count(session, CadOption) == 17


def test_migrations_run_once_and_match_models(db_file):
    engine = get_engine()

    assert run_migrations(engine) == [1, 2, 3, 4, 5]
    assert run_migrations(engine) == []

    connection = sqlite3.connect(db_file)
    for model in TABLES:
        table = model.__tablename__
        db_columns = {row[1] for row in connection.execute(f"PRAGMA table_info({table})")}
        assert db_columns == set(model.__table__.columns.keys()), table
    versions = connection.execute("SELECT version, name FROM cad_schema_version").fetchall()
    assert versions == [(1, "0001_entscheidungsbaum"), (2, "0002_ki_modell"), (3, "0003_aenderungen"),
                        (4, "0004_verbrauch"), (5, "0005_korrektur")]


def test_only_cad_tables_are_created(db_file):
    run_migrations(get_engine())

    connection = sqlite3.connect(db_file)
    names = [row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
    assert names and all(name.startswith("cad_") for name in names)
    assert set(SQLModel.metadata.tables) >= {m.__tablename__ for m in TABLES}


def test_missing_database_is_not_created(tmp_path, monkeypatch):
    missing = tmp_path / "fehlt.db"
    monkeypatch.setenv("TIMBERTALK_DB_PATH", str(missing))

    with TestClient(app) as client:
        response = client.get("/api/cad/templates/carport")

    assert response.status_code == 503
    assert response.json()["errors"][0]["code"] == "db_missing"
    assert not missing.exists()


def test_new_revision_is_added_and_old_designs_keep_theirs(client, carport):
    old_design = client.post("/api/cad/designs", json={"template_id": "carport"}).json()
    carport["template_revision"] = "0.1.0-draft.8"
    carport["nodes"][0]["question_de"] = "Wie wird der Carport genutzt?"

    with Session(get_engine()) as session:
        template, created = service.seed_template(session, carport)
        assert created is True
        assert count(session, CadTemplate) == 2
        currents = session.exec(select(CadTemplate).where(CadTemplate.is_current == True)).all()  # noqa: E712
        assert [t.template_revision for t in currents] == ["0.1.0-draft.8"]

    old = client.get(f"/api/cad/designs/{old_design['id']}").json()
    new = client.post("/api/cad/designs", json={"template_id": "carport"}).json()
    questionnaire = client.get("/api/cad/templates/carport").json()
    assert old["template_revision"] == "0.1.0-draft.7"
    assert new["template_revision"] == "0.1.0-draft.8"
    assert questionnaire["nodes"][0]["question_de"] == "Wie wird der Carport genutzt?"


def test_same_revision_with_changed_content_is_rejected(client, carport):
    carport["nodes"][0]["question_de"] = "Geänderte Frage ohne neue Revision?"

    with Session(get_engine()) as session, pytest.raises(TemplateError, match="template_revision in der YAML erhöhen"):
        service.seed_template(session, carport)


def test_broken_yaml_stops_start(client, tmp_path, monkeypatch):
    (tmp_path / "kaputt.yaml").write_text("template_id: [nicht geschlossen", encoding="utf-8")
    monkeypatch.setattr(service, "SEEDS_DIR", tmp_path)

    with pytest.raises(TemplateError, match="kaputt.yaml: kein gültiges YAML"):
        with TestClient(app):
            pass


# --- Prüfung der YAML ----------------------------------------------------------


def node(carport, node_id):
    return next(n for n in carport["nodes"] if n["id"] == node_id)


def break_type(c):
    node(c, "inner_width")["type"] = "text"


def break_condition_reference(c):
    node(c, "outer_max_width")["visible_if"]["all"][0]["node"] = "width_status"


def break_operator(c):
    node(c, "outer_max_width")["visible_if"]["all"][0]["operator"] = "contains"


def break_condition_value(c):
    node(c, "outer_max_width")["visible_if"]["all"][0]["value"] = "maybe"


def break_alias(c):
    node(c, "roof_pitch")["cad_alias"] = "lichte_breite"


def break_missing_alias_field(c):
    del node(c, "intended_use")["cad_alias"]


def break_question(c):
    node(c, "inner_depth")["question_de"] = None


def break_not_asked_default(c):
    node(c, "rafter_width")["default"] = None


def break_duplicate_node(c):
    c["nodes"].append(dict(node(c, "inner_depth"), order=999))


def break_cycle(c):
    node(c, "width_limit_status")["visible_if"] = {"all": [{"node": "outer_max_width", "operator": "gte", "value": 1}]}


def break_rule(c):
    c["plausibility_rules"][0]["condition"]["all"][1]["other_node"] = "inner_widht"


def break_revision(c):
    del c["template_revision"]


def break_option_default(c):
    node(c, "intended_use")["default"] = "storage"


@pytest.mark.parametrize(
    "breaker, expected",
    [
        (break_type, "unbekannter Typ 'text'"),
        (break_condition_reference, "unbekannten Knoten 'width_status'"),
        (break_operator, "unbekannter Operator 'contains'"),
        (break_condition_value, "'maybe' ist keine Option"),
        (break_alias, "cad_alias 'lichte_breite' ist mehrfach vergeben"),
        (break_missing_alias_field, "Feld 'cad_alias' fehlt"),
        (break_question, "brauchen 'question_de'"),
        (break_not_asked_default, "brauchen einen Standardwert"),
        (break_duplicate_node, "'inner_depth' kommt doppelt vor"),
        (break_cycle, "im Kreis"),
        (break_rule, "unbekannten Knoten 'inner_widht'"),
        (break_revision, "'template_revision' fehlt"),
        (break_option_default, "default 'storage' ist keine Option"),
    ],
)
def test_broken_template_is_rejected(carport, breaker, expected):
    breaker(carport)

    errors = check_template(carport)

    assert any(expected in error for error in errors), errors


def test_carport_yaml_is_valid(carport):
    assert check_template(carport) == []


def test_shared_alias_for_same_dimension_is_allowed(carport):
    # Offener Punkt 1: post_section_width und post_section_depth tragen beide "pfosten".
    assert node(carport, "post_section_width")["cad_alias"] == node(carport, "post_section_depth")["cad_alias"]
    assert check_template(carport) == []
