"""Tabellen für freie Modelle und ihr Gespräch. Schema: migrations/0002 bis 0005."""

from datetime import datetime

from sqlmodel import Field, SQLModel

ROLE_USER = "user"
ROLE_ASSISTANT = "assistant"


class CadAiDesign(SQLModel, table=True):
    __tablename__ = "cad_ai_design"

    id: int | None = Field(default=None, primary_key=True)
    title: str = ""
    # Carport-Entwurf, aus dem das Modell übernommen wurde.
    source_design_pk: int | None = Field(default=None, foreign_key="cad_design.id")
    # Wie bei CadDesign; ein übernommenes Modell hat den Code seines Carports.
    project_code: str | None = None
    created_at: datetime


class CadAiMessage(SQLModel, table=True):
    __tablename__ = "cad_ai_message"

    id: int | None = Field(default=None, primary_key=True)
    design_pk: int = Field(foreign_key="cad_ai_design.id")
    role: str
    text: str
    # Vollständige Bauteilliste als JSON; leer bei Nutzernachrichten, Rückfragen und Auskünften.
    parts_json: str | None = None
    # ID aus ki_modelle.yaml, nur bei Antworten.
    model_id: str | None = None
    # Token aller Versuche dieser Antwort, bei Nutzernachrichten 0.
    input_tokens: int = 0
    output_tokens: int = 0
    # Runde der automatischen Korrektur, 0 = normale Nachricht.
    correction: int = 0
    created_at: datetime
