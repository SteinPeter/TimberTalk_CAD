"""Wunsch am Carport über die API, immer mit der Test-KI."""

import json
import sqlite3

import pytest

from timbertalk_cad.conftest import DEMO_ONE, DEMO_TWO, TEST_KEY, make_part, openai_reply
from timbertalk_cad.features.assistant.decision import DECISION_SCHEMA, parse_decision
from timbertalk_cad.features.designs import service
from timbertalk_cad.features.designs.deciding import SYSTEM_FILE
from timbertalk_cad.features.designs.test_api import new_design, put

PARTS = [
    {**make_part("Sparren 04", (0, 0, 2700), (0, 5780, 3200), (80, 160), "Sparren", "Holz"), "laenge_mm": 5802},
    {**make_part("Dachplatte (Pultdach)", (0, 0, 2900), (0, 5780, 3400), (3980, 70), "Dachplatte", "Dachplatte (schematisch)"),
     "laenge_mm": 5802},
]


def decision(kind="fragebogen", nachricht="Ist gemacht.", **werte) -> str:
    values = [{"knoten": node, "wert": value} for node, value in werte.items()]
    return json.dumps({"entscheidung": kind, "nachricht": nachricht, "werte": values}, ensure_ascii=False)


@pytest.fixture
def ai(client, fake_ai, monkeypatch, tmp_path):
    monkeypatch.setenv("TIMBERTALK_DESIGNS_DIR", str(tmp_path / "designs"))
    return fake_ai


@pytest.fixture
def fake_build(monkeypatch):
    """Baut ohne FreeCAD. Ergebnis: Liste der Aufträge."""
    jobs = []

    def run_job(job):
        jobs.append(job)
        return {"ok": True, "files": {}, "bom": [{"bauteil": "Sparren", "anzahl": 7}], "parts": PARTS, "checks": [], "errors": [],
                "kennwerte": {"volumen_holz_m3": "0.9", "volumen_gesamt_m3": "2.5", "gesamthoehe_mm": 3428}}

    monkeypatch.setattr(service.adapter, "run_job", run_job)
    return jobs


def built_design(client, answers=DEMO_ONE, confirmations=()) -> str:
    design_id = new_design(client)["id"]
    put(client, design_id, answers, confirmations)
    url = f"/api/cad/designs/{design_id}"
    response = client.post(f"{url}/build")
    assert response.status_code == 200, response.text
    return url


def change(client, url, text="Mach den Winkel steiler", teil="Sparren 04", model="claude"):
    return client.post(f"{url}/changes", json={"text": text, "model": model, "teil": teil})


def code(response) -> str:
    [error] = response.json()["errors"]
    return error["code"]


def without_code(design: dict) -> dict:
    """Der Projektcode entsteht mit der ersten KI-Anfrage, sonst bleibt der Entwurf gleich."""
    return {key: value for key, value in design.items() if key != "project_code"}


def rows(db_file) -> int:
    with sqlite3.connect(db_file) as connection:
        return connection.execute("SELECT count(*) FROM cad_design_change").fetchone()[0]


def test_steeper_rafter_changes_the_whole_carport(client, ai, fake_build):
    url = built_design(client)
    ai.replies = [decision(roof_pitch="10")]

    data = change(client, url).json()

    assert (data["decision"], data["message"]) == ("fragebogen", "Ist gemacht.")
    assert data["values"] == [{"term": "Dachneigung", "before": "5°", "after": "10°"}]
    assert data["design"]["answers"]["roof_pitch"] == 10 and data["design"]["build"] is None
    assert client.post(f"{url}/build").status_code == 200
    assert float(fake_build[-1]["params"]["dachwinkel"]) == 10


def test_request_contains_everything_to_decide(client, ai, fake_build):
    url = built_design(client)
    ai.replies = [decision(roof_pitch="10"), decision("rueckfrage", "Überstand oder Tiefe?")]
    change(client, url)
    client.post(f"{url}/changes/undo")
    client.post(f"{url}/build")
    change(client, url, "Sparren länger", None)

    first, second = (request["body"] for request in ai.requests)
    assert first["system"] == SYSTEM_FILE.read_text(encoding="utf-8")
    assert first["output_config"]["format"]["schema"] == DECISION_SCHEMA
    [message] = first["messages"]
    parts = message["content"].split("\n\n")
    assert parts[0] == "Zu Sparren 04: Mach den Winkel steiler"
    assert json.loads(parts[1].split("(JSON):\n")[1]) == {
        "name": "Sparren 04", "bauteil": "Sparren", "material": "Holz", "breite_mm": 80, "hoehe_mm": 160, "laenge_mm": 5802}
    nodes = {node["id"]: node for node in json.loads(parts[2].split("(JSON):\n")[1])}
    assert nodes["roof_pitch"] == {
        "id": "roof_pitch", "begriff": "Dachneigung", "frage": nodes["roof_pitch"]["frage"], "einheit": "deg",
        "wert": "5", "gefragt": True, "sichtbar": True}
    assert (nodes["rafter_height"]["wert"], nodes["rafter_height"]["gefragt"], nodes["rafter_height"]["sichtbar"]) == ("160", False, True)
    assert nodes["outer_max_width"]["sichtbar"] is False
    assert {"wert": "gable", "cad_supported": False}.items() <= next(o for o in nodes["roof_form"]["auswahl"] if o["wert"] == "gable").items()
    assert nodes["parking_spaces"]["cad_baut_nur"] == [1, 2]
    assert '"anzahl": 7' in parts[3] and '"gesamthoehe_mm": 3428' in parts[4]
    assert [(m["role"], m["content"]) for m in second["messages"][:2]] == [
        ("user", "Zu Sparren 04: Mach den Winkel steiler"), ("assistant", "Ist gemacht. (Vom Nutzer rückgängig gemacht.)")]
    assert second["messages"][2]["content"].startswith("Sparren länger\n\nKnoten")


def test_history_is_limited_to_ten_changes(client, ai, fake_build):
    url = built_design(client)
    ai.replies = [decision("rueckfrage", f"Frage {n}?") for n in range(12)]
    for number in range(12):
        change(client, url, f"Wunsch {number}", None)
    messages = ai.requests[-1]["body"]["messages"]
    assert len(messages) == 21 and messages[0]["content"] == "Wunsch 1"


def test_not_asked_values_reach_the_build(client, ai, fake_build):
    url = built_design(client)
    ai.replies = [decision(rafter_width="100", rafter_height="200")]
    change(client, url, "Alle Sparren 100 × 200")
    client.post(f"{url}/build")
    assert (fake_build[-1]["params"]["sparren_breite"], fake_build[-1]["params"]["sparren_hoehe"]) == (100, 200)


@pytest.mark.parametrize("bad, message", [
    (decision(farbe="rot"), "gibt es nicht"),
    (decision(rafter_height="-5"), "mindestens 1 mm"),
    (decision(post_section_width="160"), "gleiche Werte"),
    (decision(roof_form="gable"), "nicht gebaut"),
    (decision(roof_pitch="5"), "ändert sich nichts"),
    (decision(), "ändert sich nichts"),
    (decision("freies_modell", roof_pitch="10"), "nur bei fragebogen"),
    ("Gerne!", "kein gültiges JSON"),
])
def test_invalid_decision_is_corrected_or_not_saved(client, ai, fake_build, db_file, bad, message):
    url = built_design(client)
    before = without_code(client.get(url).json())

    ai.replies = [bad] * 3
    response = change(client, url)
    assert (response.status_code, code(response)) == (422, "ai_answer_invalid")
    assert "Bauteilliste" not in response.text
    assert without_code(client.get(url).json()) == before and rows(db_file) == 0

    ai.replies = [bad, decision(roof_pitch="10")]
    assert change(client, url).status_code == 200
    correction = ai.requests[-1]["body"]["messages"][-1]["content"]
    assert message in correction


def test_two_spaces_wait_for_confirmation(client, ai, fake_build):
    url = built_design(client, DEMO_TWO, ["inner_width"])
    ai.replies = [decision(inner_width="7000")]
    design = change(client, url, "Einen Meter breiter", None).json()["design"]
    assert [error["code"] for error in design["errors"]] == ["confirmation_required"]
    assert client.post(f"{url}/build").status_code == 409
    put(client, 1, design["answers"], ["inner_width"])
    assert client.post(f"{url}/build").status_code == 200


def test_free_model_starts_with_the_carport(client, ai, fake_build):
    url = built_design(client)
    before = without_code(client.get(url).json())
    ai.replies = [decision("freies_modell", "Das geht nur als freies Modell.")]

    data = change(client, url, "Nur dieser Sparren soll 50 cm länger sein").json()

    assert (data["decision"], data["ai_design_id"], data["values"]) == ("freies_modell", 1, [])
    assert without_code(client.get(url).json()) == before
    with sqlite3.connect(service.get_settings().db_path) as connection:
        [(stored,)] = connection.execute("SELECT parts_json FROM cad_ai_message WHERE parts_json IS NOT NULL").fetchall()
    assert json.loads(stored) == [{key: part[key] for key in part if key != "laenge_mm"} for part in PARTS]


def test_too_big_carport_stays_a_form(client, ai, fake_build, monkeypatch):
    monkeypatch.setitem(PARTS[0], "ende", {"x": 0, "y": 30001, "z": 3200})
    url = built_design(client)
    ai.replies = [decision("freies_modell")] * 3
    assert code(change(client, url)) == "ai_answer_invalid"
    assert "nicht als freies Modell" in ai.requests[1]["body"]["messages"][-1]["content"]


def test_wrong_requests(client, ai, fake_build):
    design_id = new_design(client)["id"]
    url = f"/api/cad/designs/{design_id}"
    response = change(client, url)
    assert (response.status_code, code(response)) == (409, "not_built")
    put(client, design_id, DEMO_ONE)
    client.post(f"{url}/build")
    for expected, options in {
        "part_unknown": {"teil": "Sparren 99"}, "text_invalid": {"text": " "}, "ai_key_missing": {"model": "zu"},
        "ai_unknown_model": {"model": "x"},
    }.items():
        assert code(change(client, url, **options)) == expected
    assert change(client, url, text="x" * 4001).status_code == 422
    assert change(client, "/api/cad/designs/99").status_code == 404
    assert ai.requests == []


def test_old_build_without_parts(client, ai, fake_build, tmp_path):
    url = built_design(client)
    [path] = (tmp_path / "designs").rglob("result.json")
    result = json.loads(path.read_text())
    del result["parts"]
    path.write_text(json.dumps(result))
    response = change(client, url, teil=None)
    assert (response.status_code, code(response)) == (409, "not_built")
    assert "einmal neu" in response.text


def test_design_changed_meanwhile(client, ai, fake_build, db_file):
    url = built_design(client)
    ai.before_reply = lambda: put(client, 1, {**DEMO_ONE, "inner_depth": 5100})
    for reply in (decision(roof_pitch="10"), decision("freies_modell"), decision("rueckfrage")):
        ai.replies = [reply]
        put(client, 1, DEMO_ONE)
        client.post(f"{url}/build")
        response = change(client, url)
        assert (response.status_code, code(response)) == (409, "design_changed")
    assert client.get(url).json()["answers"] == {**DEMO_ONE, "inner_depth": 5100}
    assert rows(db_file) == 0 and client.get("/api/cad/ai/designs/1").status_code == 404


def test_other_provider_and_no_key_in_answers(client, ai, fake_build, caplog):
    caplog.set_level("DEBUG")
    url = built_design(client)
    ai.replies = [openai_reply(decision(roof_pitch="10")), 401]
    bodies = change(client, url, model="strikt").text
    client.post(f"{url}/build")
    bodies += change(client, url, model="claude").text
    assert ai.requests[0]["body"]["response_format"]["json_schema"]["schema"] == DECISION_SCHEMA
    assert TEST_KEY not in bodies + caplog.text and "steiler" not in caplog.text


# --- Format und Systemtext ----------------------------------------------------------


@pytest.mark.parametrize("text", [
    "", "[]", '{"entscheidung": "fragebogen", "nachricht": "x"}',
    '{"entscheidung": "loeschen", "nachricht": "x", "werte": []}',
    '{"entscheidung": ["fragebogen"], "nachricht": "x", "werte": []}',
    '{"entscheidung": "rueckfrage", "nachricht": " ", "werte": []}',
    '{"entscheidung": "fragebogen", "nachricht": "x", "werte": null}',
    '{"entscheidung": "fragebogen", "nachricht": "x", "werte": [{"knoten": "roof_pitch", "wert": 10}]}',
    '{"entscheidung": "fragebogen", "nachricht": "x", "werte": [{"knoten": "roof_pitch"}]}',
    '{"entscheidung": "fragebogen", "nachricht": "x", "werte": ["roof_pitch"]}',
])
def test_invalid_form(text):
    answer, problems = parse_decision(text)
    assert answer is None and problems


def test_schema_has_only_allowed_keywords():
    assert DECISION_SCHEMA["required"] == list(DECISION_SCHEMA["properties"])
    value = DECISION_SCHEMA["properties"]["werte"]["items"]
    for schema in (DECISION_SCHEMA, value, *DECISION_SCHEMA["properties"].values(), *value["properties"].values()):
        assert set(schema) <= {"type", "properties", "required", "additionalProperties", "items", "enum"}
        assert schema["type"] != "object" or schema["additionalProperties"] is False


def test_system_text_has_a_valid_example_and_names_no_node(carport):
    text = SYSTEM_FILE.read_text(encoding="utf-8")
    answer, problems = parse_decision(text.split("```json\n")[1].split("```")[0])
    assert problems == [] and answer["entscheidung"] == "fragebogen"
    for node in carport["nodes"]:
        assert node["id"] not in text
        assert not node["question_de"] or node["question_de"] not in text


@pytest.mark.freecad
def test_change_rebuild_and_free_model_with_freecad(client, ai):
    url = built_design(client)
    ai.replies = [decision(rafter_width="100", rafter_height="200"), decision("freies_modell")]
    assert change(client, url).status_code == 200
    assert client.post(f"{url}/build").status_code == 200
    assert put(client, 1, DEMO_ONE).json()["complete"]  # Formular speichern behält beide Werte und den Bau
    build = client.get(url).json()["build"]
    assert {(p["breite_mm"], p["hoehe_mm"]) for p in build["parts"] if p["bauteil"] == "Sparren"} == {(100, 200)}

    model = f"/api/cad/ai/designs/{change(client, url).json()['ai_design_id']}"
    free = client.post(f"{model}/build")
    assert free.status_code == 200, free.text
    assert free.json()["kennwerte"]["anzahl_bauteile"] == len(build["parts"])
    assert free.json()["kennwerte"]["hoehe_z_mm"] == pytest.approx(build["kennwerte"]["gesamthoehe_mm"], abs=1)
