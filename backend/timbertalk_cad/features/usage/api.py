"""Endpunkte für den Token-Verbrauch. Nur Service-Aufrufe, keine Logik."""

from fastapi import APIRouter, Depends
from sqlmodel import Session

from timbertalk_cad.db import get_session
from timbertalk_cad.errors import database_missing, error_response
from timbertalk_cad.features.usage import service

router = APIRouter(prefix="/usage", tags=["KI-Verbrauch"])


@router.get("")
def get_usage(session: Session | None = Depends(get_session)):
    if session is None:
        return database_missing()
    return service.usage_response(session)


@router.post("/send", status_code=202)
def send_usage(session: Session | None = Depends(get_session)):
    if session is None:
        return database_missing()
    status, payload = service.send_now(session)
    return payload if status == 202 else error_response(status, *payload["errors"])
