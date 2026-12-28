"""Einstellungen aus Umgebungsvariablen bzw. .env."""

import os
import shutil
from pathlib import Path

from dotenv import dotenv_values
from pydantic_settings import BaseSettings, SettingsConfigDict

# Namen, unter denen freecadcmd auf dem PATH gesucht wird, wenn
# TIMBERTALK_FREECADCMD leer ist: Linux/macOS, Windows, Snap-Paket (Ubuntu).
FREECADCMD_NAMES = ("freecadcmd", "FreeCADCmd", "FreeCADCmd.exe", "freecad.cmd")

ENV_FILE = ".env"


class Settings(BaseSettings):
    # Dieselbe SQLite-Datei, die Team A (Modul A) nutzt.
    # Umgebungsvariable: TIMBERTALK_DB_PATH
    db_path: Path = Path("data/timbertalk.db")

    # Programm freecadcmd (FreeCAD ohne Oberfläche): voller Pfad oder Name.
    # Leer = auf dem PATH suchen (siehe FREECADCMD_NAMES).
    # Umgebungsvariable: TIMBERTALK_FREECADCMD
    freecadcmd: str = ""

    # Ordner für die Entwürfe, je Entwurf ein Unterordner <id>/ (relativ zu backend/).
    # Wird hier nicht angelegt. Umgebungsvariable: TIMBERTALK_DESIGNS_DIR
    designs_dir: Path = Path("data/designs")

    # Uni-Server für den Token-Verbrauch, ohne Pfad. Leer = nichts übertragen. Geprüft wird die
    # Adresse erst beim Benutzen, damit ein Tippfehler den Start nicht verhindert.
    # Umgebungsvariable: TIMBERTALK_USAGE_URL
    usage_url: str = ""

    # extra="ignore": In .env stehen auch Schlüssel und der Zugang zum Uni-Server, die keine Einstellungen sind.
    model_config = SettingsConfigDict(env_prefix="TIMBERTALK_", env_file=ENV_FILE, extra="ignore")


def get_settings() -> Settings:
    # Bei jedem Aufruf neu lesen, damit Tests die Umgebungsvariable setzen können.
    return Settings()


def read_key(name: str) -> str:
    """Schlüssel einer KI oder Zugang zum Uni-Server: erst Umgebungsvariable (auch eine leere zählt), dann .env. Sonst "".

    Wird bei jedem Aufruf neu gelesen und nirgends gespeichert.
    """
    if name in os.environ:
        return os.environ[name].strip()
    return (dotenv_values(ENV_FILE, interpolate=False).get(name) or "").strip()


def find_freecadcmd() -> Path | None:
    """Pfad zum Programm freecadcmd oder None, wenn es nicht gefunden wird."""
    configured = get_settings().freecadcmd.strip()
    names = (configured,) if configured else FREECADCMD_NAMES
    for name in names:
        found = shutil.which(name)
        if found:
            return Path(found)
    return None
