"""Bau mit echtem freecadcmd als eigenem Prozess (wie später der Adapter).

Ohne FreeCAD werden diese Tests übersprungen (conftest.py, Marker `freecad`).
"""

import json
import os
import subprocess
from pathlib import Path

import pytest

from timbertalk_cad.settings import find_freecadcmd

CAD_DIR = Path(__file__).resolve().parent
EXAMPLES = CAD_DIR.parents[2] / "docs" / "schnittstellen" / "beispiele"
TIMEOUT_S = 120  # offener Punkt 5


def run_freecad(tmp_path, name, **changes):
    """Beispiel-Auftrag nach tmp_path kopieren, freecadcmd starten, result.json lesen."""
    job = json.loads((EXAMPLES / name).read_text(encoding="utf-8"))
    job["out_dir"] = str(tmp_path)
    job["params"].update(changes)
    job_path = tmp_path / "job.json"
    job_path.write_text(json.dumps(job), encoding="utf-8")

    # Eigene Einstellungsdateien je Lauf, damit FreeCAD nichts an der lokalen Installation ändert.
    command = [
        str(find_freecadcmd()),
        "--user-cfg", str(tmp_path / "user.cfg"),
        "--system-cfg", str(tmp_path / "system.cfg"),
        str(CAD_DIR / "run_job.py"),
    ]
    env = {**os.environ, "TIMBERTALK_JOB": str(job_path)}
    process = subprocess.run(command, env=env, capture_output=True, text=True, timeout=TIMEOUT_S, check=False)

    assert process.returncode == 0, process.stdout + process.stderr
    return json.loads((tmp_path / "result.json").read_text(encoding="utf-8"))


@pytest.mark.freecad
@pytest.mark.parametrize("name", ["job_1_stellplatz_5grad.json", "job_2_stellplaetze_25grad.json"])
def test_example_builds_fcstd(tmp_path, name):
    result = run_freecad(tmp_path, name)

    assert result["ok"] is True, result["errors"]
    assert result["files"]["fcstd"] == "carport.FCStd"
    assert (tmp_path / "carport.FCStd").stat().st_size > 0
    assert result["job_version"] == 1


@pytest.mark.freecad
def test_invalid_width_builds_nothing(tmp_path):
    example = json.loads((EXAMPLES / "result_fehler.json").read_text(encoding="utf-8"))

    result = run_freecad(tmp_path, "job_1_stellplatz_5grad.json", lichte_breite=260)

    assert result["ok"] is False
    assert result["errors"] == example["errors"]
    assert not (tmp_path / "carport.FCStd").exists()
