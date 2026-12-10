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
