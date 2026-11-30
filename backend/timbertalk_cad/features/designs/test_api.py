"""Tests für POST /designs, GET /designs/{id}, PUT /designs/{id}/answers."""

from timbertalk_cad.conftest import DEMO_ONE, DEMO_TWO


def new_design(client) -> dict:
    response = client.post("/api/cad/designs", json={"template_id": "carport"})
    assert response.status_code == 201
    return response.json()


def put(client, design_id, answers, confirmations=()):
    return client.put(f"/api/cad/designs/{design_id}/answers", json={"answers": answers, "confirmations": list(confirmations)})


def test_create_design_fills_not_asked_values(client):
    design = new_design(client)

    assert design["template_revision"] == "0.1.0-draft.5"
    assert design["status"] == "draft"
    assert design["answers"] == {}
    assert design["fixed_values"]["rafter_spacing_max"] == 650
    assert design["complete"] is False
    assert design["build"] is None


def test_unknown_template(client):
    response = client.post("/api/cad/designs", json={"template_id": "gartenhaus"})

    assert response.status_code == 404
    assert response.json()["errors"][0]["code"] == "template_not_found"


def test_unknown_design(client):
    response = client.get("/api/cad/designs/999")

    assert response.status_code == 404
    assert response.json() == {"errors": [{"node": None, "code": "not_found", "meldung": "Entwurf 999 gibt es nicht."}]}
    assert put(client, 999, {}).status_code == 404


def test_demo_one_via_api(client):
    design = new_design(client)

    result = put(client, design["id"], DEMO_ONE).json()

    assert result["errors"] == []
    assert result["complete"] is True


def test_demo_two_via_api_and_answers_are_stored(client):
    design = new_design(client)

    result = put(client, design["id"], DEMO_TWO, confirmations=["inner_width"]).json()
    stored = client.get(f"/api/cad/designs/{design['id']}").json()

    assert result["complete"] is True
    assert stored["complete"] is True
    assert stored["answers"] == DEMO_TWO
    assert stored["confirmations"] == ["inner_width"]


def test_put_replaces_all_answers(client):
    design = new_design(client)
    put(client, design["id"], DEMO_ONE)

    put(client, design["id"], {"parking_spaces": 1})
    stored = client.get(f"/api/cad/designs/{design['id']}").json()

    assert stored["answers"] == {"parking_spaces": 1}
    assert stored["fixed_values"]["roof_thickness"] == 70  # bleibt


def test_invalid_value_is_stored_and_reported(client):
    design = new_design(client)

    result = put(client, design["id"], {**DEMO_ONE, "inner_width": "breit"}).json()
    stored = client.get(f"/api/cad/designs/{design['id']}").json()

    assert [(e["node"], e["code"]) for e in result["errors"]] == [("inner_width", "wrong_type")]
    assert stored["answers"]["inner_width"] == "breit"
    assert stored["errors"] == result["errors"]


def test_unknown_and_not_asked_nodes_are_rejected(client):
    design = new_design(client)

    result = put(client, design["id"], {**DEMO_ONE, "colour": "rot", "rafter_width": 90, "roof_thickness": None}).json()
    stored = client.get(f"/api/cad/designs/{design['id']}").json()

    assert [(e["node"], e["code"]) for e in result["errors"]] == [("colour", "unknown_node"), ("rafter_width", "not_asked")]
    assert result["complete"] is False
    assert stored["fixed_values"]["rafter_width"] == 80
    assert "colour" not in stored["answers"]


def test_number_is_returned_as_number(client):
    design = new_design(client)

    put(client, design["id"], {**DEMO_ONE, "roof_pitch": "5,5"})
    stored = client.get(f"/api/cad/designs/{design['id']}").json()

    assert stored["answers"]["roof_pitch"] == 5.5
