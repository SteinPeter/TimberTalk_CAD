"""Startet FreeCAD als separaten Prozess und liest das Ergebnis des aktuellen Laufs."""

import json
import os
import subprocess
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory, gettempdir, mkdtemp

from timbertalk_cad.settings import find_freecadcmd

CAD_DIR = Path(__file__).resolve().parent
RESULT_FIELDS = {
    "ok": bool, "files": dict, "bom": list, "kennwerte": dict,
    "checks": list, "errors": list,
}


def _failure(job, code, message):
    return {
        "job_version": job.get("job_version"), "ok": False, "freecad_version": None,
        "files": {}, "bom": [], "kennwerte": {}, "checks": [],
        "errors": [{"code": code, "meldung": message}],
    }


def _config_parent(out_dir):
    temp = Path(gettempdir())
    if os.name != "nt" or str(temp).isascii():
        return temp
    # FreeCADCmd unter Windows akzeptiert den Jobpfad mit Unicode, die
    # Konfigurationsargumente aber nur mit ASCII.
    for candidate in (out_dir, *(Path(p) for p in (os.environ.get("PUBLIC"),) if p)):
        if candidate.is_absolute() and str(candidate).isascii() and candidate.is_dir():
            return candidate
    raise OSError("Für die FreeCAD-Konfiguration ist ein ASCII-Pfad nötig. Bitte TEMP oder den Datenordner entsprechend setzen.")


def run_job(job: dict, *, timeout_s: float = 120) -> dict:
    """Führt einen Auftrag im angegebenen Entwurfsordner aus.

    Artefakte landen in einem eigenen Laufunterordner. Die zurückgegebenen
    Dateipfade sind relativ zum Entwurfsordner.
    """
    executable = find_freecadcmd()
    if executable is None:
        return _failure(job, "freecad_failed", "FreeCADCmd wurde nicht gefunden.")
    try:
        out_dir = Path(job["out_dir"]).resolve()
        out_dir.mkdir(parents=True, exist_ok=True)
        run_dir = Path(mkdtemp(prefix="run-", dir=out_dir))
        job_path = run_dir / "job.json"
        payload = {**job, "out_dir": str(run_dir)}
        params = payload.get("params")
        if isinstance(params, dict) and isinstance(params.get("dachwinkel"), Decimal):
            # Der CAD-Vertrag verlangt für Winkel eine JSON-Zahl in Grad.
            payload["params"] = {**params, "dachwinkel": float(params["dachwinkel"])}
        job_path.write_text(json.dumps(payload, allow_nan=False), encoding="utf-8")
        with TemporaryDirectory(prefix="tt-freecad-", dir=_config_parent(out_dir)) as config:
            cfg = Path(config)
            subprocess.run(
                [str(executable.absolute()), "--user-cfg", str(cfg / "user.cfg"),
                 "--system-cfg", str(cfg / "system.cfg"), "run_job.py"],
                cwd=CAD_DIR, env={**os.environ, "TIMBERTALK_JOB": str(job_path)},
                capture_output=True, timeout=timeout_s, check=False,
            )
    except subprocess.TimeoutExpired:
        return _failure(job, "freecad_timeout", "FreeCAD hat das Zeitlimit überschritten.")
    except (OSError, ValueError, KeyError) as exc:
        return _failure(job, "freecad_failed", f"FreeCAD konnte nicht ausgeführt werden: {exc}")

    try:
        result = json.loads((run_dir / "result.json").read_text(encoding="utf-8"))
        if (
            not isinstance(result, dict)
            or not all(isinstance(result.get(key), kind) for key, kind in RESULT_FIELDS.items())
            or "job_version" not in result
            or not isinstance(result.get("freecad_version"), str)
        ):
            raise ValueError("Ergebnis hat nicht das erwartete Format.")
        for name in result["files"].values():
            if not isinstance(name, str) or Path(name).name != name or not (run_dir / name).is_file():
                raise ValueError("Eine gemeldete Ausgabedatei fehlt oder hat einen ungültigen Namen.")
    except (OSError, ValueError) as exc:
        return _failure(job, "result_missing", f"FreeCAD lieferte kein gültiges Ergebnis: {exc}")

    result["files"] = {kind: f"{run_dir.name}/{name}" for kind, name in result["files"].items()}
    return result
