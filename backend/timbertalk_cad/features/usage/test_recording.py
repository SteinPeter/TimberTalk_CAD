"""Jeder KI-Aufruf wird gezählt, auch wenn die Anfrage scheitert."""

import re
import sqlite3
import threading
from datetime import date

import pytest
from sqlmodel import Session, select

from timbertalk_cad.conftest import DEMO_ONE, anthropic_reply, answer_text, openai_reply, terrace_parts
from timbertalk_cad.db import get_engine
from timbertalk_cad.features.assistant import asking
from timbertalk_cad.features.assistant.models import CadAiDesign
from timbertalk_cad.features.assistant.test_api import ai, code, fake_build, new_design, send  # noqa: F401
from timbertalk_cad.features.designs import test_deciding as carport
from timbertalk_cad.features.designs.models import CadDesign
from timbertalk_cad.features.usage import recording
from timbertalk_cad.features.usage.models import CadAiUsage

INVALID = "kein JSON"
fake_carport_build = carport.fake_build


def usage() -> list[CadAiUsage]:
    with Session(get_engine()) as session:
        return list(session.exec(select(CadAiUsage).order_by(CadAiUsage.id)))


def tokens() -> list[tuple[int, int]]:
    return [(row.input_tokens, row.output_tokens) for row in usage()]


def stored_code(table, design_id=1) -> str | None:
    with Session(get_engine()) as session:
        return session.get(table, design_id).project_code


def test_valid_answer_is_recorded(client, ai):
    ai.replies = [anthropic_reply(answer_text(), sent=2000, received=400)]
    assert send(client, new_design(client)).status_code == 200

    [row] = usage()
    # Modellname beim Anbieter, nicht unsere ID „claude“.
    assert (row.model, row.input_tokens, row.output_tokens, row.status) == ("c-1", 2000, 400, "offen")
    assert row.day == date.today().isoformat() and row.project_code == stored_code(CadAiDesign)
    assert re.fullmatch(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", row.report_id)


@pytest.mark.parametrize("replies, expected, count", [
    ([INVALID, INVALID, answer_text()], 200, 3),
    ([INVALID, INVALID, INVALID], "ai_answer_invalid", 3),
    ([anthropic_reply("", "refusal")], "ai_refused", 1),
    ([anthropic_reply("{", "max_tokens")], "ai_too_long", 1),
    ([INVALID, 500], "ai_unavailable", 1),  # der erste Aufruf hat gekostet, der zweite nicht
    ([500], "ai_unavailable", 0),
    ([anthropic_reply(answer_text(), sent=0, received=0)], 200, 0),
])
def test_every_call_counts(client, ai, replies, expected, count):
    ai.replies = list(replies)
    response = send(client, new_design(client))

    assert (response.status_code if expected == 200 else code(response)) == expected
    assert tokens() == [(100, 50)] * count
    assert len({row.report_id for row in usage()}) == count
    assert len({row.project_code for row in usage()}) == min(count, 1)


def test_timeout_is_not_recorded(client, ai, monkeypatch):
    monkeypatch.setattr(asking, "TOTAL_SECONDS", 0.2)
    ai.drip_seconds = 1
    ai.replies = [answer_text()]
    assert code(send(client, new_design(client))) == "ai_timeout"
    assert usage() == []


def test_conversation_changed_still_counts(client, ai):
    url = new_design(client)

    def other_window():
        ai.before_reply = None
        assert send(client, url, "Anderes Fenster", "mini").status_code == 200

    ai.before_reply = other_window
    ai.replies = [answer_text(), openai_reply(answer_text(), sent=7, received=3)]
    ai.replies.reverse()
    assert code(send(client, url)) == "conversation_changed"
    assert sorted(tokens()) == [(7, 3), (100, 50)]
    assert {row.model for row in usage()} == {"c-1", "m-1"}


def test_carport_counts_and_stays_unchanged(client, ai, fake_carport_build):
    url = carport.built_design(client)
    before = client.get(url).json()["updated_at"]
    ai.replies = [carport.decision("rueckfrage", "Überstand oder Tiefe?")]
    assert carport.change(client, url).status_code == 200

    assert tokens() == [(100, 50)]
    # Der Projektcode ist neu, der Entwurf gilt trotzdem nicht als geändert.
    assert usage()[0].project_code == stored_code(CadDesign) != None  # noqa: E711
    assert client.get(url).json()["updated_at"] == before


def test_design_changed_still_counts(client, ai, fake_carport_build):
    url = carport.built_design(client)
    ai.before_reply = lambda: carport.put(client, 1, {**DEMO_ONE, "roof_pitch": 7})
    ai.replies = [carport.decision(roof_pitch="10")]
    assert carport.code(carport.change(client, url)) == "design_changed"
    assert tokens() == [(100, 50)]


def test_failed_recording_does_not_stop_the_answer(client, ai, monkeypatch, caplog):
    def broken(*args, **values):
        raise RuntimeError("Titel Geheimprojekt")

    monkeypatch.setattr(recording, "CadAiUsage", broken)
    monkeypatch.setattr(recording, "new_code", broken)
    ai.replies = [answer_text(terrace_parts())]
    response = send(client, new_design(client), "Nachricht Geheimprojekt")

    assert response.status_code == 200 and response.json()["messages"][1]["part_count"] == 16
    assert usage() == [] and stored_code(CadAiDesign) is None
    assert "Verbrauch nicht gespeichert oder übertragen (RuntimeError)" in caplog.text and "Geheimprojekt" not in caplog.text


# --- Projektcode ------------------------------------------------------------------


def test_code_format():
    codes = {recording.new_code() for _ in range(200)}
    assert len(codes) == 200
    assert all(re.fullmatch(r"[0-9A-HJKMNP-TV-Z]{8}", value) for value in codes)
    assert set("".join(codes)) == set("0123456789ABCDEFGHJKMNPQRSTVWXYZ")


def test_code_appears_with_first_request_and_stays(client, ai):
    url = new_design(client)
    client.get(url)
    assert stored_code(CadAiDesign) is None

    ai.replies = [answer_text(), answer_text()]
    send(client, url)
    first = stored_code(CadAiDesign)
    send(client, url)
    assert first and stored_code(CadAiDesign) == first
    assert {row.project_code for row in usage()} == {first}


def test_simultaneous_first_requests_share_the_code(client):
    new_design(client)
    barrier, codes = threading.Barrier(2), []

    def new_code():
        barrier.wait(5)  # beide haben noch keinen Code gelesen
        return threading.current_thread().name.ljust(8, "0")

    original, recording.new_code = recording.new_code, new_code
    try:
        threads = [threading.Thread(target=lambda: codes.append(recording.ensure_code(CadAiDesign, 1)), name=name) for name in "AB"]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
    finally:
        recording.new_code = original
    assert len(codes) == 2 and set(codes) == {stored_code(CadAiDesign)}


def test_free_model_takes_the_code_of_its_carport(client, ai, fake_carport_build):
    url = carport.built_design(client)
    ai.replies = [carport.decision("freies_modell", "Nur dieser."), answer_text()]
    model = carport.change(client, url).json()["ai_design_id"]
    assert stored_code(CadAiDesign, model) == stored_code(CadDesign) != None  # noqa: E711

    # Vor dieser Funktion übernommen: Beide haben noch keinen Code.
    with Session(get_engine()) as session:
        for table in (CadDesign, CadAiDesign):
            session.get(table, 1).project_code = None
        session.commit()
    send(client, f"/api/cad/ai/designs/{model}")
    assert stored_code(CadAiDesign, model) == stored_code(CadDesign) == usage()[-1].project_code


# --- Neben der Übertragung --------------------------------------------------------


@pytest.mark.parametrize("action", ["anlegen", "speichern"])
def test_designs_wait_for_the_transfer(client, db_file, action):
    """Die Übertragung schreibt im Hintergrund. Entwürfe warten dann kurz, statt zu scheitern."""
    design_id = carport.new_design(client)["id"]
    other = sqlite3.connect(db_file, check_same_thread=False, isolation_level=None)
    other.execute("BEGIN IMMEDIATE")
    other.execute("UPDATE cad_design SET status = status")
    release = threading.Timer(0.3, lambda: other.execute("COMMIT"))
    release.start()
    if action == "anlegen":
        carport.new_design(client)
    else:
        assert carport.put(client, design_id, DEMO_ONE).json()["complete"]
    release.join()
    other.close()
