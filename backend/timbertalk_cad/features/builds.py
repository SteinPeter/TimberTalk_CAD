"""Bauen und Lesen eines Baus, gemeinsam für Carport-Entwürfe und freie Modelle.

Ein Bau ist ein Ordner mit result.json und den Laufordnern des Adapters (run-…).
"""

import json
from datetime import UTC, datetime
from pathlib import Path

from timbertalk_cad.cad import adapter, run_job
from timbertalk_cad.errors import problem

FILE_KINDS = ("fcstd", "csv", "pdf", "glb")
BUILD_OUTPUTS = ("fcstd", "csv", "pdf", "glb")
MEDIA_TYPES = {
    "fcstd": "application/octet-stream", "csv": "text/csv", "pdf": "application/pdf", "glb": "model/gltf-binary",
}


def is_file_kind(art: str) -> bool:
    return art in FILE_KINDS


def read_build(directory: Path, volume_keys: tuple[str, ...]) -> dict | None:
    """Gespeichertes Ergebnis oder None. `volume_keys`: Kennwerte, die ein erfolgreicher Bau haben muss."""
    try:
        result = json.loads((directory / "result.json").read_text(encoding="utf-8"))
        if (
            not isinstance(result, dict)
            or not isinstance(result.get("built_at"), str)
            or not all(isinstance(result.get(key), kind) for key, kind in adapter.RESULT_FIELDS.items())
            or not all(
                isinstance(error, dict) and isinstance(error.get("code"), str)
                and isinstance(error.get("meldung"), str) for error in result["errors"]
            )
            # Bauten von vor dem Anklicken haben noch kein `parts`.
            or not isinstance(result.get("parts", []), list)
            or not all(isinstance(name, str) for name in result["files"].values())
            or (result["ok"] and not all(isinstance(result["kennwerte"].get(key), str) for key in volume_keys))
        ):
            return None
        return result
    except (OSError, ValueError):
        return None


def store_build(directory: Path, result: dict) -> tuple[int, dict]:
    """Ergebnis des Adapters speichern. Ergebnis: (HTTP-Status, Antwort von POST …/build)."""
    result["built_at"] = datetime.now(UTC).isoformat()
    directory.mkdir(parents=True, exist_ok=True)
    run_job.write_result(directory, result)
    if not result["ok"]:
        errors = build_summary(result)["errors"]
        status = 504 if any(error["code"] == "freecad_timeout" for error in errors) else 422
        return status, {"errors": errors}
    return 200, {"ok": True, "files": list(result["files"]), "kennwerte": result["kennwerte"], "checks": result["checks"]}


def build_summary(result: dict) -> dict:
    summary = {
        "status": "ok" if result["ok"] else "failed",
        "built_at": result["built_at"],
        "files": list(result["files"]) if result["ok"] else [],
        "errors": [problem(None, error["code"], error["meldung"]) for error in result["errors"]],
    }
    if result["ok"]:
        summary["kennwerte"] = result["kennwerte"]
        summary["checks"] = result["checks"]
        # null: alter Bau ohne Bauteilliste. Er bleibt sichtbar, Bauteile lassen sich nicht wählen.
        summary["parts"] = result.get("parts")
    return summary


def file_of_build(directory: Path, result: dict | None, art: str) -> Path | None:
    """Pfad einer gebauten Datei oder None. Nie außerhalb des Ordners."""
    relative = result["files"].get(art) if result and result["ok"] else None
    if relative is None:
        return None
    path = (directory / relative).resolve()
    return path if path.is_relative_to(directory) and path.is_file() else None
