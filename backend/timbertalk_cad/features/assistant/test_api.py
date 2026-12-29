"""Gespräch, Versionen und Bau über die API, immer mit der Test-KI."""

import json
import sqlite3

import pytest

from timbertalk_cad.conftest import TEST_KEY, answer_text, make_part, terrace_parts
from timbertalk_cad.features.assistant import service

AI = "/api/cad/ai"


@pytest.fixture
def ai(client, fake_ai, monkeypatch, tmp_path):
    monkeypatch.setenv("TIMBERTALK_DESIGNS_DIR", str(tmp_path / "designs"))
    return fake_ai


@pytest.fixture
def fake_build(monkeypatch):
    """Baut ohne FreeCAD: schreibt vier Dateien in einen Laufordner, wie der Adapter."""
    jobs = []

    def run_job(job, script):
        assert script == "run_parts_job.py"
        jobs.append(job)
        run = service.Path(job["out_dir"]) / f"run-{len(jobs)}"
        run.mkdir(parents=True)
        for kind in job["outputs"]:
            (run / f"datei.{kind}").write_text(f"{kind} {len(jobs)}", encoding="utf-8")
        return {
            "ok": True, "files": {kind: f"{run.name}/datei.{kind}" for kind in job["outputs"]},
            "bom": [{"bauteil": "Pfosten"}], "errors": [],
            "parts": [{**part, "laenge_mm": 1000} for part in job["parts"]],
            "kennwerte": {"volumen_gesamt_m3": "0.1", "anzahl_bauteile": len(job["parts"])},
            "checks": [{"id": "bauteile_verbunden", "ok": False, "meldung": "Ohne Verbindung: Sparren 1."},
                       {"id": "keine_durchdringung", "ok": True, "meldung": "Nichts steckt ineinander."}],
        }

    monkeypatch.setattr(service.adapter, "run_job", run_job)
    return jobs


def new_design(client) -> str:
    response = client.post(f"{AI}/designs")
    assert response.status_code == 201
    return f"{AI}/designs/{response.json()['id']}"


def send(client, url, text="Ein Terrassendach", model="claude"):
    return client.post(f"{url}/messages", json={"text": text, "model": model})


def code(response) -> str:
    [error] = response.json()["errors"]
    assert set(error) == {"node", "code", "meldung"}
    return error["code"]


def test_models_show_no_keys_or_addresses(client, ai):
    response = client.get(f"{AI}/models")
    assert response.json() == [
        {"id": "claude", "label": "Test Claude", "available": True},
        {"id": "mini", "label": "Test Mini", "available": True},
        {"id": "strikt", "label": "Test Strikt", "available": True},
        {"id": "zu", "label": "Test Zu", "available": False},
    ]


def test_shipped_models_without_keys(client):
    models = client.get(f"{AI}/models").json()
    assert len(models) == 6 and not any(model["available"] for model in models)


def test_question_does_not_build(client, ai, fake_build):
    url = new_design(client)
    ai.replies = [answer_text(nachricht="Wie tief?")]

    data = send(client, url).json()

    assert [(m["role"], m["text"], m["model_label"], m["part_count"]) for m in data["messages"]] == [
        ("user", "Ein Terrassendach", None, None), ("assistant", "Wie tief?", "Test Claude", None)]
    assert (data["input_tokens"], data["output_tokens"], data["build"]) == (100, 50, None)
    assert client.get(url).json() == data
    assert code(client.post(f"{url}/build")) == "no_parts"
    assert client.post(f"{url}/build").status_code == 409
    assert fake_build == []


def test_change_makes_new_version_and_keeps_old_files(client, ai, fake_build, tmp_path):
    url = new_design(client)
    ai.replies = [answer_text(terrace_parts(), "Fertig."), answer_text(terrace_parts()[:15], "Geändert.")]

    assert send(client, url).json()["build"] is None
    assert client.post(f"{url}/build").status_code == 200
    first = client.get(url).json()["build"]
    assert first["status"] == "ok" and first["files"] == ["fcstd", "csv", "pdf", "glb"]
    old = {path: path.read_bytes() for path in (tmp_path / "designs").rglob("*") if path.is_file()}

    data = send(client, url, "Ein Kopfband weg", model="mini").json()
    assert data["build"] is None and data["messages"][-1]["part_count"] == 15
    assert client.get(f"{url}/files/pdf").status_code == 404
    assert client.post(f"{url}/build").json()["kennwerte"]["anzahl_bauteile"] == 15

    assert [job["out_dir"].split("/designs/")[1] for job in fake_build] == ["ki-1/2", "ki-1/4"]
    assert all(path.read_bytes() == content for path, content in old.items())
    # Die zweite KI bekommt den Verlauf nur als Text, dazu Stand und offene Hinweise.
    system, *messages = ai.requests[1]["body"]["messages"]
    assert messages[:2] == [{"role": "user", "content": "Ein Terrassendach"}, {"role": "assistant", "content": "Fertig."}]
    new = messages[2]["content"]
    assert new.startswith("Ein Kopfband weg\n") and "Ohne Verbindung: Sparren 1." in new and "Nichts steckt" not in new
    assert json.loads(new.split("(JSON):\n")[1].split("\n\n")[0]) == terrace_parts()


def test_question_after_version_keeps_model(client, ai, fake_build):
    url = new_design(client)
    ai.replies = [answer_text(terrace_parts(), "Fertig."), answer_text(nachricht="KVH ist trockenes Bauholz.")]
    send(client, url)
    client.post(f"{url}/build")
    assert send(client, url, "Was ist KVH?").json()["build"]["status"] == "ok"
    client.post(f"{url}/build")
    assert len(fake_build) == 1  # fertig gebaut: kein zweiter Lauf


def test_downloads(client, ai, fake_build):
    url = new_design(client)
    assert code(client.get(f"{url}/bom")) == "not_built"
    ai.replies = [answer_text(terrace_parts(), "Fertig.")]
    send(client, url)
    client.post(f"{url}/build")
    assert client.get(f"{url}/bom").json() == {
        "design_id": 1, "rows": [{"bauteil": "Pfosten"}], "volumen_gesamt_m3": "0.1"}
    for kind, name in (("fcstd", "modell_1.FCStd"), ("glb", "modell_1.glb"),
                       ("csv", "stueckliste_modell_1.csv"), ("pdf", "stueckliste_modell_1.pdf")):
        file = client.get(f"{url}/files/{kind}")
        assert file.status_code == 200 and f'filename="{name}"' in file.headers["content-disposition"]
    assert code(client.get(f"{url}/files/exe")) == "unknown_file_type"


def test_failed_build_can_be_repeated_without_ai(client, ai, monkeypatch):
    url = new_design(client)
    ai.replies = [answer_text(terrace_parts(), "Fertig.")]
    send(client, url)
    failure = {"ok": False, "files": {}, "bom": [], "kennwerte": {}, "checks": []}
    for error, status in (("freecad_timeout", 504), ("build_failed", 422)):
        monkeypatch.setattr(service.adapter, "run_job", lambda job, script: {
            **failure, "errors": [{"code": error, "meldung": "Kaputt"}]})
        response = client.post(f"{url}/build")
        assert (response.status_code, code(response)) == (status, error)
        assert client.get(url).json()["build"]["status"] == "failed"
    assert len(ai.requests) == 1


def test_failed_request_saves_nothing(client, ai):
    url = new_design(client)
    ai.replies = [429]
    response = send(client, url)
    assert (response.status_code, code(response)) == (503, "ai_limit")
    assert client.get(url).json()["messages"] == []
    assert code(send(client, url, model="zu")) == "ai_key_missing"
    assert code(send(client, url, model="gibt-es-nicht")) == "ai_unknown_model"


@pytest.mark.parametrize("text", ["", "  \n", "x" * 4001, "\ud800", "a\0b"])
def test_invalid_text(client, ai, text):
    url = new_design(client)
    response = client.post(f"{url}/messages", content=json.dumps({"text": text, "model": "claude"}),
                           headers={"Content-Type": "application/json"})
    assert response.status_code == 422
    assert ai.requests == []
    if text != "\ud800":  # halbe Unicode-Paare lehnt schon FastAPI ab
        assert code(response) == "text_invalid"


def test_longest_text(client, ai):
    ai.replies = [answer_text()]
    assert send(client, new_design(client), "x" * 4000).status_code == 200


def test_conversation_changed_meanwhile(client, ai, db_file):
    url = new_design(client)
    ai.replies = [answer_text()]

    def second_tab():  # schreibt während der KI-Anfrage: Die Datenbank darf nicht gesperrt sein
        with sqlite3.connect(db_file, timeout=1) as connection:
            connection.execute("INSERT INTO cad_ai_message (design_pk, role, text, input_tokens, output_tokens, created_at)"
                               " VALUES (1, 'user', 'Zweiter Tab', 0, 0, '2026-12-28 10:00:00.000000')")
        connection.close()

    ai.before_reply = second_tab
    response = send(client, url)
    assert (response.status_code, code(response)) == (409, "conversation_changed")
    assert [m["text"] for m in client.get(url).json()["messages"]] == ["Zweiter Tab"]


def test_history_is_limited_to_20_messages(client, ai):
    url = new_design(client)
    ai.replies = [answer_text(nachricht=f"Antwort {n}") for n in range(12)]
    for number in range(12):
        send(client, url, f"Frage {number}")
    messages = ai.requests[-1]["body"]["messages"]
    assert len(messages) == 21
    assert messages[0] == {"role": "user", "content": "Frage 1"}


def test_build_of_an_older_database_is_not_shown(client, ai, fake_build, tmp_path):
    url = new_design(client)
    ai.replies = [answer_text(terrace_parts(), "Fertig.")]
    send(client, url)
    client.post(f"{url}/build")
    [path] = (tmp_path / "designs").rglob("result.json")
    path.write_text(json.dumps({**json.loads(path.read_text()), "version_created_at": "2025-01-01T00:00:00"}))
    assert client.get(url).json()["build"] is None


def test_old_build_without_parts_is_shown_and_built_again(client, ai, fake_build, tmp_path):
    url = new_design(client)
    ai.replies = [answer_text(terrace_parts(), "Fertig.")]
    send(client, url)
    client.post(f"{url}/build")
    assert client.get(url).json()["build"]["parts"][0]["name"] == "Pfosten vorne 1"
    [path] = (tmp_path / "designs").rglob("result.json")
    result = json.loads(path.read_text())
    del result["parts"]
    path.write_text(json.dumps(result))

    build = client.get(url).json()["build"]
    assert (build["status"], build["parts"]) == ("ok", None)
    assert client.get(f"{url}/files/glb").status_code == 200
    client.post(f"{url}/build")
    assert len(fake_build) == 2 and len(client.get(url).json()["build"]["parts"]) == 16


def test_unknown_design_and_missing_database(client, ai, monkeypatch, tmp_path):
    url = f"{AI}/designs/99"
    for response in (client.get(url), send(client, url), client.post(f"{url}/build"), client.get(f"{url}/bom"),
                     client.get(f"{url}/files/glb")):
        assert (response.status_code, code(response)) == (404, "not_found")
    monkeypatch.setenv("TIMBERTALK_DB_PATH", str(tmp_path / "fehlt.db"))
    assert code(client.post(f"{AI}/designs")) == "db_missing"


def test_key_is_nowhere(client, ai, fake_build, caplog, tmp_path, db_file):
    caplog.set_level("DEBUG")
    url = new_design(client)
    ai.replies = [answer_text(terrace_parts(), "Fertig."), 401, "nein", "nein", "nein"]
    bodies = [send(client, url).text, client.post(f"{url}/build").text, send(client, url).text,
              send(client, url, model="mini").text, client.get(url).text, client.get(f"{AI}/models").text]
    assert len(ai.requests) == 5
    assert TEST_KEY not in "".join(bodies) + caplog.text
    assert "Ein Terrassendach" not in caplog.text
    files = [path for path in tmp_path.rglob("*") if path.is_file()]
    assert db_file in files
    assert not any(TEST_KEY.encode() in path.read_bytes() for path in files)


@pytest.mark.freecad
def test_terrace_roof_from_message_to_files(client, ai):
    url = new_design(client)
    floating = make_part("Lampe", (2000, 1500, 1000), (2000, 1500, 1200))
    ai.replies = [answer_text(terrace_parts(), "Fertig."), answer_text([*terrace_parts(), floating], "Mit Lampe.")]
    send(client, url)
    built = client.post(f"{url}/build")
    assert built.status_code == 200, built.text
    assert built.json()["kennwerte"]["hoehe_z_mm"] == 3123
    assert [row["anzahl"] for row in client.get(f"{url}/bom").json()["rows"]] == [3, 3, 2, 6, 2]
    starts = {"fcstd": b"PK", "csv": "\ufeffbauteil".encode(), "pdf": b"%PDF", "glb": b"glTF"}
    for kind, start in starts.items():
        assert client.get(f"{url}/files/{kind}").content.startswith(start)
    send(client, url, "Eine Lampe dazu")
    checks = client.post(f"{url}/build").json()["checks"]
    assert "Lampe" in checks[0]["meldung"]


@pytest.mark.freecad
def test_support_hints_are_sent_with_the_next_message(client, ai):
    url = new_design(client)
    parts = [make_part("Pfosten 1", (60, 0, 0), (60, 0, 2200), (120, 120)),
             make_part("Pfette 1", (0, 0, 2300), (6000, 0, 2300), (120, 200))]
    ai.replies = [answer_text(parts, "Fertig."), answer_text(nachricht="Welche Höhe?")]
    send(client, url)
    built = client.post(f"{url}/build")
    assert built.status_code == 200, built.text
    hint = "Ohne ausreichendes Auflager: Pfette 1 (nur an einer Stelle)."
    assert [check["meldung"] for check in built.json()["checks"] if not check["ok"]] == [hint]
    send(client, url, "Behebe die Hinweise")
    assert hint in json.dumps(ai.requests[1]["body"]["messages"][-1], ensure_ascii=False)
