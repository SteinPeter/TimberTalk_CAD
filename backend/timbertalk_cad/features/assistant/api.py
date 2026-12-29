"""Endpunkte für freie Modelle mit KI. Nur Service-Aufrufe, keine Logik."""

from typing import Literal

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlmodel import Session

from timbertalk_cad.db import get_session
from timbertalk_cad.errors import database_missing, error_response, problem
from timbertalk_cad.features.assistant import service
from timbertalk_cad.features.builds import FILE_KINDS, MEDIA_TYPES, is_file_kind

router = APIRouter(prefix="/ai", tags=["Freie Modelle mit KI"])


class MessageCreate(BaseModel):
    text: str
    # ID aus GET /ai/models
    model: str
    # Name eines Bauteils der neuesten Version oder null
    teil: str | None = None


class CorrectionCreate(BaseModel):
    # ID aus GET /ai/models
    model: str


class PartEdit(BaseModel):
    teil: str
    umfang: Literal["teil", "bauteilart"] = "teil"
    # Nicht genannte Felder bleiben, wie sie sind.
    breite_mm: int | None = None
    hoehe_mm: int | None = None
    material: str | None = None
    loeschen: bool = False


def design_not_found(design_id: int):
    return error_response(404, problem(None, "not_found", f"Das freie Modell {design_id} gibt es nicht."))


def not_built(design_id: int):
    return error_response(404, problem(None, "not_built", f"Das freie Modell {design_id} ist noch nicht gebaut."))


@router.get("/models")
def get_models():
    return service.models_response()


@router.post("/designs", status_code=201)
def create_design(session: Session | None = Depends(get_session)):
    if session is None:
        return database_missing()
    return service.design_response(session, service.create_design(session))


@router.get("/designs/{design_id}")
def get_design(design_id: int, session: Session | None = Depends(get_session)):
    if session is None:
        return database_missing()
    design = service.get_design(session, design_id)
    if design is None:
        return design_not_found(design_id)
    return service.design_response(session, design)


@router.post("/designs/{design_id}/messages")
def send_message(design_id: int, body: MessageCreate, session: Session | None = Depends(get_session)):
    if session is None:
        return database_missing()
    design = service.get_design(session, design_id)
    if design is None:
        return design_not_found(design_id)
    status, payload = service.send_message(session, design, body.text, body.model, body.teil)
    return payload if status == 200 else error_response(status, *payload["errors"])


@router.post("/designs/{design_id}/corrections")
def correct_design(design_id: int, body: CorrectionCreate, session: Session | None = Depends(get_session)):
    if session is None:
        return database_missing()
    design = service.get_design(session, design_id)
    if design is None:
        return design_not_found(design_id)
    status, payload = service.correct_design(session, design, body.model)
    return payload if status == 200 else error_response(status, *payload["errors"])


@router.post("/designs/{design_id}/edits")
def edit_design(design_id: int, body: PartEdit, session: Session | None = Depends(get_session)):
    if session is None:
        return database_missing()
    design = service.get_design(session, design_id)
    if design is None:
        return design_not_found(design_id)
    changes = body.model_dump(include={"breite_mm", "hoehe_mm", "material"}, exclude_none=True)
    status, payload = service.edit_design(session, design, body.teil, body.umfang, changes, body.loeschen)
    return payload if status == 200 else error_response(status, *payload["errors"])


@router.post("/designs/{design_id}/build")
def build_design(design_id: int, session: Session | None = Depends(get_session)):
    if session is None:
        return database_missing()
    design = service.get_design(session, design_id)
    if design is None:
        return design_not_found(design_id)
    status, payload = service.build_design(session, design)
    return payload if status == 200 else error_response(status, *payload["errors"])


@router.get("/designs/{design_id}/bom")
def get_bom(design_id: int, session: Session | None = Depends(get_session)):
    if session is None:
        return database_missing()
    design = service.get_design(session, design_id)
    if design is None:
        return design_not_found(design_id)
    result = service.bom_response(session, design)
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
    path = service.built_file(session, design, art)
    if path is None:
        return not_built(design_id)
    filename = {
        "fcstd": f"modell_{design_id}.FCStd", "csv": f"stueckliste_modell_{design_id}.csv",
        "pdf": f"stueckliste_modell_{design_id}.pdf", "glb": f"modell_{design_id}.glb",
    }[art]
    return FileResponse(path, filename=filename, media_type=MEDIA_TYPES[art])
