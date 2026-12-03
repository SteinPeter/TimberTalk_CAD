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


def write_raw(tmp_path, text):
    path = tmp_path / "job.json"
    path.write_text(text, encoding="utf-8")
    return path


def example_text(tmp_path):
    return json.dumps(example_job(tmp_path))


def test_duplicate_key_is_rejected(tmp_path):
    # Python würde sonst still den zweiten Wert nehmen.
    text = example_text(tmp_path).replace('"pfosten": 140', '"pfosten": 140, "pfosten": 160')

    _, errors = run_job.read_job(write_raw(tmp_path, text))

    assert codes(errors) == ["job_invalid"]
    assert "pfosten" in errors[0]["meldung"]
    assert "mehrfach" in errors[0]["meldung"]


def test_duplicate_top_level_key_is_rejected(tmp_path):
    text = example_text(tmp_path).replace('"design_id": 41', '"design_id": 41, "design_id": 42')

    _, errors = run_job.read_job(write_raw(tmp_path, text))

    assert codes(errors) == ["job_invalid"]


@pytest.mark.parametrize("constant", ["NaN", "Infinity", "-Infinity", "1e400"])
def test_non_finite_numbers_are_rejected(tmp_path, constant):
    text = example_text(tmp_path).replace('"dachwinkel": 5', '"dachwinkel": ' + constant)

    _, errors = run_job.read_job(write_raw(tmp_path, text))

    assert codes(errors) == ["job_invalid"]
    assert "kein gültiges JSON" in errors[0]["meldung"]


@pytest.mark.parametrize("value", ["41", 41.0, True, None])
def test_design_id_must_be_int(tmp_path, value):
    job = example_job(tmp_path)
    job["design_id"] = value

    _, errors = run_job.read_job(write_job(tmp_path, job))

    assert codes(errors) == ["job_invalid"]
    assert "design_id" in errors[0]["meldung"]


@pytest.mark.parametrize("value", ["pergola", "Carport", "", None, 1])
def test_template_must_be_carport(tmp_path, value):
    job = example_job(tmp_path)
    job["template"] = value

    _, errors = run_job.read_job(write_job(tmp_path, job))

    assert codes(errors) == ["job_invalid"]
    assert "template" in errors[0]["meldung"]


@pytest.mark.parametrize("value", ["0.1.0-draft.6", "1.0.0", "2.13.4"])
def test_template_revision_forms_from_contract(tmp_path, value):
    # Die Revision wird nicht mit der YAML verglichen: Das CAD-Team kennt den Baum nicht.
    job = example_job(tmp_path)
    job["template_revision"] = value

    _, errors = run_job.read_job(write_job(tmp_path, job))

    assert errors == []


@pytest.mark.parametrize("value", ["", "draft", "0.1-draft.5", "0.1.0-draft", "v1.0.0", 1, None])
def test_template_revision_bad_form(tmp_path, value):
    job = example_job(tmp_path)
    job["template_revision"] = value

    _, errors = run_job.read_job(write_job(tmp_path, job))

    assert codes(errors) == ["job_invalid"]
    assert "template_revision" in errors[0]["meldung"]


@pytest.mark.parametrize("outputs", [["fcstd", "fcstd"], "fcstd", [1], None])
def test_outputs_must_be_subset(tmp_path, outputs):
    job = example_job(tmp_path)
    job["outputs"] = outputs

    _, errors = run_job.read_job(write_job(tmp_path, job))

    assert codes(errors) == ["job_invalid"]


def test_empty_outputs_is_a_subset(tmp_path):
    job = example_job(tmp_path)
    job["outputs"] = []

    _, errors = run_job.read_job(write_job(tmp_path, job))

    assert errors == []


def test_missing_top_level_field(tmp_path):
    job = example_job(tmp_path)
    del job["template_revision"]

    _, errors = run_job.read_job(write_job(tmp_path, job))

    assert codes(errors) == ["job_invalid"]
    assert "template_revision" in errors[0]["meldung"]


def test_several_problems_are_all_reported(tmp_path):
    job = example_job(tmp_path)
    job["design_id"] = "41"
    job["template"] = "pergola"
    del job["params"]["pfosten"]

    _, errors = run_job.read_job(write_job(tmp_path, job))

    assert codes(errors) == ["job_invalid"] * 3


@pytest.mark.parametrize("alias, value", [("pfosten", -140), ("stellplaetze", 3), ("dach_dicke", 0)])
def test_values_outside_model_are_params_invalid(tmp_path, alias, value):
    # Richtiger Typ, aber falscher Wert: params_invalid (vom Bauskript), nicht job_invalid.
    job = example_job(tmp_path)
    job["params"][alias] = value

    _, result = run_job.run(write_job(tmp_path, job), "1.1.0")

    assert "params_invalid" in codes(result["errors"])
    assert "job_invalid" not in codes(result["errors"])


@pytest.mark.parametrize("alias, value", [
    ("lichte_breite", 2 ** 53 + 1), ("pfosten", 10 ** 400), ("lichte_hoehe", -(10 ** 30)), ("dachwinkel", 10 ** 400),
    ("stellplaetze", 10 ** 20),
])
def test_huge_integers_are_params_invalid(tmp_path, alias, value):
    # JSON erlaubt beliebig große ganze Zahlen, FreeCAD (double) nicht: Wert passt nicht ins Modell.
    job = example_job(tmp_path)
    job["params"][alias] = value

    _, result = run_job.run(write_job(tmp_path, job), "1.1.0")

    assert codes(result["errors"]) == ["params_invalid"]
    assert "params." + alias in result["errors"][0]["meldung"]
    assert not (tmp_path / "carport.FCStd").exists()


def test_largest_exact_integer_is_representable():
    params = {"lichte_breite": 2 ** 53, "pfosten": -(2 ** 53)}
    assert run_job.check_representable(params) == []
    assert codes(run_job.check_representable({"lichte_breite": 2 ** 53 + 1})) == ["params_invalid"]


def test_integer_with_too_many_digits_is_job_invalid(tmp_path):
    # Pythons json lehnt Zahlen mit über 4300 Ziffern selbst ab (Python ≥ 3.11): kein Absturz.
    text = example_text(tmp_path).replace('"pfosten": 140', '"pfosten": 1' + "0" * 5000)

    _, errors = run_job.read_job(write_raw(tmp_path, text))

    assert codes(errors) == ["job_invalid"]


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
    assert sorted(p.name for p in tmp_path.iterdir()) == ["result.json"]  # keine Hilfsdatei übrig


def test_temp_file_name_is_unique(tmp_path):
    # Eine fremde Hilfsdatei mit dem alten festen Namen wird weder benutzt noch gelöscht.
    foreign = tmp_path / "result.json.tmp"
    foreign.write_text("fremd", encoding="utf-8")

    run_job.write_result(tmp_path, run_job.make_result(None, "1.1.0"))
    run_job.write_result(tmp_path, run_job.make_result(None, "1.1.0"))

    assert sorted(p.name for p in tmp_path.iterdir()) == ["result.json", "result.json.tmp"]
    assert foreign.read_text(encoding="utf-8") == "fremd"


def test_temp_file_is_in_target_folder(tmp_path, monkeypatch):
    # Gleicher Ordner = gleiches Laufwerk, sonst wäre os.replace nicht atomar.
    seen = []
    real_replace = run_job.os.replace

    def spy_replace(src, dst):
        seen.append((Path(src).parent, Path(src).name))
        real_replace(src, dst)

    monkeypatch.setattr(run_job.os, "replace", spy_replace)
    run_job.write_result(tmp_path, run_job.make_result(None, "1.1.0"))

    assert seen[0][0] == tmp_path
    assert seen[0][1].startswith("result.json.") and seen[0][1].endswith(".tmp")


def test_failed_replace_removes_temp_file(tmp_path, monkeypatch):
    def broken_replace(src, dst):
        raise PermissionError("Datei gesperrt")  # z. B. result.json gerade vom Adapter geöffnet

    monkeypatch.setattr(run_job.os, "replace", broken_replace)
    result = run_job.make_result(None, "1.1.0")

    with pytest.raises(PermissionError):
        run_job.write_result(tmp_path, result)

    assert list(tmp_path.iterdir()) == []


def test_failed_write_leaves_old_result_untouched(tmp_path, monkeypatch):
    old = tmp_path / "result.json"
    old.write_text("alt", encoding="utf-8")

    def broken_fdopen(handle, *args, **kwargs):
        run_job.os.close(handle)  # Hilfsdatei ist angelegt, dann Abbruch (z. B. Platte voll)
        raise OSError("kein Platz")

    monkeypatch.setattr(run_job.os, "fdopen", broken_fdopen)

    with pytest.raises(OSError):
        run_job.write_result(tmp_path, run_job.make_result(None, "1.1.0"))

    assert sorted(p.name for p in tmp_path.iterdir()) == ["result.json"]
    assert old.read_text(encoding="utf-8") == "alt"


def test_write_result_in_non_ascii_folder(tmp_path):
    folder = tmp_path / "Entwürfe_测试" / "41"
    folder.mkdir(parents=True)

    path = run_job.write_result(folder, run_job.make_result({"job_version": 1}, "1.1.0"))

    assert json.loads(path.read_text(encoding="utf-8"))["ok"] is True


def test_run_invalid_job_goes_next_to_job_json(tmp_path):
    # out_dir unbrauchbar: result.json landet neben job.json, damit der Adapter sie findet.
    job = example_job(tmp_path)
    job["out_dir"] = "/gibt/es/nicht"

    target_dir, result = run_job.run(write_job(tmp_path, job), "1.1.0")

    assert target_dir == tmp_path
    assert result["ok"] is False
    assert codes(result["errors"]) == ["job_invalid"]
