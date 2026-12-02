"""Endpunkte für Entwürfe. Nur Service-Aufrufe, keine Logik."""

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlmodel import Session

from timbertalk_cad.db import get_session
from timbertalk_cad.errors import database_missing, error_response, problem
from timbertalk_cad.features.designs import service

router = APIRouter(tags=["Entwürfe"])


class DesignCreate(BaseModel):
    template_id: str


class AnswersPut(BaseModel):
    # Wert je Knoten-ID; null = keine Antwort. Alle bisherigen Antworten werden ersetzt.
    answers: dict[str, Any] = {}
    # Knoten, deren mitgesendeten Wert der Nutzer ausdrücklich bestätigt (confirm_if).
    confirmations: list[str] = []


def design_not_found(design_id: int):
    return error_response(404, problem(None, "not_found", f"Entwurf {design_id} gibt es nicht."))


@router.post("/designs", status_code=201)
def create_design(body: DesignCreate, session: Session | None = Depends(get_session)):
    if session is None:
        return database_missing()
    design = service.create_design(session, body.template_id)
    if design is None:
        return error_response(404, problem(None, "template_not_found", f"Die Vorlage „{body.template_id}“ gibt es nicht."))
    return service.design_response(session, design)


@router.get("/designs/{design_id}")
def get_design(design_id: int, session: Session | None = Depends(get_session)):
    if session is None:
        return database_missing()
    design = service.get_design(session, design_id)
    if design is None:
        return design_not_found(design_id)
    return service.design_response(session, design)


@router.put("/designs/{design_id}/answers")
def put_answers(design_id: int, body: AnswersPut, session: Session | None = Depends(get_session)):
    if session is None:
        return database_missing()
    design = service.get_design(session, design_id)
    if design is None:
        return design_not_found(design_id)
    return service.put_answers(session, design, body.answers, body.confirmations)


# --- Platzhalter bis B02 -------------------------------------------------------
# Antworten schon jetzt im vereinbarten Format, damit das Frontend auf
# 404 not_built reagieren kann. B02 ersetzt sie durch die echte Logik.


def not_built(design_id: int):
    return error_response(
        404, problem(None, "not_built", f"Entwurf {design_id} ist noch nicht gebaut. Bitte zuerst das Modell bauen lassen.")
    )


@router.get("/designs/{design_id}/bom")
def get_bom(design_id: int, session: Session | None = Depends(get_session)):
    if session is None:
        return database_missing()
    design = service.get_design(session, design_id)
    if design is None:
        return design_not_found(design_id)
    if not service.is_built(design):
        return not_built(design_id)
    raise NotImplementedError("Stückliste kommt mit B02.")  # vor B02 nicht erreichbar


@router.get("/designs/{design_id}/files/{art}")
def get_file(design_id: int, art: str, session: Session | None = Depends(get_session)):
    if session is None:
        return database_missing()
    design = service.get_design(session, design_id)
    if design is None:
        return design_not_found(design_id)
    if not service.is_file_kind(art):
        kinds = ", ".join(service.FILE_KINDS)
        return error_response(404, problem(None, "unknown_file_type", f"Die Dateiart „{art}“ gibt es nicht. Möglich sind: {kinds}."))
    if not service.is_built(design):
        return not_built(design_id)
    raise NotImplementedError("Dateien kommen mit B02.")  # vor B02 nicht erreichbar
