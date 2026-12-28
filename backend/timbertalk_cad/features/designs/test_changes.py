"""Werte am Carport ändern, speichern und rückgängig machen, noch ohne KI."""

import json
import sqlite3
import threading

import pytest
from sqlmodel import Session, select

from timbertalk_cad.conftest import DEMO_ONE, DEMO_TWO, make_part
from timbertalk_cad.db import get_engine
from timbertalk_cad.features.designs import changes, service
from timbertalk_cad.features.designs.models import CadDesignChange
from timbertalk_cad.features.designs.test_api import new_design, put


@pytest.fixture
def one(client) -> str:
    """Adresse eines vollständigen Entwurfs mit einem Stellplatz."""
    design_id = new_design(client)["id"]
    assert put(client, design_id, DEMO_ONE).json()["complete"]
    return f"/api/cad/designs/{design_id}"


def check(url, wanted):
    with Session(get_engine()) as session:
        design = service.get_design(session, int(url.split("/")[-1]))
        tree = service.design_tree(session, design)
        return changes.check_values(tree, changes.stored_values(session, design, tree), list(wanted.items()))


def save(url, wanted=None, decision="fragebogen", parts=(), stale=False):
    values, problems = check(url, wanted) if wanted else ({}, [])
    assert problems == []
    with Session(get_engine()) as session:
        design = service.get_design(session, int(url.split("/")[-1]))
        seen = service.now() if stale else design.updated_at
        return changes.save_change(
            session, design, seen, text="Wunsch", part_name="Sparren 04", decision=decision, message="Gemacht.",
            values=values, parts=list(parts), model_id="claude", input_tokens=7, output_tokens=3)


def undo(client, url):
    return client.post(f"{url}/changes/undo")


def saved_changes() -> list[CadDesignChange]:
    with Session(get_engine()) as session:
        return list(session.exec(select(CadDesignChange)))


@pytest.mark.parametrize("wanted, message", [
    ({"farbe": "rot"}, "gibt es nicht"),
    ({"rafter_height": "-5"}, "mindestens 1 mm"),  # nicht gefragt: evaluate() allein nähme still 160
    ({"rafter_height": "hoch"}, "ganze Zahl"),
    ({"roof_pitch": "95"}, "höchstens 89,9°"),
    ({"post_section_width": "160"}, "gleiche Werte"),
    ({"roof_form": "gable"}, "nicht gebaut"),
    ({"roof_pitch": "5"}, "ändert sich nichts"),
    ({"roof_pitch": "5.0", "rafter_height": "160"}, "ändert sich nichts"),
    ({"outer_max_width": "4000"}, "zählt nicht"),
    ({"width_limit_status": "limited"}, "beantworten Sie noch"),
    ({"inner_width": "280"}, "zu klein"),  # erst build_carport.check_values() merkt das
    ({"rafter_width": str(2**60)}, "zu groß"),
    ({"parking_spaces": "3"}, "1 oder 2"),
])
def test_impossible_values_are_reported(one, wanted, message):
    values, problems = check(one, wanted)
    assert values == {}
    assert message in " ".join(problems)


def test_node_named_twice(one):
    with Session(get_engine()) as session:
        design = service.get_design(session, 1)
        tree = service.design_tree(session, design)
        stored = changes.stored_values(session, design, tree)
        _, problems = changes.check_values(tree, stored, [("roof_pitch", "6"), ("roof_pitch", "7")])
    assert "mehrfach" in problems[0]


def test_change_of_asked_value(client, one):
    status, data = save(one, {"roof_pitch": "10"})

    assert status == 200 and data["decision"] == "fragebogen" and data["ai_design_id"] is None
    assert data["values"] == [{"term": "Dachneigung", "before": "5°", "after": "10°"}]
    stored = client.get(one).json()
    assert stored == data["design"]
    assert stored["answers"] == {**DEMO_ONE, "roof_pitch": 10} and stored["complete"]
    change = stored["last_change"]
    assert (change["text"], change["part"], change["message"], change["can_undo"]) == ("Wunsch", "Sparren 04", "Gemacht.", True)
    assert change["values"] == data["values"]


def test_both_post_sizes_are_shown_once(one):
    _, data = save(one, {"post_section_width": "160", "post_section_depth": "160"})
    assert data["values"] == [{"term": "Pfostenquerschnitt", "before": "140 mm", "after": "160 mm"}]


def test_saving_the_form_keeps_values_of_the_ai(client, one):
    save(one, {"rafter_width": "100", "rafter_height": "200", "roof_pitch": "10"})
    before = client.get(one).json()
    assert before["changed_fixed_values"] == [
        {"node": "rafter_width", "term": "Sparrenbreite", "value": "100 mm", "default": "80 mm"},
        {"node": "rafter_height", "term": "Sparrenhöhe", "value": "200 mm", "default": "160 mm"}]

    same = put(client, 1, before["answers"]).json()
    assert same["complete"]
    assert client.get(one).json()["updated_at"] == before["updated_at"]  # unverändert: Bau und Rückgängig bleiben
    changed = put(client, 1, {**before["answers"], "roof_pitch": 12, "rafter_height": 90}).json()

    assert [error["meldung"] for error in changed["errors"]] == ["Sparrenhöhe wird nicht abgefragt; es gilt 200 mm."]
    after = client.get(one).json()
    assert (after["answers"]["roof_pitch"], after["fixed_values"]["rafter_height"]) == (12, 200)
    assert after["last_change"]["can_undo"] is False


def test_changed_width_needs_confirmation_again(client):
    design_id = new_design(client)["id"]
    url = f"/api/cad/designs/{design_id}"
    assert put(client, design_id, DEMO_TWO, ["inner_width"]).json()["complete"]

    status, data = save(url, {"inner_width": "7000"})

    assert status == 200 and data["design"]["confirmations"] == []
    assert [error["code"] for error in data["design"]["errors"]] == ["confirmation_required"]
    undone = undo(client, url).json()
    assert undone["complete"] and undone["confirmations"] == ["inner_width"] and undone["answers"] == DEMO_TWO


def test_undo_restores_values_once(client, one):
    save(one, {"rafter_height": "200"})
    save(one, {"roof_pitch": "10", "rafter_height": "220"})

    data = undo(client, one).json()
    assert (data["answers"], data["fixed_values"]["rafter_height"], data["last_change"]) == (DEMO_ONE, 200, None)
    assert client.get(one).json() == data
    second = undo(client, one)
    assert (second.status_code, second.json()["errors"][0]["code"]) == (409, "design_changed")
    assert [change.undone_at is not None for change in saved_changes()] == [False, True]
    # Danach geht es normal weiter, auch mit dem Formular.
    assert put(client, 1, {**DEMO_ONE, "roof_pitch": 6}).json()["complete"]


def test_undo_only_while_design_is_unchanged(client, one):
    assert undo(client, one).status_code == 409
    save(one, {"roof_pitch": "10"})
    put(client, 1, {**DEMO_ONE, "roof_pitch": 10, "inner_depth": 5100})
    assert undo(client, one).status_code == 409
    assert client.get(one).json()["answers"]["inner_depth"] == 5100
    assert undo(client, "/api/cad/designs/99").status_code == 404


def test_free_model_from_carport(client, one):
    before = client.get(one).json()
    parts = [{**make_part("Dachplatte", (0, 0, 0), (0, 5000, 0), (6980, 70)), "laenge_mm": 5000}]
    parts, problems = changes.free_parts(parts)
    assert problems == [] and "laenge_mm" not in parts[0]

    _, data = save(one, decision="freies_modell", parts=parts)

    assert client.get(one).json() == before == data["design"]
    model = client.get(f"/api/cad/ai/designs/{data['ai_design_id']}").json()
    assert (model["title"], model["source_design_id"]) == ("Carport-Entwurf #1", 1)
    assert [(m["role"], m["model_id"], m["part_count"]) for m in model["messages"]] == [("user", None, None), ("assistant", None, 1)]
    assert model["messages"][1]["text"] == "Carport-Entwurf #1 als freies Modell übernommen."


def test_question_changes_nothing(client, one):
    save(one, {"roof_pitch": "10"})
    before = client.get(one).json()
    save(one, decision="rueckfrage")
    assert client.get(one).json() == before  # die Änderung davor bleibt rückgängig zu machen
    assert undo(client, one).status_code == 200


def test_outdated_decision_saves_nothing(client, one):
    before = client.get(one).json()
    status, data = save(one, {"roof_pitch": "10"}, stale=True)
    assert (status, data["errors"][0]["code"]) == (409, "design_changed")
    assert client.get(one).json() == before and saved_changes() == []


def test_stored_change_lists_only_changed_nodes(one):
    save(one, {"roof_pitch": "10", "inner_depth": "5000"})
    [change] = saved_changes()
    assert json.loads(change.before_json) == {"roof_pitch": {"value": "5", "source": "user", "confirmed": False}}
    assert json.loads(change.after_json) == {"roof_pitch": {"value": "10", "source": "ai", "confirmed": False}}
    assert (change.model_id, change.input_tokens, change.output_tokens) == ("claude", 7, 3)


def test_change_waits_for_another_writer(client, one, db_file):
    """Ein gleichzeitiger Schreiber verzögert die Änderung nur, sonst ginge eine bezahlte KI-Antwort verloren."""
    other = sqlite3.connect(db_file, check_same_thread=False, isolation_level=None)
    other.execute("BEGIN IMMEDIATE")
    other.execute("UPDATE cad_template SET template_id = template_id")
    release = threading.Timer(0.3, lambda: other.execute("COMMIT"))
    release.start()
    status, _ = save(one, {"roof_pitch": "10"})
    release.join()
    other.close()
    assert status == 200
    assert client.get(one).json()["answers"]["roof_pitch"] == 10
