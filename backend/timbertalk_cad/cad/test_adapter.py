import csv
import json
import subprocess
from pathlib import Path

import pytest

from timbertalk_cad.cad import adapter

EXAMPLES = Path(__file__).resolve().parents[3] / "docs" / "schnittstellen" / "beispiele"


def test_timeout(monkeypatch, tmp_path):
    monkeypatch.setattr(adapter, "find_freecadcmd", lambda: Path("/fake/freecadcmd"))

    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(args[0], kwargs["timeout"])

    monkeypatch.setattr(subprocess, "run", timeout)
    result = adapter.run_job({"out_dir": str(tmp_path), "job_version": 1}, timeout_s=1)
    assert result["errors"][0]["code"] == "freecad_timeout"


@pytest.mark.parametrize("exit_code, expected", [(0, "result_missing"), (1, "freecad_failed")])
def test_old_result_cannot_mask_failure(monkeypatch, tmp_path, exit_code, expected):
    (tmp_path / "result.json").write_text('{"ok": true}', encoding="utf-8")
    monkeypatch.setattr(adapter, "find_freecadcmd", lambda: Path("/fake/freecadcmd"))
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a[0], exit_code))
    result = adapter.run_job({"out_dir": str(tmp_path), "job_version": 1})
    assert result["errors"][0]["code"] == expected


@pytest.mark.freecad
@pytest.mark.parametrize("name, posts, rafters", [
    ("job_1_stellplatz_5grad.json", 4, 7),
    ("job_2_stellplaetze_25grad.json", 6, 12),
])
def test_headless_exports(tmp_path, name, posts, rafters):
    job = json.loads((EXAMPLES / name).read_text(encoding="utf-8"))
    job["out_dir"] = str(tmp_path)
    job["outputs"].remove("glb")
    result = adapter.run_job(job)
    assert result["ok"], result["errors"]
    assert result["kennwerte"]["anzahl_pfosten"] == posts
    assert result["kennwerte"]["anzahl_sparren"] == rafters
    assert set(result["files"]) == {"fcstd", "csv", "pdf"}
    csv_path = tmp_path / result["files"]["csv"]
    with csv_path.open(encoding="utf-8-sig", newline="") as stream:
        lines = list(csv.DictReader(stream, delimiter=";"))
    assert [line["volumen_m3"] for line in lines] == [part["volumen_m3"] for part in result["bom"]]
    assert (tmp_path / result["files"]["pdf"]).read_bytes().startswith(b"%PDF-1.4")
    saved = json.loads(csv_path.with_name("result.json").read_text(encoding="utf-8"))
    assert saved["files"]["csv"] == csv_path.name
