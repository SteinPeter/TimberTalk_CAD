"""Einheitliches Fehlerformat aller Endpunkte: {"errors": [{node, code, meldung}]}."""

from fastapi.responses import JSONResponse


def problem(node: str | None, code: str, meldung: str) -> dict:
    return {"node": node, "code": code, "meldung": meldung}


def error_response(status_code: int, *problems: dict) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"errors": list(problems)})


def database_missing() -> JSONResponse:
    return error_response(
        503,
        problem(None, "db_missing", "Die Datenbank wurde nicht gefunden. Bitte TIMBERTALK_DB_PATH prüfen."),
    )
