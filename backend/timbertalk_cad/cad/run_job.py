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
import math
import os
import re
import sys
import tempfile
import traceback
from pathlib import Path

# freecadcmd startet diese Datei als Skript, nicht als Teil des Pakets. Damit
# `timbertalk_cad.cad...` importierbar ist, muss der Ordner backend/ auf sys.path.
# In pytest ist er es schon (Paket installiert); dann ändert sich nichts.
BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from timbertalk_cad.cad import build_carport, export_bom, export_glb, read_bom  # noqa: E402

JOB_VERSION = 1
JOB_ENV = "TIMBERTALK_JOB"
RESULT_NAME = "result.json"
KNOWN_OUTPUTS = ("fcstd", "csv", "pdf", "glb")
REQUIRED_FIELDS = ("job_version", "design_id", "template", "template_revision", "params", "outputs", "out_dir")
# Dieses Bauskript baut nur die Vorlage "carport" (template_id aus der YAML).
TEMPLATE_ID = "carport"
# Formen von template_revision (docs/schnittstellen.md, Abschnitt 4):
# Entwurf "0.1.0-draft.N", nach Abnahme "MAJOR.MINOR.PATCH".
TEMPLATE_REVISION_PATTERN = re.compile(r"\d+\.\d+\.\d+(-draft\.\d+)?")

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

# FreeCAD speichert Zahlen (Tabelle, Quantity) als double. Ganze Zahlen darüber sind dort
# nicht mehr genau darstellbar (ab ~1.8e308 gar nicht mehr): Das Modell hätte einen anderen
# Wert als der Auftrag. Das ist die Grenze der Zahlendarstellung, keine Bauregel.
MAX_EXACT_INT = 2 ** 53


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


def check_representable(params):
    """Fehlerliste (`params_invalid`) für ganze Zahlen, die FreeCAD nicht genau darstellen kann.

    Der Typ ist richtig (sonst job_invalid in check_params), aber der Wert passt nicht ins Modell.
    """
    errors = []
    for alias in PARAM_ALIASES:
        value = params.get(alias)
        if _is_int(value) and abs(value) > MAX_EXACT_INT:
            errors.append(make_error(
                "params_invalid",
                "params.{} ist zu groß für das CAD-Modell: Ganze Zahlen über {} kann FreeCAD nicht genau "
                "speichern.".format(alias, MAX_EXACT_INT),
            ))
    return errors


def _object_without_duplicates(pairs):
    # Pythons json nimmt bei doppelten Schlüsseln still den letzten Wert – hier ein Fehler.
    seen = set()
    for key, _ in pairs:
        if key in seen:
            raise ValueError("der Schlüssel {!r} kommt mehrfach vor".format(key))
        seen.add(key)
    return dict(pairs)


def _reject_constant(name):
    # NaN, Infinity und -Infinity sind kein Standard-JSON (Python liest sie sonst als float).
    raise ValueError("{} ist kein gültiger JSON-Wert".format(name))


def _finite_float(text):
    # Sehr große Zahlen wie 1e400 würden sonst zu inf.
    value = float(text)
    if not math.isfinite(value):
        raise ValueError("die Zahl {} ist zu groß".format(text))
    return value


def parse_job_text(text):
    """job.json streng lesen: keine doppelten Schlüssel, kein NaN/Infinity. Wirft ValueError."""
    return json.loads(
        text,
        object_pairs_hook=_object_without_duplicates,
        parse_constant=_reject_constant,
        parse_float=_finite_float,
    )


def check_fields(job):
    """Fehlerliste (`job_invalid`) für die Felder außer params und out_dir (Abschnitt 1)."""
    errors = []
    if "design_id" in job and not _is_int(job["design_id"]):
        errors.append(make_error(
            "job_invalid", "design_id muss eine ganze Zahl sein, nicht {!r}.".format(job["design_id"])
        ))
    if "template" in job and job["template"] != TEMPLATE_ID:
        errors.append(make_error(
            "job_invalid", "template {!r} wird nicht gebaut, erwartet wird {!r}.".format(job["template"], TEMPLATE_ID)
        ))
    if "template_revision" in job:
        revision = job["template_revision"]
        if not isinstance(revision, str) or not TEMPLATE_REVISION_PATTERN.fullmatch(revision):
            errors.append(make_error(
                "job_invalid",
                "template_revision muss die Form 0.1.0-draft.N oder MAJOR.MINOR.PATCH haben, nicht {!r}.".format(revision),
            ))
    if "outputs" in job:
        outputs = job["outputs"]
        valid = (
            isinstance(outputs, list)
            and all(isinstance(art, str) and art in KNOWN_OUTPUTS for art in outputs)
            and len(set(outputs)) == len(outputs)  # Teilmenge: jede Art höchstens einmal
        )
        if not valid:
            errors.append(make_error(
                "job_invalid",
                "outputs muss eine Teilmenge von {} sein (jede Art einmal), nicht {!r}.".format(
                    ", ".join(KNOWN_OUTPUTS), outputs
                ),
            ))
    return errors


def check_missing(job, required):
    """Fehlerliste (`job_invalid`) für fehlende Felder."""
    missing = [field for field in required if field not in job]
    if missing:
        return [make_error("job_invalid", "In job.json fehlen die Felder: " + ", ".join(missing) + ".")]
    return []


def check_out_dir(job):
    if "out_dir" in job and usable_out_dir(job) is None:
        return [make_error(
            "job_invalid", "out_dir muss ein vorhandener Ordner mit absolutem Pfad sein: {!r}".format(job.get("out_dir"))
        )]
    return []


def load_job(job_path):
    """job.json lesen und die Version prüfen. Ergebnis: (job oder None, Fehlerliste)."""
    job_path = Path(job_path)
    if not job_path.is_file():
        return None, [make_error("job_invalid", "Die Auftragsdatei job.json fehlt: {}".format(job_path))]
    try:
        job = parse_job_text(job_path.read_text(encoding="utf-8"))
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
    return job, []


def read_job(job_path):
    """job.json lesen und die Form prüfen. Ergebnis: (job oder None, Fehlerliste)."""
    job, errors = load_job(job_path)
    if errors:
        return job, errors

    errors = check_missing(job, REQUIRED_FIELDS)
    params = job.get("params")
    if "params" in job and not isinstance(params, dict):
        errors.append(make_error("job_invalid", "params muss ein JSON-Objekt sein."))
    elif isinstance(params, dict):
        errors.extend(check_params(params))

    errors.extend(check_fields(job))
    errors.extend(check_out_dir(job))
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


def make_result(job, freecad_version, files=None, bom=None, kennwerte=None, checks=None, errors=None, parts=None):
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
        # Bauteile des Modells in der Reihenfolge der Materialien im GLB.
        "parts": list(parts or []),
        "kennwerte": dict(kennwerte or {}),
        "checks": list(checks or []),
        "errors": errors,
    }


def write_result(directory, result):
    """result.json schreiben: erst in eine Hilfsdatei, dann umbenennen.

    So liest der Adapter nie eine halb geschriebene Datei. Die Hilfsdatei hat einen eindeutigen
    Namen im selben Ordner (gleiches Laufwerk → os.replace bleibt atomar); zwei Schreibvorgänge
    treffen so nie dieselbe Hilfsdatei. Scheitert ein Schritt, wird sie wieder entfernt und der
    Fehler weitergereicht.
    """
    directory = Path(directory)
    target = directory / RESULT_NAME
    text = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    temp = None
    try:
        # mkstemp legt die Datei exklusiv an (kein Überschreiben einer fremden Hilfsdatei).
        handle, temp_name = tempfile.mkstemp(prefix=RESULT_NAME + ".", suffix=".tmp", dir=str(directory))
        temp = Path(temp_name)
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
        os.replace(str(temp), str(target))
    except BaseException:
        if temp is not None:
            try:
                temp.unlink()
            except OSError:
                pass  # schon weg
        raise
    return target


def write_outputs(doc, target_dir, outputs, bom, errors, *, fcstd_name=build_carport.FCSTD_NAME,
                  glb_name=export_glb.FILENAME, glb_parts=None, title=export_bom.TITLE):
    """Angeforderte Dateien schreiben. Gibt `files` zurück und ergänzt `errors` um export_failed."""
    files = {}
    try:
        if "fcstd" in outputs:
            # Auch bei bom_mismatch speichern: Die Datei hilft bei der Fehlersuche.
            files["fcstd"] = build_carport.save_model(doc, target_dir, fcstd_name)
    except Exception as exc:  # noqa: BLE001
        errors.append(make_error("export_failed", "{} konnte nicht gespeichert werden: {}".format(fcstd_name, exc)))
    bom_ok = not any(error["code"] == "bom_mismatch" for error in errors)
    for kind in outputs:
        if kind == "glb" and bom_ok:
            # export_glb prüft selbst, dass jedes Bauteil der Stückliste als Mesh im GLB steht.
            try:
                files["glb"] = export_glb.export_glb(doc, target_dir, glb_parts, glb_name)
            except Exception as exc:  # noqa: BLE001 – FreeCAD wirft verschiedene Fehlerarten
                errors.append(make_error("export_failed", "GLB konnte nicht gespeichert werden: {}".format(exc)))
        elif kind in export_bom.FILENAMES and bom_ok:
            try:
                files[kind] = export_bom.export_bom(kind, target_dir, bom, title)
            except (OSError, ValueError) as exc:
                errors.append(make_error("export_failed", f"{kind.upper()} konnte nicht gespeichert werden: {exc}"))
    return files


def list_parts(read, errors):
    """`parts` mit read() lesen. Gelingt das nicht, kommt export_failed in `errors`."""
    if errors:
        return []
    try:
        return read()
    except Exception as exc:  # noqa: BLE001 – FreeCAD wirft verschiedene Fehlerarten
        errors.append(make_error("export_failed", "Die Liste der Bauteile konnte nicht gelesen werden: {}".format(exc)))
        return []


def run(job_path, freecad_version):
    """Einen Auftrag abarbeiten. Ergebnis: (Zielordner, result-dict). Schreibt selbst nichts."""
    job_path = Path(job_path)
    job, errors = read_job(job_path)
    target_dir = usable_out_dir(job) or job_path.parent
    if errors:
        return target_dir, make_result(job, freecad_version, errors=errors)

    # Werte gegen das Modell prüfen, BEVOR gebaut wird: bei Fehlern entsteht keine Datei.
    params = job["params"]
    errors = check_representable(params) or build_carport.check_values(params)
    if errors:
        return target_dir, make_result(job, freecad_version, errors=errors)

    try:
        doc = build_carport.build_model(params)
    except Exception as exc:  # noqa: BLE001 – FreeCAD wirft verschiedene Fehlerarten
        return target_dir, make_result(job, freecad_version, errors=[
            make_error("build_failed", "Das Modell ließ sich nicht bauen: {}".format(exc)),
        ])

    try:
        # Stückliste aus dem gebauten Modell lesen (nicht berechnen).
        bom, kennwerte, checks, errors = read_bom.read_bom(doc, params, build_carport.rafter_count(params))
        files = write_outputs(doc, target_dir, job["outputs"], bom, errors)
        parts = list_parts(lambda: read_bom.list_parts(doc), errors)
    finally:
        build_carport.close_model(doc)

    return target_dir, make_result(
        job, freecad_version, files=files, bom=bom, kennwerte=kennwerte, checks=checks, errors=errors, parts=parts
    )


def main(run=run):
    """Nur in freecadcmd: Version von FreeCAD lesen, Auftrag abarbeiten, result.json schreiben.

    `run` bearbeitet den Auftrag; run_parts_job.py übergibt hier seine eigene Funktion.
    """
    import FreeCAD as App  # erst hier: die übrigen Funktionen laufen auch ohne FreeCAD

    # freecadcmd schreibt unter Windows in der ANSI-Codepage (z. B. GBK). Ein „ü“ in einer
    # Meldung oder einem Pfad ließe print() sonst mit UnicodeEncodeError abbrechen – noch
    # bevor result.json geschrieben ist. So werden solche Zeichen als \xfc ausgegeben.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")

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
    except Exception:  # noqa: BLE001 – ohne result.json meldet der Adapter result_missing
        traceback.print_exc()
        return 1
    return 0


# freecadcmd führt diese Datei mit __name__ == "run_job" aus (nicht "__main__").
# Beim Import in pytest heißt das Modul "timbertalk_cad.cad.run_job" – dann läuft nichts.
if __name__ == "run_job":
    raise SystemExit(main())
