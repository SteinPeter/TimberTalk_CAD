"""Direkte Änderungen, Vergleich der Versionen und Nachrichten zu einem Bauteil."""

import json

import pytest

from timbertalk_cad.cad.build_parts import part_axes, part_corner
from timbertalk_cad.conftest import answer_text, make_part, terrace_parts
from timbertalk_cad.features.assistant.editing import compare_parts, edit_parts
from timbertalk_cad.features.assistant.test_api import AI, ai, code, fake_build, new_design, send  # noqa: F401 – Fixtures


def by_name(parts):
    return {part["name"]: part for part in parts}


def bottom_edge(part):
    """Unterkante am Startpunkt: Ecke der Box, bei der die Höhe beginnt."""
    start, end = ([part[key][axis] for axis in "xyz"] for key in ("start", "ende"))
    _, _, ey, ez = part_axes(start, end, part["drehung_grad"])
    return part_corner(start, part["breite_mm"], part["hoehe_mm"], ey, ez)


def test_one_part_only():
    parts, problems = edit_parts(terrace_parts(), "Sparren 3", "teil", {"breite_mm": 100, "material": "BSH"}, False)
    assert problems == []
    old, new = by_name(terrace_parts()), by_name(parts)
    assert new["Sparren 3"] == {**old["Sparren 3"], "breite_mm": 100, "material": "BSH"}
    assert [name for name in new if new[name] != old[name]] == ["Sparren 3"]


def test_all_of_a_kind_keep_their_lower_edge():
    parts, problems = edit_parts(terrace_parts(), "Sparren 3", "bauteilart", {"hoehe_mm": 200}, False)
    assert problems == []
    old, new = by_name(terrace_parts()), by_name(parts)
    assert [name for name in new if new[name] != old[name]] == [f"Sparren {n}" for n in range(1, 7)]
    for name in (f"Sparren {n}" for n in range(1, 7)):
        assert new[name]["hoehe_mm"] == 200
        assert bottom_edge(new[name]) == pytest.approx(bottom_edge(old[name]), abs=0.6)
        run = [[part["ende"][axis] - part["start"][axis] for axis in "xyz"] for part in (old[name], new[name])]
        assert run[0] == run[1]  # Neigung und Länge bleiben genau


@pytest.mark.parametrize("start, end, roll, shift", [
    ((0, 0, 100), (1000, 0, 100), 0, (0, 0, 20)),
    ((1000, 0, 100), (0, 0, 100), 0, (0, 0, 20)),
    ((0, 0, 100), (1000, 0, 100), 180, (0, 0, 20)),  # auf dem Kopf: Unterkante bleibt trotzdem unten
    ((0, 0, 100), (1000, 0, 100), 90, (0, 0, 0)),  # liegt auf der Seite
    ((0, 0, 0), (0, 0, 2000), 0, (0, 0, 0)),
    ((0, 0, 2000), (0, 0, 0), 30, (0, 0, 0)),
])
def test_height_moves_the_axis_up(start, end, roll, shift):
    part = make_part("A", start, end, (80, 160), roll=roll)
    [new], problems = edit_parts([part], "A", "teil", {"hoehe_mm": 200}, False)
    assert problems == []
    for field in ("start", "ende"):
        assert [new[field][axis] - part[field][axis] for axis in "xyz"] == list(shift)


def test_delete():
    parts, problems = edit_parts(terrace_parts(), "Kopfband links", "teil", {}, True)
    assert problems == [] and len(parts) == 15
    parts, problems = edit_parts(terrace_parts(), "Kopfband links", "bauteilart", {}, True)
    assert problems == [] and len(parts) == 14
    assert "letzte" in edit_parts(terrace_parts()[:1], "Pfosten vorne 1", "teil", {}, True)[1][0]
    assert "letzte" in edit_parts(terrace_parts()[:6], "Pfosten vorne 1", "bauteilart", {}, True)[1][0]


@pytest.mark.parametrize("changes, message", [
    ({}, "nichts"), ({"hoehe_mm": 160}, "nichts"), ({"hoehe_mm": 0}, "hoehe_mm"), ({"breite_mm": 30001}, "breite_mm"),
    ({"material": " "}, "material"), ({"material": "x" * 41}, "material"),
])
def test_invalid_edit(changes, message):
    assert message in edit_parts(terrace_parts(), "Sparren 1", "teil", changes, False)[1][0]


def test_comparison_names_at_most_ten():
    old = [make_part(f"T{n}", (0, 0, 0), (0, 0, 100)) for n in range(14)]
    new = [{**part, "breite_mm": 90} for part in old[:12]] + [make_part("Neu", (0, 0, 0), (0, 0, 9))]
    text = compare_parts(old, new)
    assert text == "Geändert: T0, T1, T2, T3, T4, T5, T6, T7, T8, T9 und 2 weitere · Neu: Neu · Entfernt: T12, T13"
    assert compare_parts(old, old[::-1]) == "Keine Bauteile geändert"


# --- über die API -------------------------------------------------------------------


@pytest.fixture
def model(client, ai):  # noqa: F811
    """Adresse eines freien Modells mit einer Version (Terrassendach)."""
    url = new_design(client)
    ai.replies = [answer_text(terrace_parts(), "Fertig.")]
    send(client, url)
    ai.requests.clear()
    return url


def edit(client, url, **body):
    return client.post(f"{url}/edits", json=body)


def test_edit_makes_a_new_version_without_ai(client, model, ai, fake_build, monkeypatch):  # noqa: F811
    monkeypatch.setenv("TT_TEST_KEY", "")
    data = edit(client, model, teil="Sparren 3", umfang="bauteilart", hoehe_mm=200, material="BSH").json()

    question, answer = data["messages"][-2:]
    assert (question["role"], question["text"]) == ("user", "Zu allen Teilen der Art Sparren: Höhe 200 mm, Material BSH")
    assert (answer["role"], answer["model_id"], answer["part_count"]) == ("assistant", None, 16)
    assert answer["difference"] == "Geändert: " + ", ".join(f"Sparren {n}" for n in range(1, 7))
    assert data["messages"][1]["difference"] is None  # erste Version
    assert (data["input_tokens"], data["output_tokens"], data["build"]) == (100, 50, None)
    client.post(f"{model}/build")
    assert {p["material"] for p in fake_build[-1]["parts"] if p["bauteil"] == "Sparren"} == {"BSH"}
    data = edit(client, model, teil="Sparren 3", loeschen=True).json()
    assert data["messages"][-2]["text"] == "Zu Sparren 3: Löschen"
    assert (data["messages"][-1]["difference"], data["messages"][-1]["part_count"]) == ("Entfernt: Sparren 3", 15)
    assert ai.requests == []


def test_wrong_edits_save_nothing(client, model):
    before = client.get(model).json()
    for expected, body in {
        "part_unknown": {"teil": "Sparren 99", "hoehe_mm": 1}, "edit_invalid": {"teil": "Sparren 1", "hoehe_mm": 0},
    }.items():
        response = edit(client, model, **body)
        assert (response.status_code, code(response)) == (422, expected)
    assert edit(client, model, teil="Sparren 1", umfang="alle").status_code == 422
    assert edit(client, f"{AI}/designs/99", teil="Sparren 1").status_code == 404
    assert client.get(model).json() == before
    assert code(edit(client, new_design(client), teil="Sparren 1", loeschen=True)) == "part_unknown"


def test_message_about_a_part(client, model, ai):  # noqa: F811
    ai.replies = [answer_text(terrace_parts()[:15], "Weg."), answer_text(nachricht="Gern.")]

    data = client.post(f"{model}/messages", json={"text": "Weg damit", "model": "claude", "teil": "Kopfband rechts"}).json()

    assert data["messages"][-2]["text"] == "Zu Kopfband rechts: Weg damit"
    assert data["messages"][-1]["difference"] == "Entfernt: Kopfband rechts"
    content = ai.requests[0]["body"]["messages"][-1]["content"]
    first, part, rest = content.split("\n\n", 2)
    assert first == "Zu Kopfband rechts: Weg damit"
    assert json.loads(part.split("(JSON):\n")[1]) == terrace_parts()[-1]
    assert rest.startswith("Aktueller Stand")

    gone = client.post(f"{model}/messages", json={"text": "Weg damit", "model": "claude", "teil": "Kopfband rechts"})
    assert (gone.status_code, code(gone)) == (422, "part_unknown")
    send(client, model, "Danke")
    assert ai.requests[-1]["body"]["messages"][-1]["content"].startswith("Danke\n\nAktueller Stand")
    # Der Verlauf beginnt immer mit dem Nutzer und wechselt sich ab.
    roles = [message["role"] for message in ai.requests[-1]["body"]["messages"]]
    assert roles == ["user", "assistant"] * 2 + ["user"]
