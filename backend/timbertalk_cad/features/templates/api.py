"""Endpunkte für Vorlagen. Nur Service-Aufrufe, keine Logik."""

from fastapi import APIRouter, Depends
from sqlmodel import Session

from timbertalk_cad.db import get_session
from timbertalk_cad.errors import database_missing, error_response, problem
from timbertalk_cad.features.templates import service

router = APIRouter(tags=["Vorlagen"])


@router.get("/templates/{template_id}")
def get_template(template_id: str, session: Session | None = Depends(get_session)):
    """Fragebogen der aktuellen Revision: nur gefragte Knoten, ohne Bedingungen."""
    if session is None:
        return database_missing()
    questionnaire = service.get_questionnaire(session, template_id)
    if questionnaire is None:
        return error_response(404, problem(None, "template_not_found", f"Die Vorlage „{template_id}“ gibt es nicht."))
    return questionnaire
