"""Übersicht und Knopf „Jetzt übertragen“."""

import json
import threading

from sqlmodel import Session

from timbertalk_cad.conftest import USAGE_TOKEN, anthropic_reply, answer_text
from timbertalk_cad.db import get_engine
from timbertalk_cad.features.assistant.test_api import ai, code, new_design, send  # noqa: F401
from timbertalk_cad.features.designs import test_deciding as carport
from timbertalk_cad.features.usage.models import CadAiUsage
from timbertalk_cad.features.usage.test_sending import add, pauses, rows, transfer, until  # noqa: F401

USAGE = "/api/cad/usage"
fake_carport_build = carport.fake_build


def usage(client) -> dict:
    response = client.get(USAGE)
    assert response.status_code == 200
    return response.json()


def test_empty(client):
    assert usage(client) == {
        "projects": [], "preview": None,
        "transfer": {"state": "aus", "message": "Es wird nichts übertragen.", "open": 0, "rejected": 0, "last_sent_at": None, "active": False},
    }


def test_projects_with_names_and_sums(client, ai, fake_carport_build):
    url = carport.built_design(client)
    ai.replies = [
        anthropic_reply(answer_text(titel="Gartenbank"), sent=300, received=40),
        anthropic_reply(carport.decision("freies_modell", "Nur dieser."), sent=1000, received=200),
        anthropic_reply("kein JSON", sent=2000, received=500), anthropic_reply(answer_text(), sent=3000, received=600),
    ]
    bench = new_design(client)
    send(client, bench)
    model = carport.change(client, url).json()["ai_design_id"]
    send(client, f"/api/cad/ai/designs/{model}")

    # Ohne Einrichtung: alles erfasst und sichtbar, nichts übertragen.
    data = usage(client)
    carport_code, bench_code = client.get(url).json()["project_code"], client.get(bench).json()["project_code"]
    assert data["projects"] == [
        {"code": carport_code, "label": "Carport-Entwurf #1", "detail": f"mit freiem Modell #{model}",
         "input_tokens": 6000, "output_tokens": 1300, "open": 3, "rejected": 0},
        {"code": bench_code, "label": "Freies Modell #1", "detail": "Gartenbank",
         "input_tokens": 300, "output_tokens": 40, "open": 1, "rejected": 0},
    ]
    assert client.get(f"/api/cad/ai/designs/{model}").json()["project_code"] == carport_code != bench_code
    assert data["transfer"]["state"] == "aus" and data["transfer"]["open"] == 4


def test_usage_without_project(client):
    add()
    with Session(get_engine()) as session:
        session.get(CadAiUsage, 1).project_code = None
        session.commit()
    assert [(row["code"], row["label"]) for row in usage(client)["projects"]] == [(None, "Ohne Projekt")]


def test_get_creates_no_code_and_sends_nothing(client, usage_server):
    add()
    url = new_design(client)
    assert client.get(url).json()["project_code"] is None
    usage(client)
    assert client.get(url).json()["project_code"] is None and usage_server.requests == []


def test_preview_is_what_the_server_receives(client, usage_server):
    ids = add(2)
    before = usage(client)["preview"]
    transfer()
    assert before == json.loads(usage_server.requests[0]["raw"])

    # Nichts mehr offen: die zuletzt übertragene Meldung.
    after = usage(client)
    assert [report["meldung_id"] for report in after["preview"]["meldungen"]] == [ids[1]]
    assert after["transfer"]["state"] == "aktuell" and after["transfer"]["last_sent_at"].endswith("+00:00")
    add(5)
    assert len(usage(client)["preview"]["meldungen"]) == 3


def test_states(client, usage_server, pauses):
    add(2)
    assert usage(client)["transfer"]["state"] == "wartet"

    usage_server.replies = [401]
    transfer()
    state = usage(client)["transfer"]
    assert (state["state"], state["message"], state["open"]) == ("angehalten", "Der Zugang wurde abgelehnt.", 2)
    assert USAGE_TOKEN not in client.get(USAGE).text

    usage_server.replies = [lambda reports: {
        "angenommen": [], "bekannt": [], "abgelehnt": [{"meldung_id": reports[0]["meldung_id"], "code": "tag_ungueltig"}]}]
    transfer(resume=True)
    data = usage(client)
    assert (data["transfer"]["state"], data["transfer"]["open"], data["transfer"]["rejected"]) == ("aktuell", 0, 1)
    assert (data["projects"][0]["open"], data["projects"][0]["rejected"]) == (0, 1)


def test_unreachable_server_is_explained(client, usage_server):
    add()
    usage_server.replies = [500]
    assert client.post(f"{USAGE}/send").status_code == 202
    until(lambda: "nicht erreichbar" in usage(client)["transfer"]["message"])
    state = usage(client)["transfer"]
    assert (state["state"], state["active"]) == ("wartet", False)


def test_button_answers_at_once(client, usage_server):
    add()
    release = threading.Event()
    usage_server.before_reply = lambda: release.wait(10)
    response = client.post(f"{USAGE}/send")
    assert response.status_code == 202 and response.json()["active"] is True
    assert [row.status for row in rows()] == ["offen"]
    release.set()
    until(lambda: usage(client)["transfer"]["state"] == "aktuell")


def test_button_without_setup(client, monkeypatch):
    response = client.post(f"{USAGE}/send")
    assert response.status_code == 409 and code(response) == "usage_not_configured"

    monkeypatch.setenv("TIMBERTALK_USAGE_URL", "http://zahlen.example.org")
    monkeypatch.setenv("TIMBERTALK_USAGE_TOKEN", USAGE_TOKEN)
    assert "https://" in client.post(f"{USAGE}/send").json()["errors"][0]["meldung"]
    assert "https://" in usage(client)["transfer"]["message"]


def test_missing_database(client, monkeypatch, tmp_path):
    monkeypatch.setenv("TIMBERTALK_DB_PATH", str(tmp_path / "fehlt.db"))
    assert client.get(USAGE).status_code == client.post(f"{USAGE}/send").status_code == 503
