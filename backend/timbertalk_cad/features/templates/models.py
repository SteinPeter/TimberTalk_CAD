"""Tabellen des Entscheidungsbaums.

Jede template_revision steht als eigene Zeile in cad_template mit eigenen
Knoten, Optionen und Regeln. Entwürfe zeigen auf ihre Zeile und behalten so
ihren Baum, auch wenn eine neue Revision geladen wird.

Bedingungen (visible_if …), Listen und Standardwerte stehen als JSON-Text:
Sie werden nur als Ganzes gelesen und vom Auswerter in rules.py geprüft,
nie per SQL abgefragt. Eigene Tabellen für jeden Ausdruck wären viel Code
ohne Nutzen. Das Schema legt migrations/0001_entscheidungsbaum.sql an.
"""

from datetime import datetime

from sqlmodel import Field, SQLModel


class CadTemplate(SQLModel, table=True):
    __tablename__ = "cad_template"

    id: int | None = Field(default=None, primary_key=True)
    template_id: str
    template_revision: str
    schema_version: str
    status: str
    title: str
    locale: str
    length_unit: str
    notice_de: str | None = None
    defaults_policy: str | None = None
    # Übrige Inhalte der YAML (safety, pending_expert_inputs …) zum Nachlesen.
    extra_json: str
    # Prüfsumme des Inhalts: gleiche Revision mit anderem Inhalt wird abgelehnt.
    content_hash: str
    is_current: bool
    loaded_at: datetime


class CadDecision(SQLModel, table=True):
    """Ein Knoten des Entscheidungsbaums."""

    __tablename__ = "cad_decision"

    id: int | None = Field(default=None, primary_key=True)
    template_pk: int = Field(foreign_key="cad_template.id")
    node_id: str
    sort_order: int
    parameter: str
    cad_alias: str | None = None
    asked: bool
    question_de: str | None = None
    label_de: str | None = None
    help_de: str | None = None
    type: str
    unit: str | None = None
    dimension_reference: str | None = None
    bound_min: str | None = None
    bound_max: str | None = None
    bounds_scope: str | None = None
    default_json: str | None = None
    required: bool
    depends_on_json: str
    visible_if_json: str | None = None
    required_if_json: str | None = None
    confirm_if_json: str | None = None
    cad_supported_values_json: str | None = None
    term_de: str | None = None
    synonyms_json: str


class CadOption(SQLModel, table=True):
    __tablename__ = "cad_option"

    id: int | None = Field(default=None, primary_key=True)
    decision_pk: int = Field(foreign_key="cad_decision.id")
    position: int
    value: str
    label_de: str
    # False = das CAD-Modell kann diese Option nicht bauen.
    cad_supported: bool


class CadPlausibilityRule(SQLModel, table=True):
    __tablename__ = "cad_plausibility_rule"

    id: int | None = Field(default=None, primary_key=True)
    template_pk: int = Field(foreign_key="cad_template.id")
    rule_id: str
    enabled: bool
    category: str
    severity: str
    recheck_on_json: str
    condition_json: str | None = None
    message_de: str
    pending_review_json: str | None = None
