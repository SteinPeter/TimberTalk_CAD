import json

import pytest

from timbertalk_cad.conftest import DEMO_ONE, DEMO_TWO
from timbertalk_cad.features.designs import service
from timbertalk_cad.features.designs.test_api import new_design, put


def test_cad_not_supported_blocks_build(client):
    design_id = new_design(client)["id"]
    put(client, design_id, {**DEMO_ONE, "post_section_depth": 160})
    response = client.post(f"/api/cad/designs/{design_id}/build")
    assert response.status_code == 409
    assert "cad_not_supported" in [error["code"] for error in response.json()["errors"]]


def test_timeout_at_api(client, monkeypatch, tmp_path):
    monkeypatch.setenv("TIMBERTALK_DESIGNS_DIR", str(tmp_path / "designs"))
    design_id = new_design(client)["id"]
    put(client, design_id, DEMO_ONE)
    monkeypatch.setattr(service.adapter, "run_job", lambda job: {
        "ok": False, "files": {}, "bom": [], "kennwerte": {}, "checks": [], "errors": [{"code": "freecad_timeout", "meldung": "Zeitlimit"}],
    })
    endpoint = f"/api/cad/designs/{design_id}"
    assert client.post(f"{endpoint}/build").status_code == 504
    assert client.get(endpoint).json()["build"]["status"] == "failed"
    assert client.get(f"{endpoint}/bom").status_code == 404


KENNWERTE = {
    "dachbreite_mm": 3980, "dachtiefe_nenn_mm": 5780, "gesamthoehe_mm": 3428,
    "volumen_holz_m3": "0.978975", "volumen_gesamt_m3": "2.595434",
}
LIMIT_CHECKS = ("aussenbreite_im_rahmen", "aussentiefe_im_rahmen", "gesamthoehe_im_rahmen")


@pytest.fixture
def fake_build(client, monkeypatch, tmp_path):
    """Baut ohne FreeCAD: Antworten → (Antwort von POST /build, build aus GET /designs/{id})."""
    monkeypatch.setenv("TIMBERTALK_DESIGNS_DIR", str(tmp_path / "designs"))
    monkeypatch.setattr(service.adapter, "run_job", lambda job: {
        "ok": True, "files": {}, "bom": [], "kennwerte": dict(KENNWERTE), "checks": [], "errors": [],
    })

    def build(answers):
        design_id = new_design(client)["id"]
        put(client, design_id, answers)
        response = client.post(f"/api/cad/designs/{design_id}/build")
        assert response.status_code == 200, response.text
        return response.json(), client.get(f"/api/cad/designs/{design_id}").json()["build"]

    return build


def limited(width, depth, height):
    return {
        **DEMO_ONE,
        "width_limit_status": "limited", "outer_max_width": width,
        "depth_limit_status": "limited", "outer_max_depth": depth,
        "height_limit_status": "limited", "outer_max_height": height,
    }


@pytest.mark.parametrize("limits, ok", [
    ((4000, 6000, 3500), True),
    ((3980, 5780, 3428), True),  # genau gleich groß ist erlaubt
    ((3979, 5779, 3427), False),
])
def test_outer_limits_are_checked_after_build(fake_build, limits, ok):
    response, stored = fake_build(limited(*limits))

    assert {check["id"]: check["ok"] for check in response["checks"]} == dict.fromkeys(LIMIT_CHECKS, ok)
    assert stored["status"] == "ok"
    assert stored["checks"] == response["checks"]  # auch nach dem Neuladen da
    assert stored["kennwerte"] == KENNWERTE


def test_outer_limit_message(fake_build):
    response, _ = fake_build({**DEMO_ONE, "height_limit_status": "limited", "outer_max_height": 3000})

    assert response["checks"] == [{
        "id": "gesamthoehe_im_rahmen", "ok": False,
        "meldung": "Der Carport ist 3428 mm hoch, erlaubt sind höchstens 3000 mm.",
    }]


@pytest.mark.parametrize("answers", [
    DEMO_ONE,
    {**DEMO_ONE, "outer_max_height": 3000},  # gespeichert, aber die Frage ist wieder unsichtbar
])
def test_no_check_without_visible_limit(fake_build, answers):
    response, _ = fake_build(answers)

    assert response["checks"] == []


def test_old_result_without_total_height_is_readable(client, monkeypatch, tmp_path):
    kennwerte = {key: value for key, value in KENNWERTE.items() if key != "gesamthoehe_mm"}
    (tmp_path / "result.json").write_text(json.dumps({
        "job_version": 1, "freecad_version": "1.1.3", "ok": True, "files": {}, "bom": [], "kennwerte": kennwerte,
        "checks": [], "errors": [], "built_at": "2026-12-20T10:00:00+00:00",
    }), encoding="utf-8")
    monkeypatch.setattr(service, "build_directory", lambda design: tmp_path)

    build = client.get(f"/api/cad/designs/{new_design(client)['id']}").json()["build"]

    assert build["status"] == "ok"
    assert build["kennwerte"] == kennwerte
    assert build["parts"] is None  # alter Bau: sichtbar, aber ohne Auswahl


@pytest.mark.freecad
def test_too_high_carport_is_built_with_hint(client, monkeypatch, tmp_path):
    monkeypatch.setenv("TIMBERTALK_DESIGNS_DIR", str(tmp_path / "designs"))
    design_id = new_design(client)["id"]
    put(client, design_id, {**DEMO_TWO, "height_limit_status": "limited", "outer_max_height": 3000}, ["inner_width"])

    response = client.post(f"/api/cad/designs/{design_id}/build")

    assert response.status_code == 200, response.text
    checks = {check["id"]: check for check in response.json()["checks"]}
    assert checks["gesamthoehe_im_rahmen"]["ok"] is False
    assert "5506 mm hoch" in checks["gesamthoehe_im_rahmen"]["meldung"]


@pytest.mark.freecad
@pytest.mark.parametrize("answers, confirmations, pfosten, sparren", [
    (DEMO_ONE, [], 4, 7), (DEMO_TWO, ["inner_width"], 6, 12),
])
def test_build_and_download(client, monkeypatch, tmp_path, answers, confirmations, pfosten, sparren):
    monkeypatch.setenv("TIMBERTALK_DESIGNS_DIR", str(tmp_path / "designs"))
    design_id = new_design(client)["id"]
    assert put(client, design_id, answers, confirmations).json()["complete"]
    endpoint = f"/api/cad/designs/{design_id}"
    response = client.post(f"{endpoint}/build")
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["kennwerte"]["anzahl_pfosten"] == pfosten
    assert result["kennwerte"]["anzahl_sparren"] == sparren
    assert result["kennwerte"]["unterkante_kopfband_mm"] == 1950
    assert result["files"] == ["fcstd", "csv", "pdf", "glb"]
    assert client.get(endpoint).json()["build"]["status"] == "ok"
    assert client.get(f"{endpoint}/bom").json()["rows"]
    for kind in result["files"]:
        file = client.get(f"{endpoint}/files/{kind}")
        assert file.status_code == 200 and file.content
    put(client, design_id, answers, confirmations)
    assert client.get(f"{endpoint}/files/pdf").status_code == 200
    put(client, design_id, {**answers, "inner_depth": 5200}, confirmations)
    assert client.get(endpoint).json()["build"] is None
    assert client.get(f"{endpoint}/files/pdf").status_code == 404


@pytest.mark.freecad
def test_build_serves_glb(client, monkeypatch, tmp_path):
    # Abnahme B03: GET /files/glb liefert das gebaute Modell als model/gltf-binary.
    monkeypatch.setenv("TIMBERTALK_DESIGNS_DIR", str(tmp_path / "designs"))
    design_id = new_design(client)["id"]
    assert put(client, design_id, DEMO_ONE).json()["complete"]
    endpoint = f"/api/cad/designs/{design_id}"
    assert client.post(f"{endpoint}/build").status_code == 200

    response = client.get(f"{endpoint}/files/glb")

    assert response.status_code == 200
    assert response.headers["content-type"] == "model/gltf-binary"
    assert response.content.startswith(b"glTF")


def test_corrupt_result_is_not_built(client, monkeypatch, tmp_path):
    monkeypatch.setenv("TIMBERTALK_DESIGNS_DIR", str(tmp_path / "designs"))
    design_id = new_design(client)["id"]
    endpoint = f"/api/cad/designs/{design_id}"
    monkeypatch.setattr(service, "build_directory", lambda design: tmp_path)
    for content in ("{kaputt", '{"ok": true}'):
        (tmp_path / "result.json").write_text(content, encoding="utf-8")
        assert client.get(endpoint).json()["build"] is None
        assert client.get(f"{endpoint}/bom").status_code == 404
