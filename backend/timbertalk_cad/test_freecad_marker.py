"""Tests für das Finden von freecadcmd und das Überspringen der FreeCAD-Tests."""

import subprocess
import sys
from pathlib import Path

import pytest

from timbertalk_cad.conftest import freecad_skip_reason
from timbertalk_cad.settings import find_freecadcmd, get_settings


def test_defaults(monkeypatch, tmp_path):
    monkeypatch.delenv("TIMBERTALK_FREECADCMD", raising=False)
    monkeypatch.delenv("TIMBERTALK_DESIGNS_DIR", raising=False)
    monkeypatch.chdir(tmp_path)  # Ordner ohne .env

    settings = get_settings()

    assert settings.freecadcmd == ""
    assert settings.designs_dir == Path("data/designs")
    assert not (tmp_path / "data").exists()  # Ordner werden nicht angelegt


def test_without_freecad_tests_are_skipped(monkeypatch, tmp_path):
    # Leerer PATH, kein gesetzter Pfad: FreeCAD gibt es nicht.
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setenv("TIMBERTALK_FREECADCMD", "")

    assert find_freecadcmd() is None
    assert "TIMBERTALK_FREECADCMD" in freecad_skip_reason()


def test_configured_path_that_does_not_exist(monkeypatch, tmp_path):
    monkeypatch.setenv("TIMBERTALK_FREECADCMD", str(tmp_path / "gibt_es_nicht" / "freecadcmd"))

    assert find_freecadcmd() is None
    assert freecad_skip_reason() is not None


@pytest.mark.skipif(sys.platform == "win32", reason="Ausführbares Shell-Skript nur unter Linux/macOS")
def test_found_on_path_means_no_skip(monkeypatch, tmp_path):
    fake = tmp_path / "freecadcmd"
    fake.write_text("#!/bin/sh\n")
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setenv("TIMBERTALK_FREECADCMD", "")

    assert find_freecadcmd() == fake
    assert freecad_skip_reason() is None


@pytest.mark.freecad
def test_freecadcmd_runs():
    # Ohne FreeCAD übersprungen (nicht rot), mit FreeCAD ein kurzer Start.
    result = subprocess.run(
        [str(find_freecadcmd()), "--version"], capture_output=True, text=True, timeout=120, check=False
    )

    assert "FreeCAD" in result.stdout + result.stderr
