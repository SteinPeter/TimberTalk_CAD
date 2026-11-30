"""Tests für GET /templates/{id}."""

import json
from pathlib import Path

EXAMPLE = Path(__file__).resolve().parents[4] / "docs" / "schnittstellen" / "beispiele" / "template_carport.json"


def test_questionnaire_matches_example_for_frontend(client):
    response = client.get("/api/cad/templates/carport")

    assert response.status_code == 200
    assert response.json() == json.loads(EXAMPLE.read_text(encoding="utf-8"))


def test_questionnaire_hides_backend_details(client):
    nodes = client.get("/api/cad/templates/carport").json()["nodes"]

    assert all(node.get("asked", True) for node in nodes)
    assert not any(key in node for node in nodes for key in ("visible_if", "required_if", "confirm_if", "cad_alias"))
    assert "rafter_width" not in [node["id"] for node in nodes]


def test_unknown_template(client):
    response = client.get("/api/cad/templates/gartenhaus")

    assert response.status_code == 404
    assert response.json()["errors"][0]["code"] == "template_not_found"
