"""Einstieg für freecadcmd: job.json lesen und prüfen, bauen, result.json schreiben.

Aufruf (z. B. durch den Adapter des Backends):

    TIMBERTALK_JOB=<out_dir>/job.json  freecadcmd <backend>/timbertalk_cad/cad/run_job.py

- Der Pfad kommt über die Umgebungsvariable, weil freecadcmd zusätzliche
  Argumente selbst als Dateien deutet.
- result.json wird IMMER geschrieben, auch bei Fehlern (dann `ok: false`).
  Ziel ist `out_dir`; ist `out_dir` nicht brauchbar, der Ordner von job.json.
- Rückgabewert des Prozesses: 0 = result.json geschrieben, sonst 1.
  Fehlt result.json, meldet der Adapter selbst `result_missing`.

Läuft im Python von FreeCAD (3.11): nur Standardbibliothek, kein pydantic.
FreeCAD wird nur beim eigentlichen Bau gebraucht (build_carport.build_model). Lesen, Prüfen
und result.json laufen ohne FreeCAD und werden in CI getestet.
"""

import json
import os
import sys
import traceback
from pathlib import Path

# freecadcmd startet diese Datei als Skript, nicht als Teil des Pakets. Damit
# `timbertalk_cad.cad...` importierbar ist, muss der Ordner backend/ auf sys.path.
# In pytest ist er es schon (Paket installiert); dann ändert sich nichts.
BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from timbertalk_cad.cad import build_carport  # noqa: E402

JOB_VERSION = 1
JOB_ENV = "TIMBERTALK_JOB"
RESULT_NAME = "result.json"
KNOWN_OUTPUTS = ("fcstd", "csv", "pdf", "glb")
REQUIRED_FIELDS = ("job_version", "design_id", "template", "template_revision", "params", "outputs", "out_dir")

# Aliase der FreeCAD-Tabelle `Params` (docs/schnittstellen.md, Abschnitt 1).
# Das ist die Sprache des CAD-Modells, nicht der Fragebogen: Welche Fragen
# gestellt werden, steht weiter nur in der Datenbank.
COUNT_ALIASES = ("stellplaetze",)
LENGTH_ALIASES = (
    "lichte_breite", "lichte_tiefe", "lichte_hoehe", "pfosten", "traeger_tiefe", "traeger_hoehe",
    "dach_ueberstand", "dach_dicke", "sparren_breite", "sparren_hoehe", "sparren_abstand_max",
    "kopfband_ausladung", "kopfband_breite", "kopfband_staerke",
)
ANGLE_ALIASES = ("dachwinkel",)
PARAM_ALIASES = COUNT_ALIASES + LENGTH_ALIASES + ANGLE_ALIASES


def make_error(code, meldung):
    """Ein Eintrag für `errors` in result.json."""
    return {"code": code, "meldung": meldung}


def _is_int(value):
    # bool ist in Python auch ein int – als Maß aber sinnlos.
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value):
    return _is_int(value) or isinstance(value, float)


def check_params(params):
    """Fehlerliste (`job_invalid`) für fehlende, unbekannte oder falsch getippte Aliase."""
    errors = []
    missing = [alias for alias in PARAM_ALIASES if alias not in params]
    unknown = sorted(alias for alias in params if alias not in PARAM_ALIASES)
    if missing:
        errors.append(make_error("job_invalid", "In params fehlen die Werte: " + ", ".join(missing) + "."))
    if unknown:
        errors.append(make_error("job_invalid", "params enthält unbekannte Werte: " + ", ".join(unknown) + "."))

    for alias in COUNT_ALIASES + LENGTH_ALIASES:
        if alias in params and not _is_int(params[alias]):
            einheit = "Anzahl" if alias in COUNT_ALIASES else "Maß in mm"
            errors.append(make_error(
                "job_invalid", "params.{} muss eine ganze Zahl sein ({}), nicht {!r}.".format(alias, einheit, params[alias])
            ))
    for alias in ANGLE_ALIASES:
        if alias in params and not _is_number(params[alias]):
            errors.append(make_error(
                "job_invalid", "params.{} muss eine Zahl in Grad sein, nicht {!r}.".format(alias, params[alias])
            ))
    return errors


def read_job(job_path):
    """job.json lesen und die Form prüfen. Ergebnis: (job oder None, Fehlerliste)."""
    job_path = Path(job_path)
    if not job_path.is_file():
        return None, [make_error("job_invalid", "Die Auftragsdatei job.json fehlt: {}".format(job_path))]
    try:
        job = json.loads(job_path.read_text(encoding="utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        return None, [make_error("job_invalid", "job.json ist kein gültiges JSON: {}".format(exc))]
    if not isinstance(job, dict):
        return None, [make_error("job_invalid", "job.json muss ein JSON-Objekt sein.")]

    # Die Version zuerst: Bei einer fremden Version sind alle weiteren Felder unsicher.
    version = job.get("job_version")
    if not _is_int(version) or version != JOB_VERSION:
        return job, [make_error(
            "job_invalid", "job_version {!r} wird nicht unterstützt, erwartet wird {}.".format(version, JOB_VERSION)
        )]

    errors = []
    missing = [field for field in REQUIRED_FIELDS if field not in job]
    if missing:
        errors.append(make_error("job_invalid", "In job.json fehlen die Felder: " + ", ".join(missing) + "."))

    params = job.get("params")
    if "params" in job and not isinstance(params, dict):
        errors.append(make_error("job_invalid", "params muss ein JSON-Objekt sein."))
    elif isinstance(params, dict):
        errors.extend(check_params(params))

    outputs = job.get("outputs")
    if "outputs" in job:
        if not isinstance(outputs, list) or any(art not in KNOWN_OUTPUTS for art in outputs):
            errors.append(make_error(
                "job_invalid", "outputs muss eine Liste aus {} sein, nicht {!r}.".format(", ".join(KNOWN_OUTPUTS), outputs)
            ))

    if "out_dir" in job and usable_out_dir(job) is None:
        errors.append(make_error(
            "job_invalid", "out_dir muss ein vorhandener Ordner mit absolutem Pfad sein: {!r}".format(job.get("out_dir"))
        ))
    return job, errors


def usable_out_dir(job):
    """out_dir als Path, wenn es ein vorhandener absoluter Ordner ist, sonst None."""
    out_dir = job.get("out_dir") if isinstance(job, dict) else None
    if not isinstance(out_dir, str) or not out_dir:
        return None
    path = Path(out_dir)
    if not path.is_absolute() or not path.is_dir():
        return None
    return path


def make_result(job, freecad_version, files=None, bom=None, kennwerte=None, checks=None, errors=None):
    """result.json als dict im Format von docs/schnittstellen.md, Abschnitt 2.

    `ok` ist genau dann true, wenn es keine Fehler gibt.
    """
    errors = list(errors or [])
    version = job.get("job_version") if isinstance(job, dict) else None
    return {
        # Unverändert zurück; konnte job.json nicht gelesen werden: null.
        "job_version": version if _is_int(version) else None,
        "ok": not errors,
        "freecad_version": freecad_version,
        "files": dict(files or {}),
        "bom": list(bom or []),
        "kennwerte": dict(kennwerte or {}),
        "checks": list(checks or []),
        "errors": errors,
    }


def write_result(directory, result):
    """result.json schreiben: erst in eine Hilfsdatei, dann umbenennen.

    So liest der Adapter nie eine halb geschriebene Datei.
    """
    directory = Path(directory)
    target = directory / RESULT_NAME
    temp = directory / (RESULT_NAME + ".tmp")
    temp.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(str(temp), str(target))
    return target


def run(job_path, freecad_version):
    """Einen Auftrag abarbeiten. Ergebnis: (Zielordner, result-dict). Schreibt selbst nichts."""
    job_path = Path(job_path)
    job, errors = read_job(job_path)
    target_dir = usable_out_dir(job) or job_path.parent
    if errors:
        return target_dir, make_result(job, freecad_version, errors=errors)

    # Werte gegen das Modell prüfen, BEVOR gebaut wird: bei Fehlern entsteht keine Datei.
    params = job["params"]
    errors = build_carport.check_values(params)
    if errors:
        return target_dir, make_result(job, freecad_version, errors=errors)

    try:
        doc = build_carport.build_model(params)
    except Exception as exc:  # noqa: BLE001 – FreeCAD wirft verschiedene Fehlerarten
        return target_dir, make_result(job, freecad_version, errors=[
            make_error("build_failed", "Das Modell ließ sich nicht bauen: {}".format(exc)),
        ])

    files = {}
    errors = []
    try:
        if "fcstd" in job["outputs"]:
            files["fcstd"] = build_carport.save_model(doc, target_dir)
    except Exception as exc:  # noqa: BLE001
        errors.append(make_error("export_failed", "carport.FCStd konnte nicht gespeichert werden: {}".format(exc)))
    finally:
        build_carport.close_model(doc)

    # Vorläufig, bis read_bom.py die Stückliste aus dem Modell liest.
    checks = [{
        "id": "stueckliste_noch_nicht_gelesen",
        "ok": False,
        "meldung": "Die Stückliste wird noch nicht aus dem Modell gelesen (read_bom.py folgt).",
    }]
    return target_dir, make_result(job, freecad_version, files=files, checks=checks, errors=errors)


def main():
    """Nur in freecadcmd: Version von FreeCAD lesen, Auftrag abarbeiten, result.json schreiben."""
    import FreeCAD as App  # erst hier: die übrigen Funktionen laufen auch ohne FreeCAD

    if App.GuiUp:
        print("run_job.py ist für freecadcmd (ohne Oberfläche) gedacht.", file=sys.stderr)
        return 1
    freecad_version = ".".join(App.Version()[:3])

    job_env = os.environ.get(JOB_ENV, "").strip()
    if not job_env:
        # Ohne Pfad wissen wir nicht, wohin result.json gehört.
        print("Umgebungsvariable {} fehlt (Pfad zu job.json).".format(JOB_ENV), file=sys.stderr)
        return 1
    job_path = Path(job_env)

    try:
        target_dir, result = run(job_path, freecad_version)
    except Exception as exc:  # noqa: BLE001 – jeder Absturz muss in result.json landen
        traceback.print_exc()
        target_dir = job_path.parent
        result = make_result(None, freecad_version, errors=[
            make_error("build_failed", "Unerwarteter Fehler im Bauskript: {}: {}".format(type(exc).__name__, exc)),
        ])

    try:
        write_result(target_dir, result)
    except OSError:
        traceback.print_exc()
        return 1
    return 0


# freecadcmd führt diese Datei mit __name__ == "run_job" aus (nicht "__main__").
# Beim Import in pytest heißt das Modul "timbertalk_cad.cad.run_job" – dann läuft nichts.
if __name__ == "run_job":
    raise SystemExit(main())
