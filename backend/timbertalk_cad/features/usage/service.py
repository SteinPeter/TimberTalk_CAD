"""Verbrauch je Projekt und Zustand der Übertragung für die Oberfläche."""

from datetime import UTC

from sqlalchemy import case, func
from sqlmodel import Session, col, select

from timbertalk_cad.errors import problem
from timbertalk_cad.features.assistant.models import CadAiDesign
from timbertalk_cad.features.designs.models import CadDesign
from timbertalk_cad.features.usage import sending
from timbertalk_cad.features.usage.models import STATUS_OPEN, STATUS_REJECTED, STATUS_SENT, CadAiUsage

PREVIEW_REPORTS = 3

STATE_OFF = "aus"
STATE_DONE = "aktuell"
STATE_WAITING = "wartet"
STATE_HALTED = "angehalten"


def count_of(status: str):
    return func.sum(case((CadAiUsage.status == status, 1), else_=0))


def describe_project(session: Session, code: str | None) -> tuple[str, str]:
    """Bezeichnung und Zusatz zu einem Projektcode. Beides verlässt den Betrieb nie."""
    if code is None:
        return "Ohne Projekt", ""
    carport = session.exec(select(CadDesign.id).where(CadDesign.project_code == code)).first()
    models = session.exec(select(CadAiDesign).where(CadAiDesign.project_code == code).order_by(CadAiDesign.id)).all()
    if carport is not None:
        numbers = ", ".join(f"#{model.id}" for model in models)
        words = "mit freiem Modell" if len(models) == 1 else "mit freien Modellen"
        return f"Carport-Entwurf #{carport}", f"{words} {numbers}" if models else ""
    if models:
        return f"Freies Modell #{models[0].id}", models[0].title
    return "Unbekanntes Projekt", ""


def list_projects(session: Session) -> list[dict]:
    """Eine Zeile je Projektcode, größte Summe zuerst."""
    sent, received = func.sum(CadAiUsage.input_tokens), func.sum(CadAiUsage.output_tokens)
    rows = session.exec(
        select(CadAiUsage.project_code, sent, received, count_of(STATUS_OPEN), count_of(STATUS_REJECTED))
        .group_by(CadAiUsage.project_code).order_by((sent + received).desc(), func.max(CadAiUsage.id).desc())
    ).all()
    result = []
    for code, input_tokens, output_tokens, waiting, rejected in rows:
        label, detail = describe_project(session, code)
        result.append({
            "code": code, "label": label, "detail": detail, "input_tokens": input_tokens, "output_tokens": output_tokens,
            "open": waiting, "rejected": rejected,
        })
    return result


def transfer_state(session: Session) -> dict:
    url, _, hint = sending.read_config()
    current = sending.current_state()
    waiting, rejected = session.exec(select(func.coalesce(count_of(STATUS_OPEN), 0), func.coalesce(count_of(STATUS_REJECTED), 0))).one()
    last = session.exec(select(func.max(CadAiUsage.sent_at))).one()
    if not url:
        state, message = STATE_OFF, f"Es wird nichts übertragen. {hint}".strip()
    elif current["halted"]:
        state, message = STATE_HALTED, current["message"]
    elif not waiting:
        state, message = STATE_DONE, "Alle Meldungen sind übertragen." if last else ""
    elif current["active"]:
        state, message = STATE_WAITING, "Die Meldungen werden gerade übertragen."
    else:
        state = STATE_WAITING
        message = current["message"] or "Offene Meldungen gehen mit der nächsten KI-Anfrage hinaus."
    return {
        "state": state, "message": message, "open": waiting, "rejected": rejected,
        "last_sent_at": last.replace(tzinfo=UTC).isoformat() if last else None,
        # Es wird gerade übertragen: Die Seite sieht gleich noch einmal nach.
        "active": bool(url) and current["active"],
    }


def preview(session: Session) -> dict | None:
    """Was übertragen wird, aus derselben Funktion wie die echte Anfrage. Sonst die letzte übertragene Meldung."""
    rows = sending.open_rows(session, PREVIEW_REPORTS) or session.exec(
        select(CadAiUsage).where(CadAiUsage.status == STATUS_SENT)
        .order_by(col(CadAiUsage.sent_at).desc(), col(CadAiUsage.id).desc()).limit(1)
    ).all()
    return sending.build_report(rows) if rows else None


def usage_response(session: Session) -> dict:
    return {"projects": list_projects(session), "transfer": transfer_state(session), "preview": preview(session)}


def send_now(session: Session) -> tuple[int, dict]:
    """Übertragung anstoßen, ohne zu warten."""
    if not sending.start(resume=True):
        hint = sending.read_config()[2] or "Adresse und Zugang fehlen in backend/.env."
        return 409, {"errors": [problem(None, "usage_not_configured", f"Es wird nichts übertragen. {hint}")]}
    return 202, transfer_state(session)
