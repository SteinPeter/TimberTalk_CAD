"""Token je KI-Aufruf merken und Projektcodes vergeben.

Alles hier läuft in eigenen, kurzen Sitzungen: Wird die Sitzung der Anfrage zurückgerollt, bleiben
die Zahlen erhalten. Die KI hat Vorrang: Scheitert das Merken, steht es nur im Protokoll. Dort
steht nur die Fehlerart, denn die Texte von SQLAlchemy enthalten Werte aus der Datenbank.
"""

import logging
import secrets
import uuid
from collections.abc import Callable
from datetime import UTC, datetime

from sqlalchemy import update
from sqlmodel import Session, select

from timbertalk_cad.db import get_engine
from timbertalk_cad.features.assistant.models import CadAiDesign
from timbertalk_cad.features.designs.models import CadDesign
from timbertalk_cad.features.usage import sending
from timbertalk_cad.features.usage.models import CadAiUsage

logger = logging.getLogger(__name__)

# docs/schnittstelle-server.md: ohne I, L, O und U.
CODE_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
CODE_LENGTH = 8


def new_code() -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))


def ensure_code(table: type[CadDesign] | type[CadAiDesign], design_id: int) -> str:
    """Projektcode des Entwurfs. Beim ersten Mal wird er gewürfelt.

    Ein aus einem Carport übernommenes Modell ist dasselbe Bauvorhaben und bekommt dessen Code.
    """
    with Session(get_engine()) as session:
        design = session.get_one(table, design_id)
        if design.project_code:
            return design.project_code
        source = design.source_design_pk if table is CadAiDesign else None
    code = ensure_code(CadDesign, source) if source else new_code()
    with Session(get_engine()) as session:
        # Zwei gleichzeitige Anfragen: Die zweite ändert nichts mehr und liest den Code der ersten.
        # updated_at bleibt, sonst gälte der Carport als geändert.
        session.exec(update(table).where(table.id == design_id, table.project_code.is_(None)).values(project_code=code))
        code = session.exec(select(table.project_code).where(table.id == design_id)).one()
        session.commit()
    return code


def record(project_code: str | None, model: str, sent: int, received: int) -> None:
    """Einen Aufruf speichern und die Übertragung anstoßen. Ohne Token gibt es nichts zu melden."""
    if not sent and not received:
        return
    try:
        with Session(get_engine()) as session:
            session.add(CadAiUsage(
                report_id=str(uuid.uuid4()), project_code=project_code, model=model, input_tokens=sent,
                output_tokens=received, day=datetime.now().date().isoformat(), created_at=datetime.now(UTC),
            ))
            session.commit()
        sending.start()
    except Exception as error:
        logger.error("Verbrauch nicht gespeichert oder übertragen (%s): %d Token gesendet, %d erhalten", type(error).__name__, sent, received)


def recorder(table: type[CadDesign] | type[CadAiDesign], design_id: int) -> Callable[[str, int, int], None]:
    """Funktion für asking.ask(on_usage=…), die jeden Aufruf für diesen Entwurf merkt.

    Vorher muss die Sitzung der Anfrage ihre Transaktion beendet haben.
    """
    try:
        code = ensure_code(table, design_id)
    except Exception as error:
        logger.error("Projektcode nicht gespeichert (%s)", type(error).__name__)
        code = None
    return lambda model, sent, received: record(code, model, sent, received)
