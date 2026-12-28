"""Gemeinsame Test-Hilfen: eigene temporäre SQLite-Datei je Test, nie die echte Datenbank."""

import copy
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from timbertalk_cad.main import app
from timbertalk_cad.settings import find_freecadcmd

CARPORT_YAML = Path(__file__).resolve().parent / "seeds" / "carport.yaml"


# --- Tests mit FreeCAD ----------------------------------------------------------


def freecad_skip_reason() -> str | None:
    """Grund zum Überspringen der FreeCAD-Tests oder None, wenn freecadcmd gefunden wird."""
    if find_freecadcmd() is not None:
        return None
    return (
        "FreeCAD nicht gefunden: TIMBERTALK_FREECADCMD setzen oder freecadcmd auf den PATH legen "
        "(siehe README, Abschnitt „FreeCAD“)."
    )


def pytest_collection_modifyitems(config, items):
    """Tests mit @pytest.mark.freecad werden übersprungen, wenn freecadcmd fehlt."""
    reason = freecad_skip_reason()
    if reason is None:
        return
    for item in items:
        if "freecad" in item.keywords:
            item.add_marker(pytest.mark.skip(reason=reason))


# --- Datenbank und App -----------------------------------------------------------


@pytest.fixture
def db_file(tmp_path, monkeypatch) -> Path:
    """Leere SQLite-Datei; TIMBERTALK_DB_PATH zeigt darauf."""
    path = tmp_path / "test.db"
    path.touch()
    monkeypatch.setenv("TIMBERTALK_DB_PATH", str(path))
    return path


@pytest.fixture
def client(db_file) -> TestClient:
    """App mit Start-Ablauf: Migrationen laufen, carport.yaml ist geladen."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def carport() -> dict:
    """Frische Kopie des Carport-Baums als dict (darf im Test verändert werden)."""
    return copy.deepcopy(_carport_cache())


_cache: dict = {}


def _carport_cache() -> dict:
    if "carport" not in _cache:
        _cache["carport"] = yaml.safe_load(CARPORT_YAML.read_text(encoding="utf-8"))
    return _cache["carport"]


# Antworten der beiden Demo-Fälle (docs/schnittstellen/beispiele/job_*.json).
COMMON_ANSWERS = {
    "intended_use": "vehicle_parking",
    "inner_depth": 5000,
    "inner_clear_height": 2500,
    "width_limit_status": "unlimited",
    "depth_limit_status": "unlimited",
    "height_limit_status": "unlimited",
    "roof_form": "mono_pitch",
    "roof_fall_direction": "front",
    "post_section_width": 140,
    "post_section_depth": 140,
    "beam_section_width": 140,
    "beam_section_height": 220,
    "roof_overhang": 250,
}
DEMO_ONE = {**COMMON_ANSWERS, "parking_spaces": 1, "inner_width": 3200, "roof_pitch": 5}
DEMO_TWO = {**COMMON_ANSWERS, "parking_spaces": 2, "inner_width": 6200, "roof_pitch": 25}


# --- Freies Modell ----------------------------------------------------------------


def make_part(name, start, end, section=(100, 100), kind="Balken", material="KVH Fichte", roll=0) -> dict:
    """Ein Bauteil im Format der KI-Antwort und von job.json."""
    return {
        "name": name, "bauteil": kind, "material": material, "breite_mm": section[0], "hoehe_mm": section[1],
        "start": dict(zip("xyz", start)), "ende": dict(zip("xyz", end)), "drehung_grad": roll,
    }


def terrace_parts() -> list[dict]:
    """Terrassendach wie in den Zielbildern: 16 Bauteile, schräge Sparren, zwei Kopfbänder."""
    parts = []
    for number, x in enumerate((60, 2000, 3940), start=1):
        parts.append(make_part(f"Pfosten vorne {number}", (x, 60, 0), (x, 60, 2200), (120, 120), "Pfosten"))
        parts.append(make_part(f"Pfosten hinten {number}", (x, 2940, 0), (x, 2940, 2700), (120, 120), "Pfosten"))
    parts.append(make_part("Pfette vorne", (0, 60, 2300), (4000, 60, 2300), (120, 200), "Pfette"))
    parts.append(make_part("Pfette hinten", (0, 2940, 2800), (4000, 2940, 2800), (120, 200), "Pfette"))
    for number in range(6):
        x = 40 + 784 * number
        parts.append(make_part(f"Sparren {number + 1}", (x, -300, 2419), (x, 3300, 3044), (80, 160), "Sparren"))
    parts.append(make_part("Kopfband links", (120, 60, 1720), (600, 60, 2200), (80, 100), "Kopfband"))
    parts.append(make_part("Kopfband rechts", (3880, 60, 1720), (3400, 60, 2200), (80, 100), "Kopfband"))
    return parts
