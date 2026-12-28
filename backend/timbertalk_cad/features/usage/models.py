"""Tabelle für den Token-Verbrauch. Schema: migrations/0004."""

from datetime import datetime

from sqlmodel import Field, SQLModel

STATUS_OPEN = "offen"
STATUS_SENT = "gesendet"
STATUS_REJECTED = "abgelehnt"


class CadAiUsage(SQLModel, table=True):
    """Ein einzelner KI-Aufruf, auch eine Korrektur oder eine gescheiterte Anfrage."""

    __tablename__ = "cad_ai_usage"

    id: int | None = Field(default=None, primary_key=True)
    # UUID, ändert sich nie: Kommt eine Meldung doppelt an, zählt der Server sie nur einmal.
    report_id: str = Field(unique=True)
    # Leer nur, wenn sich der Code nicht speichern ließ.
    project_code: str | None = None
    # Modellname beim Anbieter, nicht unsere ID aus ki_modelle.yaml.
    model: str
    input_tokens: int
    output_tokens: int
    # Kalendertag am Rechner des Betriebs, JJJJ-MM-TT.
    day: str
    created_at: datetime
    status: str = STATUS_OPEN
    reject_code: str | None = None
    sent_at: datetime | None = None
