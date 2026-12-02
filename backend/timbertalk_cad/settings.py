"""Einstellungen aus Umgebungsvariablen bzw. .env."""

import shutil
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Namen, unter denen freecadcmd auf dem PATH gesucht wird, wenn
# TIMBERTALK_FREECADCMD leer ist: Linux/macOS, Windows, Snap-Paket (Ubuntu).
FREECADCMD_NAMES = ("freecadcmd", "FreeCADCmd", "FreeCADCmd.exe", "freecad.cmd")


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

    model_config = SettingsConfigDict(env_prefix="TIMBERTALK_", env_file=".env")


def get_settings() -> Settings:
    # Bei jedem Aufruf neu lesen, damit Tests die Umgebungsvariable setzen können.
    return Settings()


def find_freecadcmd() -> Path | None:
    """Pfad zum Programm freecadcmd oder None, wenn es nicht gefunden wird."""
    configured = get_settings().freecadcmd.strip()
    names = (configured,) if configured else FREECADCMD_NAMES
    for name in names:
        found = shutil.which(name)
        if found:
            return Path(found)
    return None
