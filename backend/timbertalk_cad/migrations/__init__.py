"""Migrationen von Team B.

Jede Datei NNNN_name.sql ist eine Migration. Welche schon gelaufen sind,
steht in der eigenen Tabelle cad_schema_version, damit wir der
Migrationsverwaltung von Team A nicht in die Quere kommen.
Eine gelaufene Datei wird nie mehr geändert; Änderungen kommen als neue Datei.
"""

from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import Engine

MIGRATIONS_DIR = Path(__file__).resolve().parent

CREATE_VERSION_TABLE = """
CREATE TABLE IF NOT EXISTS cad_schema_version (
    version INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    applied_at DATETIME NOT NULL
)
"""


def migration_files() -> list[tuple[int, Path]]:
    files = sorted(MIGRATIONS_DIR.glob("[0-9][0-9][0-9][0-9]_*.sql"))
    return [(int(path.name[:4]), path) for path in files]


def split_statements(sql: str) -> list[str]:
    # Reicht für unsere DDL: keine Semikolons in Texten oder Triggern.
    lines = [line for line in sql.splitlines() if not line.strip().startswith("--")]
    return [part.strip() for part in "\n".join(lines).split(";") if part.strip()]


def run_migrations(engine: Engine) -> list[int]:
    """Führt alle noch fehlenden Migrationen aus, jede in einer eigenen Transaktion.

    Gibt die Nummern der neu ausgeführten Migrationen zurück.
    """
    with engine.begin() as connection:
        connection.exec_driver_sql(CREATE_VERSION_TABLE)
        applied = {row[0] for row in connection.exec_driver_sql("SELECT version FROM cad_schema_version")}

    newly_applied = []
    for version, path in migration_files():
        if version in applied:
            continue
        with engine.begin() as connection:
            for statement in split_statements(path.read_text(encoding="utf-8")):
                connection.exec_driver_sql(statement)
            connection.exec_driver_sql(
                "INSERT INTO cad_schema_version (version, name, applied_at) VALUES (?, ?, ?)",
                (version, path.stem, datetime.now(UTC).isoformat()),
            )
        newly_applied.append(version)
    return newly_applied
