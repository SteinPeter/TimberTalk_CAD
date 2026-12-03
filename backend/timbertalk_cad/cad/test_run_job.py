"""Tests für run_job.py ohne FreeCAD: job.json lesen, prüfen, result.json schreiben."""

import json
from pathlib import Path

import pytest

from timbertalk_cad.cad import run_job

EXAMPLES = Path(__file__).resolve().parents[3] / "docs" / "schnittstellen" / "beispiele"
JOB_FILES = sorted(EXAMPLES.glob("job_*.json"))


def write_job(tmp_path, job):
    """job.json in tmp_path schreiben; out_dir zeigt auf tmp_path (wie beim Backend)."""
    path = tmp_path / "job.json"
    path.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
    return path


def example_job(tmp_path, name="job_1_stellplatz_5grad.json"):
    job = json.loads((EXAMPLES / name).read_text(encoding="utf-8"))
    job["out_dir"] = str(tmp_path)
    return job


def codes(errors):
    return [error["code"] for error in errors]


@pytest.mark.parametrize("path", JOB_FILES, ids=lambda p: p.name)
def test_example_jobs_are_valid(tmp_path, path):
    job, errors = run_job.read_job(write_job(tmp_path, example_job(tmp_path, path.name)))

    assert errors == []
    assert job["params"]["lichte_breite"] in (3200, 6200)


def test_aliases_match_example():
    # Die Liste im Bauskript und die Beispieldatei dürfen nicht auseinanderlaufen.
    job = json.loads(JOB_FILES[0].read_text(encoding="utf-8"))
    assert set(run_job.PARAM_ALIASES) == set(job["params"])


def test_missing_file(tmp_path):
    job, errors = run_job.read_job(tmp_path / "job.json")

    assert job is None
    assert codes(errors) == ["job_invalid"]


def test_not_json(tmp_path):
    path = tmp_path / "job.json"
    path.write_text("{ kein json", encoding="utf-8")

    _, errors = run_job.read_job(path)

    assert codes(errors) == ["job_invalid"]
    assert "kein gültiges JSON" in errors[0]["meldung"]


@pytest.mark.parametrize("version", [2, 0, "1", None, True])
def test_wrong_job_version(tmp_path, version):
    job = example_job(tmp_path)
    job["job_version"] = version

    _, errors = run_job.read_job(write_job(tmp_path, job))

    assert codes(errors) == ["job_invalid"]
    assert "job_version" in errors[0]["meldung"]


def test_missing_alias(tmp_path):
    job = example_job(tmp_path)
    del job["params"]["pfosten"]

    _, errors = run_job.read_job(write_job(tmp_path, job))

    assert codes(errors) == ["job_invalid"]
    assert "pfosten" in errors[0]["meldung"]


def test_unknown_alias(tmp_path):
    # Bedienhilfen des Makros gehören nicht in params (schnittstellen.md, Abschnitt 1).
    job = example_job(tmp_path)
    job["params"]["breite_eins"] = 3200

    _, errors = run_job.read_job(write_job(tmp_path, job))

    assert codes(errors) == ["job_invalid"]
    assert "breite_eins" in errors[0]["meldung"]


@pytest.mark.parametrize("alias, value", [
    ("lichte_breite", 3200.5), ("lichte_breite", "3200"), ("stellplaetze", True), ("dachwinkel", "5"),
])
def test_wrong_type(tmp_path, alias, value):
    job = example_job(tmp_path)
    job["params"][alias] = value

    _, errors = run_job.read_job(write_job(tmp_path, job))

    assert codes(errors) == ["job_invalid"]
    assert alias in errors[0]["meldung"]


def test_angle_may_be_decimal(tmp_path):
    job = example_job(tmp_path)
    job["params"]["dachwinkel"] = 5.5

    _, errors = run_job.read_job(write_job(tmp_path, job))

    assert errors == []


def test_unknown_output(tmp_path):
    job = example_job(tmp_path)
    job["outputs"] = ["fcstd", "step"]

    _, errors = run_job.read_job(write_job(tmp_path, job))

    assert codes(errors) == ["job_invalid"]


def test_out_dir_must_exist(tmp_path):
    job = example_job(tmp_path)
    job["out_dir"] = str(tmp_path / "gibt_es_nicht")

    _, errors = run_job.read_job(write_job(tmp_path, job))

    assert codes(errors) == ["job_invalid"]
    assert "out_dir" in errors[0]["meldung"]


def test_result_has_contract_fields():
    example = json.loads((EXAMPLES / "result_fehler.json").read_text(encoding="utf-8"))
    error = run_job.make_error("params_invalid", "x")

    result = run_job.make_result({"job_version": 1}, "1.1.0", errors=[error])

    assert list(result) == list(example)
    assert result["ok"] is False
    assert result["job_version"] == 1


def test_result_ok_without_errors():
    result = run_job.make_result({"job_version": 1}, "1.1.0", files={"fcstd": "carport.FCStd"})

    assert result["ok"] is True
    assert result["files"] == {"fcstd": "carport.FCStd"}


def test_result_for_unreadable_job_has_null_version():
    assert run_job.make_result(None, "1.1.0", errors=[run_job.make_error("job_invalid", "x")])["job_version"] is None


def test_write_result_keeps_umlauts(tmp_path):
    result = run_job.make_result(None, "1.1.0", errors=[run_job.make_error("job_invalid", "Größe")])

    path = run_job.write_result(tmp_path, result)

    assert path == tmp_path / "result.json"
    assert "Größe" in path.read_text(encoding="utf-8")
    assert not (tmp_path / "result.json.tmp").exists()


def test_run_invalid_job_goes_next_to_job_json(tmp_path):
    # out_dir unbrauchbar: result.json landet neben job.json, damit der Adapter sie findet.
    job = example_job(tmp_path)
    job["out_dir"] = "/gibt/es/nicht"

    target_dir, result = run_job.run(write_job(tmp_path, job), "1.1.0")

    assert target_dir == tmp_path
    assert result["ok"] is False
    assert codes(result["errors"]) == ["job_invalid"]
