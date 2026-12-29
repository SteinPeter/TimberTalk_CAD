"""Einstieg für freecadcmd bei freien Modellen: job.json mit `parts` → result.json.

Aufruf und Ablauf wie run_job.py; von dort kommen Lesen, Fehler, Exporte und result.json.
"""

import sys
from pathlib import Path

# Wie in run_job.py: freecadcmd startet diese Datei als Skript, nicht als Teil des Pakets.
BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from timbertalk_cad.cad import build_carport, build_parts, read_parts, run_job  # noqa: E402

REQUIRED_FIELDS = ("job_version", "design_id", "parts", "outputs", "out_dir")
GLB_NAME = "modell.glb"
BOM_TITLE = "TimberTalk - Stückliste freies Modell"


def check_job(job):
    """Fehlerliste (`job_invalid`) für einen Auftrag mit Bauteilliste."""
    errors = run_job.check_missing(job, REQUIRED_FIELDS) + run_job.check_fields(job) + run_job.check_out_dir(job)
    if "parts" in job:
        problems = build_parts.part_problems(job["parts"])
        if job["parts"] == []:
            problems = ["parts enthält keine Bauteile."]
        errors += [run_job.make_error("job_invalid", problem) for problem in problems]
    return errors


def run(job_path, freecad_version):
    """Einen Auftrag abarbeiten. Ergebnis: (Zielordner, result-dict)."""
    job_path = Path(job_path)
    job, errors = run_job.load_job(job_path)
    errors = errors or check_job(job)
    target_dir = run_job.usable_out_dir(job) or job_path.parent
    if errors:
        return target_dir, run_job.make_result(job, freecad_version, errors=errors)

    try:
        doc = build_parts.build_model(job["parts"])
    except Exception as exc:  # noqa: BLE001 – FreeCAD wirft verschiedene Fehlerarten
        return target_dir, run_job.make_result(job, freecad_version, errors=[
            run_job.make_error("build_failed", "Das Modell ließ sich nicht bauen: {}".format(exc)),
        ])
    try:
        parts, bom, kennwerte, checks, errors, findings = read_parts.read_model(doc, len(job["parts"]))
        files = run_job.write_outputs(
            doc, target_dir, job["outputs"], bom, errors,
            fcstd_name=build_parts.FCSTD_NAME, glb_name=GLB_NAME, glb_parts=parts, title=BOM_TITLE,
        )
        listed = run_job.list_parts(lambda: read_parts.list_parts(doc, parts), errors)
    finally:
        build_carport.close_model(doc)
    result = run_job.make_result(
        job, freecad_version, files=files, bom=bom, kennwerte=kennwerte, checks=checks, errors=errors, parts=listed
    )
    # `checks` nennt höchstens 10 Teile je Satz. Hier steht jeder Befund einzeln.
    return target_dir, {**result, "befunde": findings}


# freecadcmd setzt __name__ auf den Dateinamen (siehe run_job.py).
if __name__ == "run_parts_job":
    raise SystemExit(run_job.main(run))
