"""Tests für die Platzhalter GET /designs/{id}/bom und /files/{art} (bis B02)."""

import pytest

from timbertalk_cad.features.designs.test_api import new_design

PATHS = ["bom", "files/fcstd", "files/csv", "files/pdf", "files/glb"]


@pytest.mark.parametrize("path", PATHS)
def test_unknown_design_is_not_found(client, path):
    response = client.get(f"/api/cad/designs/999/{path}")

    assert response.status_code == 404
    assert response.json() == {"errors": [{"node": None, "code": "not_found", "meldung": "Entwurf 999 gibt es nicht."}]}


def test_unknown_file_type(client):
    design = new_design(client)

    response = client.get(f"/api/cad/designs/{design['id']}/files/docx")

    assert response.status_code == 404
    errors = response.json()["errors"]
    assert [(e["node"], e["code"]) for e in errors] == [(None, "unknown_file_type")]
    assert "„docx“" in errors[0]["meldung"]


@pytest.mark.parametrize("path", PATHS)
def test_existing_design_is_not_built(client, path):
    design = new_design(client)

    response = client.get(f"/api/cad/designs/{design['id']}/{path}")

    assert response.status_code == 404
    errors = response.json()["errors"]
    assert [(e["node"], e["code"]) for e in errors] == [(None, "not_built")]
    assert errors[0]["meldung"].startswith(f"Entwurf {design['id']} ist noch nicht gebaut.")


def test_build_endpoint_does_not_exist_yet(client):
    # POST /build kommt erst mit B02.
    design = new_design(client)

    assert client.post(f"/api/cad/designs/{design['id']}/build").status_code in (404, 405)
