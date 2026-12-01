"""Verbindung zur SQLite-Datei von Team A.

Die Datei wird nie angelegt: Die Verbindung öffnet sie im Modus "rw"
und schlägt fehl, wenn sie fehlt.
"""

import sqlite3
from collections.abc import Iterator

from sqlalchemy import Engine
from sqlmodel import Session, create_engine, text

from timbertalk_cad.settings import get_settings


def db_exists() -> bool:
    return get_settings().db_path.is_file()


def get_engine() -> Engine:
    uri = get_settings().db_path.resolve().as_uri() + "?mode=rw"

    def connect() -> sqlite3.Connection:
        connection = sqlite3.connect(uri, uri=True, check_same_thread=False, autocommit=True)
        # Nur für diese Verbindung: Fremdschlüssel prüfen. Muss außerhalb
        # einer Transaktion stehen, sonst wirkt das PRAGMA nicht.
        connection.execute("PRAGMA foreign_keys = ON")
        # Ab hier läuft alles in Transaktionen, auch CREATE TABLE.
        # So bleibt eine fehlgeschlagene Migration ohne halbe Tabellen.
        connection.autocommit = False
        return connection

    return create_engine("sqlite://", creator=connect)


def get_session() -> Iterator[Session | None]:
    """FastAPI-Abhängigkeit. Liefert None, wenn die Datenbank-Datei fehlt."""
    if not db_exists():
        yield None
        return
    with Session(get_engine()) as session:
        yield session


def check_connection() -> bool:
    if not db_exists():
        return False
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except Exception:
        return False
