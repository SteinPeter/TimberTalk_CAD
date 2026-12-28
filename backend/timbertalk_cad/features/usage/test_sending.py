"""Übertragen an den Uni-Server, immer an einen lokalen Testserver."""

import json
import logging
import threading
import time
import uuid
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from timbertalk_cad.conftest import TEST_KEY, USAGE_TOKEN, UsageServer, answer_text, make_part
from timbertalk_cad.db import get_engine
from timbertalk_cad.features.assistant.test_api import ai, code, new_design, send  # noqa: F401
from timbertalk_cad.features.usage import sending
from timbertalk_cad.features.usage.models import CadAiUsage
from timbertalk_cad.main import app


@pytest.fixture
def pauses(monkeypatch) -> list[float]:
    """Wartezeiten sammeln statt abwarten."""
    seconds = []
    monkeypatch.setattr(sending, "_pause", lambda run, value: seconds.append(value))
    return seconds


def add(count: int = 1) -> list[str]:
    ids = [str(uuid.uuid4()) for _ in range(count)]
    with Session(get_engine()) as session:
        session.add_all([CadAiUsage(report_id=report_id, project_code="K7M2Q4XD", model="c-1", input_tokens=2000,
                                    output_tokens=400, day="2026-12-28", created_at=datetime.now(UTC)) for report_id in ids])
        session.commit()
    return ids


def rows() -> list[CadAiUsage]:
    with Session(get_engine()) as session:
        return list(session.exec(select(CadAiUsage).order_by(CadAiUsage.id)))


def statuses() -> list[str]:
    return [row.status for row in rows()]


def until(test, what="fertig"):
    end = time.monotonic() + 10
    while not test():
        assert time.monotonic() < end, what
        time.sleep(0.01)


def transfer(resume=False):
    """Anstoßen und warten, bis der Thread zu Ende ist."""
    assert sending.start(resume)
    until(lambda: sending._state["run"] is None)


def test_open_reports_are_sent_oldest_first(client, usage_server, pauses):
    ids = add(3)
    transfer()

    [request] = usage_server.requests
    assert request["path"] == "/api/reports" and request["headers"]["Authorization"] == f"Bearer {USAGE_TOKEN}"
    assert json.loads(request["raw"]) == {"version": 1, "meldungen": [
        {"meldung_id": report_id, "projekt": "K7M2Q4XD", "modul": "cad", "ki": "c-1", "token_gesendet": 2000,
         "token_erhalten": 400, "tag": "2026-12-28"} for report_id in ids]}
    assert statuses() == ["gesendet"] * 3 and all(row.sent_at for row in rows())
    assert pauses == [] and sending.current_state() == {"halted": False, "message": "", "active": False}


def test_nothing_is_sent_without_setup(client, usage_server, monkeypatch):
    add()
    monkeypatch.setenv("TIMBERTALK_USAGE_TOKEN", "")
    assert sending.start(resume=True) is False
    assert sending._state["run"] is None and usage_server.requests == [] and statuses() == ["offen"]


def test_501_reports_need_two_requests(client, usage_server):
    add(501)
    transfer()
    assert [len(usage_server.reports(index)) for index in (0, 1)] == [500, 1]
    assert set(statuses()) == {"gesendet"} and len(usage_server.counted) == 501


def test_known_and_rejected_reports(client, usage_server):
    first, second, third = add(3)
    foreign = str(uuid.uuid4())
    usage_server.replies = [lambda reports: {
        "angenommen": [foreign], "bekannt": [first],
        "abgelehnt": [{"meldung_id": second, "code": "tag_ungueltig"}, {"meldung_id": None, "position": 2, "code": "x"}]}]
    transfer()

    # Die dritte nannte der Server nicht: Sie blieb offen und ging mit der nächsten Anfrage hinaus.
    assert [[report["meldung_id"] for report in usage_server.reports(index)] for index in (0, 1)] == [[first, second, third], [third]]
    assert [(row.status, row.reject_code) for row in rows()] == [("gesendet", None), ("abgelehnt", "tag_ungueltig"), ("gesendet", None)]


@pytest.mark.parametrize("answer", [
    {}, [], "ok", None, {"angenommen": 5, "bekannt": [], "abgelehnt": []},
    {"angenommen": [], "bekannt": [], "abgelehnt": []},
    {"angenommen": ["00000000-0000-4000-8000-000000000000"], "bekannt": [{}], "abgelehnt": []},
])
def test_useless_answer_waits_instead_of_looping(client, usage_server, pauses, answer):
    add()
    usage_server.replies = [lambda reports: answer] * 2
    transfer()
    assert pauses == [60, 300] and len(usage_server.requests) == 3 and statuses() == ["gesendet"]


@pytest.mark.parametrize("reply, message", [
    (401, "Der Zugang wurde abgelehnt."),
    (400, "Der Server versteht die Meldung nicht. Bitte Adresse prüfen."),
    (404, "Der Server versteht die Meldung nicht. Bitte Adresse prüfen."),
    ((302, {"Location": "/api/reports"}), "Der Server versteht die Meldung nicht. Bitte Adresse prüfen."),
])
def test_permanent_errors_halt_until_button_or_restart(client, usage_server, pauses, reply, message):
    add()
    usage_server.replies = [reply]
    transfer()
    assert sending.current_state() == {"halted": True, "message": message, "active": False}
    assert statuses() == ["offen"] and pauses == []

    add()
    assert sending.start() and sending._state["run"] is None  # neuer Verbrauch ändert daran nichts
    assert len(usage_server.requests) == 1

    transfer(resume=True)
    assert statuses() == ["gesendet"] * 2 and sending.current_state()["halted"] is False


def test_redirect_does_not_leak_the_token(client, usage_server):
    other = UsageServer(USAGE_TOKEN)
    try:
        add()
        usage_server.replies = [(307, {"Location": f"{other.url}/api/reports"})]
        transfer()
        assert other.requests == [] and sending.current_state()["halted"]
    finally:
        other.close()


def test_too_big_packets_are_halved(client, usage_server):
    add(5)
    usage_server.replies = [413, 413, 413]  # 5, 2, 1: das älteste ist einzeln zu groß
    transfer()
    assert [len(usage_server.reports(index)) for index in range(3)] == [5, 2, 1]
    assert [(row.status, row.reject_code) for row in rows()] == [("abgelehnt", "zu_gross")] + [("gesendet", None)] * 4


@pytest.mark.parametrize("headers, seconds", [
    ({"Retry-After": "7"}, 7), ({"Retry-After": "999999"}, 3600), ({"Retry-After": "0"}, 1),
    ({"Retry-After": "Wed, 21 Oct 2026 07:28:00 GMT"}, 60), ({}, 60),
])
def test_too_often_waits_as_told(client, usage_server, pauses, headers, seconds):
    add()
    usage_server.replies = [(429, headers)]
    transfer()
    assert pauses == [seconds] and statuses() == ["gesendet"]


def test_waiting_times_grow(client, usage_server, pauses):
    add()
    usage_server.replies = [500, 503, 502, 500, 500]
    transfer()
    assert pauses == [60, 300, 900, 3600, 3600] and statuses() == ["gesendet"]


def test_server_that_never_answers(client, usage_server, pauses, monkeypatch):
    monkeypatch.setattr(sending, "REQUEST_SECONDS", 0.3)
    add()
    release = threading.Event()
    usage_server.before_reply = lambda: release.wait(5) if len(usage_server.requests) == 1 else None
    transfer()
    release.set()
    assert pauses == [60] and statuses() == ["gesendet"]


def test_lost_answer_counts_only_once(client, usage_server, pauses):
    [report_id] = add()

    def lost(reports):
        usage_server.check(reports)
        raise ConnectionError  # angenommen, aber die Antwort kommt nie an

    usage_server.server.handle_error = lambda *args: None
    usage_server.replies = [lost]
    transfer()
    assert [usage_server.reports(index)[0]["meldung_id"] for index in (0, 1)] == [report_id] * 2
    assert list(usage_server.counted) == [report_id] and statuses() == ["gesendet"]


def test_no_transaction_during_the_request(client, usage_server):
    add()
    # Während der Server arbeitet, darf jemand anders schreiben.
    usage_server.before_reply = lambda: add() if len(usage_server.requests) == 1 else None
    transfer()
    assert statuses() == ["gesendet"] * 2


def test_two_triggers_use_one_thread(client, usage_server):
    ids = add(2)
    inside, release = threading.Event(), threading.Event()

    def hold():
        inside.set()
        release.wait(5)

    usage_server.before_reply = hold
    triggers = [threading.Thread(target=sending.start, args=(resume,)) for resume in (False, True, False)]
    for trigger in triggers:
        trigger.start()
    assert inside.wait(5)
    for trigger in triggers:
        trigger.join()
    assert [thread.name for thread in threading.enumerate()].count("verbrauch") == 1
    release.set()
    until(lambda: sending._state["run"] is None)
    assert len(usage_server.requests) == 1 and set(usage_server.counted) == set(ids)


def test_trigger_during_the_last_look_is_not_lost(client, usage_server, monkeypatch):
    original, late = sending.send_packet, []

    def send_packet(limit):
        result = original(limit)
        if not late:
            late.extend(add())  # kommt nach dem Nachsehen, vor dem Ende des Threads
            sending.start()
        return result

    monkeypatch.setattr(sending, "send_packet", send_packet)
    transfer()
    assert list(usage_server.counted) == late


def test_button_ends_the_waiting_time(client, usage_server):
    add()
    usage_server.replies = [500]
    sending.start()
    until(lambda: sending.current_state()["message"] == sending.UNREACHABLE)
    assert sending.current_state()["active"] is False
    sending.start()  # ein gewöhnlicher Auslöser verkürzt das Warten nicht
    time.sleep(0.1)
    assert len(usage_server.requests) == 1
    transfer(resume=True)
    assert statuses() == ["gesendet"]


def test_database_error_is_retried_without_details(client, usage_server, pauses, monkeypatch, caplog):
    add()
    original, failures = sending._mark, [RuntimeError("Titel Geheimprojekt")]

    def mark(*args, **values):
        if failures:
            raise failures.pop()
        original(*args, **values)

    monkeypatch.setattr(sending, "_mark", mark)
    transfer()
    assert pauses == [60] and statuses() == ["gesendet"] and len(usage_server.counted) == 1
    assert "RuntimeError" in caplog.text and "Geheimprojekt" not in caplog.text


# --- Zusammen mit der KI ----------------------------------------------------------


def test_ai_request_triggers_the_transfer(client, ai, usage_server):
    ai.replies = ["kein JSON", answer_text(), "kein JSON", "kein JSON", "kein JSON"]
    url = new_design(client)
    assert send(client, url).status_code == 200
    assert code(send(client, url)) == "ai_answer_invalid"  # auch gescheiterte Anfragen
    until(lambda: len(usage_server.counted) == 5)


def test_ai_answers_while_the_server_hangs(client, ai, usage_server):
    release = threading.Event()
    usage_server.before_reply = lambda: release.wait(10)
    ai.replies = [answer_text(), answer_text()]
    url = new_design(client)
    assert send(client, url).status_code == 200 and send(client, url).status_code == 200
    assert usage_server.counted == {} and not release.is_set()
    release.set()
    until(lambda: statuses() == ["gesendet"] * 2)
    assert len(usage_server.counted) == 2


def test_offline_reports_arrive_after_restart_exactly_once(db_file, fake_ai, usage_server, monkeypatch, tmp_path):
    monkeypatch.setenv("TIMBERTALK_DESIGNS_DIR", str(tmp_path / "designs"))
    usage_server.close()
    fake_ai.replies = [answer_text(), answer_text()]
    with TestClient(app) as client:
        url = new_design(client)
        assert send(client, url).status_code == 200 and send(client, url).status_code == 200
        until(lambda: sending.current_state()["message"] == sending.UNREACHABLE)
    assert statuses() == ["offen"] * 2

    again = UsageServer(USAGE_TOKEN, usage_server.port)
    try:
        with TestClient(app):
            until(lambda: statuses() == ["gesendet"] * 2)
        assert set(again.counted) == {row.report_id for row in rows()}
        assert sum(len(again.reports(index)) for index in range(len(again.requests))) == 2
    finally:
        again.close()


def test_nothing_confidential_leaves_the_house(client, ai, usage_server, caplog):
    caplog.set_level(logging.DEBUG)
    ai.replies = [answer_text([make_part("BAUTEILGEHEIM", (0, 0, 0), (0, 0, 2000), kind="ARTGEHEIM", material="HOLZGEHEIM")],
                              "ANTWORTGEHEIM", "TITELGEHEIM")]
    send(client, new_design(client), "NACHRICHTGEHEIM")
    until(lambda: len(usage_server.counted) == 1)

    [request] = usage_server.requests
    [report] = usage_server.reports()
    # Genau die sieben Felder aus dem Vertrag, nicht mehr.
    assert list(report) == ["meldung_id", "projekt", "modul", "ki", "token_gesendet", "token_erhalten", "tag"]
    sent = request["raw"].decode() + str({name: value for name, value in request["headers"].items() if name != "Authorization"})
    stored = str([row.model_dump() for row in rows()])
    for text in (sent, stored, caplog.text):
        assert "GEHEIM" not in text and USAGE_TOKEN not in text and TEST_KEY not in text


# --- Einstellungen ----------------------------------------------------------------


@pytest.mark.parametrize("address, url", [
    ("https://zahlen.example.org", "https://zahlen.example.org/api/reports"),
    ("https://zahlen.example.org:8443/", "https://zahlen.example.org:8443/api/reports"),
    ("http://127.0.0.1:9000", "http://127.0.0.1:9000/api/reports"),
    ("http://localhost:9000", "http://localhost:9000/api/reports"),
    ("http://[::1]:9000", "http://[::1]:9000/api/reports"),
    ("http://zahlen.example.org", None), ("http://192.168.0.4", None), ("http://127.0.0.1.example.org", None),
    ("http://localhost@example.org", None), ("https://name:wort@example.org", None),
    ("https://example.org/pfad", None), ("https://example.org?x=1", None), ("https://example.org:abc", None),
    ("http://localhost\\@example.org", None), ("example.org", None), ("ftp://example.org", None),
    ("https://", None), ("https://[kaputt", None), ("https://bei spiel.de", None),
])
def test_only_safe_addresses(address, url):
    assert sending.server_url(address) == url


@pytest.mark.parametrize("address, token, hint", [
    ("", "", ""), ("https://example.org", "", "Zugang"), ("", "x", "Adresse"),
    ("http://example.org", "x", "https://"), ("https://example.org", "zugang\nzwei", "ungültige Zeichen"),
])
def test_wrong_setup_is_a_hint_and_does_not_stop_the_app(db_file, monkeypatch, address, token, hint):
    monkeypatch.setenv("TIMBERTALK_USAGE_URL", address)
    monkeypatch.setenv("TIMBERTALK_USAGE_TOKEN", token)
    with TestClient(app) as client:
        assert client.get("/api/cad/health").json()["db"] == "verbunden"
    url, stored_token, message = sending.read_config()
    assert (url, stored_token) == ("", "") and hint in message and bool(message) == bool(hint)
    assert not token or token not in message
