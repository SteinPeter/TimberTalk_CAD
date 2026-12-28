"""Tabellen für Entwürfe, Antworten und Änderungen. Schema: migrations/0001, 0003 und 0004."""

from datetime import datetime

from sqlmodel import Field, SQLModel

STATUS_DRAFT = "draft"
STATUS_CONFIRMED = "confirmed"

SOURCE_USER = "user"
SOURCE_DEFAULT = "default"
SOURCE_AI = "ai"  # von der KI auf Wunsch des Nutzers geändert, auch bei nicht gefragten Knoten

DECISION_FORM = "fragebogen"
DECISION_FREE = "freies_modell"
DECISION_QUESTION = "rueckfrage"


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
    # Code, unter dem der Uni-Server das Projekt sieht (usage/recording.py). Leer vor der ersten KI-Anfrage.
    project_code: str | None = None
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


class CadDesignChange(SQLModel, table=True):
    """Ein Wunsch in eigenen Worten und was daraus wurde."""

    __tablename__ = "cad_design_change"

    id: int | None = Field(default=None, primary_key=True)
    design_pk: int = Field(foreign_key="cad_design.id")
    text: str
    part_name: str | None = None
    decision: str
    message: str
    # Nur bei "fragebogen": Knoten → {"value", "source", "confirmed"} oder null ohne Antwort.
    before_json: str | None = None
    after_json: str | None = None
    # Nur bei "freies_modell".
    ai_design_pk: int | None = Field(default=None, foreign_key="cad_ai_design.id")
    model_id: str
    input_tokens: int
    output_tokens: int
    # Bei "fragebogen" zugleich updated_at des Entwurfs: Daran ist erkennbar, ob er seitdem gleich blieb.
    created_at: datetime
    undone_at: datetime | None = None
