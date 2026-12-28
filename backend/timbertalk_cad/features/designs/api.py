"""Endpunkte für Entwürfe. Nur Service-Aufrufe, keine Logik."""

from typing import Any

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlmodel import Session

from timbertalk_cad.db import get_session
from timbertalk_cad.errors import database_missing, error_response, problem
from timbertalk_cad.features.builds import FILE_KINDS, MEDIA_TYPES, is_file_kind
from timbertalk_cad.features.designs import changes, deciding, service

router = APIRouter(tags=["Entwürfe"])


class DesignCreate(BaseModel):
    template_id: str


class AnswersPut(BaseModel):
    # Wert je Knoten-ID; null = keine Antwort. Alle bisherigen Antworten werden ersetzt.
    answers: dict[str, Any] = {}
    # Knoten, deren mitgesendeten Wert der Nutzer ausdrücklich bestätigt (confirm_if).
    confirmations: list[str] = []


class ChangeCreate(BaseModel):
    text: str
    # ID aus GET /ai/models
    model: str
    # Name eines Bauteils aus build.parts oder null
    teil: str | None = None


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


@router.post("/designs/{design_id}/build")
def build_design(design_id: int, session: Session | None = Depends(get_session)):
    if session is None:
        return database_missing()
    design = service.get_design(session, design_id)
    if design is None:
        return design_not_found(design_id)
    status, payload = service.build_design(session, design)
    return payload if status == 200 else error_response(status, *payload["errors"])


@router.post("/designs/{design_id}/changes")
def change_design(design_id: int, body: ChangeCreate, session: Session | None = Depends(get_session)):
    if session is None:
        return database_missing()
    design = service.get_design(session, design_id)
    if design is None:
        return design_not_found(design_id)
    status, payload = deciding.change_design(session, design, body.text, body.model, body.teil)
    return payload if status == 200 else error_response(status, *payload["errors"])


@router.post("/designs/{design_id}/changes/undo")
def undo_change(design_id: int, session: Session | None = Depends(get_session)):
    if session is None:
        return database_missing()
    design = service.get_design(session, design_id)
    if design is None:
        return design_not_found(design_id)
    status, payload = changes.undo_change(session, design)
    return payload if status == 200 else error_response(status, *payload["errors"])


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
    result = service.bom_response(design)
    return result if result is not None else not_built(design_id)


@router.get("/designs/{design_id}/files/{art}")
def get_file(design_id: int, art: str, session: Session | None = Depends(get_session)):
    if session is None:
        return database_missing()
    design = service.get_design(session, design_id)
    if design is None:
        return design_not_found(design_id)
    if not is_file_kind(art):
        kinds = ", ".join(FILE_KINDS)
        return error_response(404, problem(None, "unknown_file_type", f"Die Dateiart „{art}“ gibt es nicht. Möglich sind: {kinds}."))
    path = service.built_file(design, art)
    if path is None:
        return not_built(design_id)
    filename = {
        "fcstd": f"carport_{design_id}.FCStd", "csv": f"stueckliste_{design_id}.csv",
        "pdf": f"stueckliste_{design_id}.pdf", "glb": f"carport_{design_id}.glb",
    }[art]
    return FileResponse(path, filename=filename, media_type=MEDIA_TYPES[art])
