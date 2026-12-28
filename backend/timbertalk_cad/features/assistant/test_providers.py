"""Beide Anbindungen gegen einen lokalen Testserver."""

import socket
import time

import pytest

from timbertalk_cad.conftest import TEST_KEY, anthropic_reply, answer_text, openai_reply, terrace_parts
from timbertalk_cad.features.assistant import asking, providers
from timbertalk_cad.features.assistant.answer import SCHEMA
from timbertalk_cad.features.assistant.providers import AiError, call_model, find_model, load_models

QUESTION = [{"role": "user", "content": "Ein Terrassendach"}]


def ask(model_id, **options):
    return asking.ask(find_model(model_id), QUESTION, **options)


def error_of(model_id, **options) -> AiError:
    with pytest.raises(AiError) as caught:
        ask(model_id, **options)
    return caught.value


def test_shipped_models_are_complete():
    entries = load_models()
    assert [entry["id"] for entry in entries] == ["claude-sonnet", "claude-opus", "claude-haiku", "deepseek", "qwen", "openai"]
    for entry in entries:
        assert entry["key_env"].startswith("TIMBERTALK_")
        assert entry["provider"] in providers.CALLS
        if entry["provider"] == "openai":
            assert entry["base_url"].startswith("https://")
            assert entry["json_format"] in ("json_object", "json_schema")
            assert entry["limit_param"] in ("max_tokens", "max_completion_tokens")
        assert not providers.is_available(entry)  # conftest leert alle Schlüssel


def test_anthropic_request(fake_ai, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fremd")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "fremd")
    fake_ai.replies = [anthropic_reply(answer_text(terrace_parts(), "Fertig."), sent=5184, received=3907)]

    answer, sent, received = ask("claude")

    assert (len(answer["teile"]), sent, received) == (16, 5184, 3907)
    request = fake_ai.requests[0]
    assert request["path"] == "/v1/messages"
    assert TEST_KEY in str(request["headers"]) and "fremd" not in str(request["headers"])
    assert request["body"] == {
        "model": "c-1", "max_tokens": 32000, "system": asking.SYSTEM_FILE.read_text(encoding="utf-8"),
        "messages": QUESTION, "output_config": {"format": {"type": "json_schema", "schema": SCHEMA}},
    }


@pytest.mark.parametrize("model_id, limit, response_format", [
    ("mini", "max_tokens", {"type": "json_object"}),
    ("strikt", "max_completion_tokens",
     {"type": "json_schema", "json_schema": {"name": "antwort", "strict": True, "schema": SCHEMA}}),
])
def test_openai_request(fake_ai, monkeypatch, model_id, limit, response_format):
    monkeypatch.setenv("OPENAI_ORG_ID", "org-fremd")
    monkeypatch.setenv("OPENAI_PROJECT_ID", "proj-fremd")
    monkeypatch.setenv("OPENAI_API_KEY", "fremd")
    fake_ai.replies = [answer_text()]

    assert ask(model_id)[1:] == (100, 50)

    request = fake_ai.requests[0]
    assert request["path"] == "/v1/chat/completions"
    assert request["headers"]["authorization"] == f"Bearer {TEST_KEY if model_id == 'mini' else 'ohne'}"
    assert "fremd" not in str(request["headers"])
    system = {"role": "system", "content": asking.SYSTEM_FILE.read_text(encoding="utf-8")}
    assert request["body"] == {
        "model": "m-1", "messages": [system, *QUESTION], "response_format": response_format, limit: 32000,
    }


@pytest.mark.parametrize("model_id", ["claude", "mini"])
@pytest.mark.parametrize("status, http, code", [
    (401, 502, "ai_key_rejected"), (403, 502, "ai_key_rejected"),
    (429, 503, "ai_limit"), (402, 503, "ai_limit"),
    (500, 502, "ai_unavailable"), (503, 502, "ai_unavailable"), (529, 502, "ai_unavailable"),
    (400, 502, "ai_request_rejected"), (404, 502, "ai_request_rejected"),
])
def test_status_errors(fake_ai, caplog, model_id, status, http, code):
    fake_ai.replies = [status]
    error = error_of(model_id)
    assert (error.status, error.code) == (http, code)
    assert len(fake_ai.requests) == 1  # max_retries=0
    assert f"Status {status}" in caplog.text
    assert TEST_KEY not in caplog.text + error.meldung and "Terrassendach" not in caplog.text


@pytest.mark.parametrize("model_id, reply, code", [
    ("claude", anthropic_reply("", "refusal"), "ai_refused"),
    ("claude", anthropic_reply("{", "max_tokens"), "ai_too_long"),
    ("mini", openai_reply("", "content_filter"), "ai_refused"),
    ("mini", openai_reply(None, refusal="Nein"), "ai_refused"),
    ("mini", openai_reply("{", "length"), "ai_too_long"),
])
def test_refused_and_too_long(fake_ai, caplog, model_id, reply, code):
    fake_ai.replies = [reply]
    error = error_of(model_id)
    assert (error.status, error.code) == (422, code)
    assert "100 Token gesendet, 50 erhalten" in caplog.text


@pytest.mark.parametrize("model_id", ["claude", "mini"])
def test_unreachable(fake_ai, monkeypatch, model_id):
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{free.getsockname()[1]}"
    monkeypatch.setattr(providers, "ANTHROPIC_URL", url)
    entry = {**find_model(model_id), "base_url": url}
    with pytest.raises(AiError) as caught:
        call_model(entry, "s", QUESTION, 5)
    assert caught.value.code == "ai_unavailable"


@pytest.mark.parametrize("model_id", ["claude", "mini"])
def test_timeout_counts_for_whole_call(fake_ai, model_id):
    # Der Server schickt laufend Leerzeilen: Der timeout der Pakete allein griffe hier nie.
    fake_ai.drip_seconds = 3
    fake_ai.replies = [answer_text()]
    started = time.monotonic()
    with pytest.raises(AiError) as caught:
        call_model(find_model(model_id), "s", QUESTION, 0.4)
    assert (caught.value.status, caught.value.code) == (504, "ai_timeout")
    assert time.monotonic() - started < 2


def test_unknown_model_and_missing_key(fake_ai):
    error = error_of("gibt-es-nicht")
    assert (error.status, error.code) == (422, "ai_unknown_model")
    error = error_of("zu")
    assert (error.status, error.code) == (409, "ai_key_missing")
    assert "Test Zu" in error.meldung and "TT_TEST_FEHLT" in error.meldung


@pytest.mark.parametrize("key", ["schlüssel", "a\nb"])
def test_key_that_cannot_be_sent(fake_ai, monkeypatch, caplog, key):
    monkeypatch.setenv("TT_TEST_KEY", key)
    assert error_of("mini").code == "ai_key_rejected"
    assert key not in caplog.text and fake_ai.requests == []


# --- Korrekturschleife ----------------------------------------------------------


@pytest.mark.parametrize("model_id", ["claude", "mini"])
def test_correction_after_invalid_answer(fake_ai, model_id):
    bad = answer_text([{**terrace_parts()[0], "breite_mm": 0}])
    fake_ai.replies = [bad, answer_text(terrace_parts(), "Fertig.")]

    answer, sent, received = ask(model_id)

    assert len(answer["teile"]) == 16
    assert (sent, received) == (200, 100)  # beide Versuche zählen
    question, wrong, correction = fake_ai.requests[1]["body"]["messages"][-3:]
    assert question == QUESTION[0]
    assert wrong == {"role": "assistant", "content": bad}
    assert "breite_mm" in correction["content"]


@pytest.mark.parametrize("model_id, unusable", [
    ("claude", anthropic_reply("{", "schema_enforcement_failed")), ("claude", anthropic_reply("")),
    ("mini", openai_reply("")), ("mini", openai_reply(None)), ("mini", {**openai_reply(""), "choices": []}),
    ("mini", {**openai_reply("x"), "usage": None}),
])
def test_unusable_answer_is_asked_again(fake_ai, model_id, unusable):
    fake_ai.replies = [unusable, answer_text()]
    assert ask(model_id)[0]["teile"] == []
    assert len(fake_ai.requests) == 2


def test_three_invalid_answers(fake_ai, caplog):
    fake_ai.replies = ["nein"] * 4
    error = error_of("mini")
    assert (error.status, error.code) == (422, "ai_answer_invalid")
    assert len(fake_ai.requests) == 3
    assert len(fake_ai.requests[2]["body"]["messages"]) == 4  # nur der letzte Fehlversuch geht mit
    assert "300 Token gesendet, 150 erhalten" in caplog.text


@pytest.mark.parametrize("used, attempts", [(219, 2), (221, 1)])
def test_no_new_attempt_below_20_seconds(fake_ai, used, attempts):
    times = iter([0, 0, used, 240])
    fake_ai.replies = ["nein", answer_text()]
    if attempts == 2:
        ask("mini", clock=lambda: next(times))
    else:
        assert error_of("mini", clock=lambda: next(times)).code == "ai_answer_invalid"
    assert len(fake_ai.requests) == attempts
