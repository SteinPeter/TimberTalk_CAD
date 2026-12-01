"""Tabellen für Entwürfe und Antworten. Schema: migrations/0001_entscheidungsbaum.sql."""

from datetime import datetime

from sqlmodel import Field, SQLModel

STATUS_DRAFT = "draft"
STATUS_CONFIRMED = "confirmed"

SOURCE_USER = "user"
SOURCE_DEFAULT = "default"
# Mit B4 kommt SOURCE_AI = "ai" dazu.


class CadDesign(SQLModel, table=True):
    __tablename__ = "cad_design"

    id: int | None = Field(default=None, primary_key=True)
    # Zeile der Revision, mit der der Entwurf beantwortet wird.
    template_pk: int = Field(foreign_key="cad_template.id")
    template_id: str
    template_revision: str
    status: str = STATUS_DRAFT
    # Projekt von Team A, bewusst ohne Fremdschlüssel (kommt mit B5).
    project_id: int | None = None
    created_at: datetime
    updated_at: datetime


class CadAnswer(SQLModel, table=True):
    __tablename__ = "cad_answer"

    id: int | None = Field(default=None, primary_key=True)
    design_pk: int = Field(foreign_key="cad_design.id")
    decision_pk: int = Field(foreign_key="cad_decision.id")
    # Gültige Werte in Normalform ("3200", "5.5", "mono_pitch"), ungültige so,
    # wie sie kamen. Der Typ ergibt sich aus dem Knoten.
    value_text: str
    source: str
    confirmed: bool = False
    updated_at: datetime
