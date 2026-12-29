"""Automatische Korrektur über die API, mit Test-KI und nachgebautem oder echtem Bau."""

import json
import sqlite3

import pytest
from sqlmodel import Session, select

from timbertalk_cad.cad import adapter, read_parts
from timbertalk_cad.cad.test_run_job_freecad import EXAMPLES
from timbertalk_cad.cad.test_supports import model, post, purlin
from timbertalk_cad.conftest import answer_text
from timbertalk_cad.db import get_engine
from timbertalk_cad.features.assistant import correcting, service
from timbertalk_cad.features.usage.models import CadAiUsage

AI = "/api/cad/ai"
SHORT_POST = "Pfosten 2 liegt nicht richtig auf: endet 30 mm unter Pfette 1."
ONE_PLACE = "Pfette 1 liegt nicht richtig auf: nur an einer Stelle."


@pytest.fixture
def ai(client, fake_ai, monkeypatch, tmp_path):
    monkeypatch.setenv("TIMBERTALK_DESIGNS_DIR", str(tmp_path / "designs"))
    return fake_ai


class Builds:
    """Zählt die Bauten. Ohne FreeCAD nachgebaut, die Prüfung der Auflager ist die echte."""

    def __init__(self, real):
        self.jobs, self.failures = [], []  # failures: Fehlercodes der nächsten Bauten, None = gelingt
        self.with_findings = True
        self.real = real

    def run_job(self, job, script):
        self.jobs.append(job)
        code = self.failures.pop(0) if self.failures else None
        if code:
            return {"ok": False, "files": {}, "bom": [], "kennwerte": {}, "checks": [], "parts": [],
                    "errors": [{"code": code, "meldung": f"Bau: {code}"}]}
        if self.real:
            return self.real(job, script=script)
        run = service.Path(job["out_dir"]) / f"run-{len(self.jobs)}"
        run.mkdir(parents=True)
        for kind in job["outputs"]:
            (run / kind).write_text(kind, encoding="utf-8")
        findings = []
        checks = read_parts.make_support_hints(model(job["parts"]), findings)
        result = {"ok": True, "files": {kind: f"{run.name}/{kind}" for kind in job["outputs"]}, "bom": [], "errors": [],
                  "parts": job["parts"], "kennwerte": {"volumen_gesamt_m3": "0.1"}, "checks": checks}
        return {**result, "befunde": findings} if self.with_findings else result


@pytest.fixture
def fake_builds(monkeypatch):
    builds = Builds(None)
    monkeypatch.setattr(service.adapter, "run_job", builds.run_job)
    return builds


@pytest.fixture(params=["nachgebaut", pytest.param("freecad", marks=pytest.mark.freecad)])
def builds(request, monkeypatch):
    builds = Builds(adapter.run_job if request.param == "freecad" else None)
    monkeypatch.setattr(service.adapter, "run_job", builds.run_job)
    return builds


def good():
    return [post(1, 60), post(2, 2940), purlin()]


def short(gap=30):
    return [post(1, 60), post(2, 2940, top=2200 - gap), purlin()]


def new_design(client) -> str:
    return f"{AI}/designs/{client.post(f'{AI}/designs').json()['id']}"


def send(client, url, text="Ein Rahmen"):
    response = client.post(f"{url}/messages", json={"text": text, "model": "claude"})
    assert response.status_code == 200, response.text


def build(client, url) -> dict:
    client.post(f"{url}/build")
    return client.get(url).json()


def correct(client, url):
    return client.post(f"{url}/corrections", json={"model": "claude"})


def play(client, url, text="Ein Rahmen") -> dict:
    """Ablauf der Oberfläche: Nachricht, Bau, dann Korrekturen, solange eine ansteht."""
    send(client, url, text)
    data = build(client, url)
    for _ in range(5):
        if data["correction"] is None:
            return data
        response = correct(client, url)
        assert response.status_code == 200, response.text
        data = build(client, url) if response.json()["messages"][-1]["part_count"] else response.json()
    raise AssertionError("Die Korrektur endet nicht.")


def rounds(data) -> list[int]:
    return [message["correction"] for message in data["messages"]]


def failed_checks(data) -> list[str]:
    return [check["meldung"] for check in data["build"]["checks"] if not check["ok"]]


def last_question(ai) -> str:
    content = ai.requests[-1]["body"]["messages"][-1]["content"]
    return content if isinstance(content, str) else "".join(block["text"] for block in content)


# --- Runden -----------------------------------------------------------------------


def test_good_model_needs_no_correction(client, ai, fake_builds):
    url = new_design(client)
    ai.replies = [answer_text(good())]
    data = play(client, url)
    assert (len(ai.requests), len(fake_builds.jobs), rounds(data)) == (1, 1, [0, 0])
    response = correct(client, url)
    assert (response.status_code, response.json()["errors"][0]["code"]) == (409, "nothing_to_correct")


def test_first_round_helps(client, ai, builds):
    url = new_design(client)
    ai.replies = [answer_text(short(), titel="Rahmen"), answer_text(good(), "Pfosten 2 ist länger.", titel="Anderer Titel")]
    send(client, url)
    data = build(client, url)
    assert data["correction"] == {"round": 1, "max": 2, "points": data["correction"]["points"], "take_back": False}
    assert {SHORT_POST, ONE_PLACE} <= set(data["correction"]["points"])
    assert client.get(url).json() == data and len(ai.requests) == 1  # Laden kostet nichts

    assert correct(client, url).json()["correction"] is None  # erst nach dem Bau wieder
    question = last_question(ai)
    assert question.startswith("Automatische Prüfung, Korrektur 1 von 2:\n- ") and f"- {SHORT_POST}\n" in question
    assert correcting.RULES in question and "Offene Hinweise" not in question
    assert json.loads(question.split("(JSON):\n")[1]) == short()

    data = build(client, url)
    assert (data["correction"], failed_checks(data), rounds(data), data["title"]) == (None, [], [0, 0, 1, 1], "Rahmen")
    assert data["messages"][2]["text"].endswith(ONE_PLACE)  # ohne die Regeln für die KI
    assert data["input_tokens"] == 200 and len(ai.requests) == 2


def test_second_round_helps(client, ai, builds):
    url = new_design(client)
    ai.replies = [answer_text(short(30)), answer_text(short(20)), answer_text(good())]
    data = play(client, url)
    assert (failed_checks(data), rounds(data), len(ai.requests)) == ([], [0, 0, 1, 1, 2, 2], 3)


def test_no_round_helps(client, ai, builds):
    url = new_design(client)
    ai.replies = [answer_text(short(30)), answer_text(short(20)), answer_text(short(10))]
    data = play(client, url)
    assert (rounds(data), len(ai.requests)) == ([0, 0, 1, 1, 2, 2], 3)
    assert "Pfosten 2 (endet 10 mm unter Pfette 1)" in " ".join(failed_checks(data))
    assert correct(client, url).status_code == 409


@pytest.mark.parametrize("worse_round", [1, 2])
def test_worse_correction_is_taken_back(client, ai, builds, worse_round):
    url = new_design(client)
    worse = [post(1, 60, top=2100), post(2, 2940, top=2100), purlin()]
    before = [short(30), short(20)][:worse_round]
    ai.replies = [answer_text(parts) for parts in (*before, worse)]
    data = play(client, url)
    assert len(ai.requests) == 1 + worse_round
    assert rounds(data)[-4:] == [worse_round] * 4
    last = data["messages"][-1]
    assert (last["model_id"], last["part_count"]) == (None, 3)
    assert [part["ende"]["z"] for part in data["build"]["parts"] if part["bauteil"] == "Pfosten"] == [2200, before[-1][1]["ende"]["z"]]
    assert data["input_tokens"] == 100 * (1 + worse_round)
    assert correct(client, url).status_code == 409


@pytest.mark.parametrize("reply", [answer_text(nachricht="Der Balken liegt auf der Hauswand."), answer_text(short()[::-1])],
                         ids=["ohne Bauteile", "dieselbe Liste"])
def test_ai_changes_nothing(client, ai, fake_builds, reply):
    url = new_design(client)
    ai.replies = [answer_text(short()), reply]
    data = play(client, url)
    assert (len(ai.requests), len(fake_builds.jobs), rounds(data)) == (2, 1, [0, 0, 1, 1])
    assert data["messages"][-1]["part_count"] is None
    assert data["build"]["status"] == "ok" and failed_checks(data)


# --- Nur neue Fehler ----------------------------------------------------------------


def test_old_points_are_left_out(client, ai, builds):
    url = new_design(client)
    ai.replies = [answer_text(short()), answer_text(nachricht="Gewollt."), answer_text(
        [*short(40), post(3, 1500, 3000)])]  # der alte Fehler mit anderem Maß; der neue Pfosten steht frei
    play(client, url)
    count = len(ai.requests)
    send(client, url, "Ein Pfosten dazu")
    data = build(client, url)
    points = (data["correction"] or {}).get("points", [])
    assert not any("Pfosten 2" in point or "Pfette 1" in point for point in points)
    assert len(ai.requests) == count + 1 and failed_checks(data)


def test_same_error_after_new_wish_needs_no_correction(client, ai, builds):
    url = new_design(client)
    ai.replies = [answer_text(short()), answer_text(nachricht="Gewollt."),
                  answer_text([{**part, "material": "Lärche"} for part in short(40)])]
    play(client, url)
    data = play(client, url, "Alles aus Lärche")
    assert (len(ai.requests), rounds(data)) == (3, [0, 0, 1, 1, 0, 0])
    assert failed_checks(data)


def carport_parts() -> list[dict]:
    result = json.loads((EXAMPLES / "result_ok_1_stellplatz.json").read_text(encoding="utf-8"))
    return [{key: part[key] for key in part if key != "laenge_mm"} for part in result["parts"]]


def adopt(client, parts) -> str:
    carport = client.post("/api/cad/designs", json={"template_id": "carport"}).json()
    with Session(get_engine()) as session:
        number = service.adopt_carport(session, carport["id"], parts, None)
        session.commit()
    return f"{AI}/designs/{number}"


def test_adopted_carport_keeps_its_old_hints(client, ai, builds):
    parts = carport_parts()
    url = adopt(client, parts)
    wider = [{**part, "breite_mm": 100} if part["name"] == "Sparren 04" else part for part in parts]
    ai.replies = [answer_text(wider)]
    data = play(client, url, "Dieser Sparren 100 mm breit")
    assert (len(ai.requests), len(builds.jobs)) == (1, 2)  # die Vergleichsfassung wird nachgebaut
    assert "Sparren 01 (ohne Auflager), Sparren 07 (ohne Auflager)" in " ".join(failed_checks(data))


def test_adopted_carport_corrects_only_the_new_error(client, ai, builds):
    parts = carport_parts()
    url = adopt(client, parts)
    # Ohne Pfosten hängt sein Kopfband nur noch am Querträger.
    ai.replies = [answer_text([part for part in parts if part["name"] != "Pfosten vorne Links"]), answer_text(parts)]
    send(client, url, "Mach es offener")
    points = build(client, url)["correction"]["points"]
    assert points and not any("Sparren" in point or "stecken ineinander" in point for point in points)
    assert correct(client, url).status_code == 200
    question = last_question(ai).split("Regeln für diese Korrektur")[0]
    assert "Kopfband Vorne links" in question and "Sparren" not in question
    data = build(client, url)
    assert data["correction"] is None and "Sparren 01" in " ".join(failed_checks(data))


def test_direct_edit_is_never_corrected(client, ai, fake_builds):
    url = new_design(client)
    ai.replies = [answer_text(good())]
    play(client, url)
    edit = client.post(f"{url}/edits", json={"teil": "Pfosten 2", "loeschen": True}).json()
    assert edit["correction"] is None
    data = build(client, url)
    assert data["correction"] is None and "Pfette 1 (nur an einer Stelle)" in " ".join(failed_checks(data))
    assert (len(ai.requests), len(fake_builds.jobs), correct(client, url).status_code) == (1, 2, 409)


def test_what_was_not_checkable_before_is_not_new():
    earlier = {"befunde": [], "checks": [{"id": "auflager", "ok": False}]}
    result = {"befunde": [{"pruefung": "auflager", "teile": ["A"], "meldung": "A"}, {"pruefung": "auf_dem_boden", "teile": [], "meldung": "B"}]}
    assert correcting.new_points(result, earlier) == ["B"]
    assert correcting.new_points(result, None) == ["A", "B"]


# --- Was nicht korrigiert wird --------------------------------------------------------


def test_failing_check_is_not_corrected(client, ai, fake_builds, monkeypatch):
    def broken(parts):
        raise ValueError("Rechenfehler")

    monkeypatch.setattr(read_parts.supports, "check_model", broken)
    url = new_design(client)
    ai.replies = [answer_text(short())]
    data = play(client, url)
    assert len(ai.requests) == 1 and all("nicht geprüft" in text for text in failed_checks(data))


@pytest.mark.parametrize("code", ["freecad_failed", "freecad_timeout", "export_failed", "result_missing"])
def test_technical_failure_is_not_corrected(client, ai, fake_builds, code):
    url = new_design(client)
    ai.replies = [answer_text(short())]
    fake_builds.failures = [code]
    data = play(client, url)
    assert (len(ai.requests), data["build"]["status"], data["correction"]) == (1, "failed", None)


@pytest.mark.parametrize("code", ["build_failed", "bom_mismatch"])
def test_failed_build_is_corrected(client, ai, fake_builds, code):
    url = new_design(client)
    # Danach lässt es sich bauen, hat aber zwei Punkte statt einem: Das ist nicht schlechter.
    ai.replies = [answer_text(good()), answer_text(short()), answer_text(good())]
    fake_builds.failures = [code]
    send(client, url)
    assert build(client, url)["correction"]["points"] == [f"Bau: {code}"]
    assert correct(client, url).status_code == 200
    data = build(client, url)
    assert data["correction"]["round"] == 2 and not data["correction"]["take_back"]


def test_correction_that_cannot_be_built_is_taken_back(client, ai, fake_builds):
    url = new_design(client)
    ai.replies = [answer_text(short()), answer_text(good())]
    fake_builds.failures = [None, "build_failed"]
    data = play(client, url)
    assert (len(ai.requests), data["build"]["status"]) == (2, "ok")
    assert data["messages"][-1]["model_id"] is None


def test_unknown_comparison_means_no_correction(client, ai, fake_builds, tmp_path):
    url = adopt(client, good())
    ai.replies = [answer_text(short())]
    fake_builds.failures = [None, "freecad_timeout"]
    data = play(client, url)
    assert (len(ai.requests), data["build"]["status"]) == (1, "ok")
    assert len(list((tmp_path / "designs").rglob("result.json"))) == 1  # der gescheiterte Vergleich ist nicht gespeichert


def test_old_build_without_findings(client, ai, fake_builds):
    url = new_design(client)
    ai.replies = [answer_text(short()), answer_text(short(40))]
    fake_builds.with_findings = False
    assert play(client, url)["build"]["status"] == "ok"
    # Für den nächsten Wunsch wird die alte Fassung einmal neu geprüft.
    fake_builds.with_findings = True
    assert play(client, url, "Etwas kürzer")["correction"] is None
    assert (len(ai.requests), len(fake_builds.jobs)) == (2, 3)


# --- Fehler während der Korrektur -------------------------------------------------------


def test_conversation_continued_during_correction(client, ai, fake_builds, db_file):
    url = new_design(client)
    ai.replies = [answer_text(short()), answer_text(good())]
    send(client, url)
    build(client, url)

    def second_tab():
        with sqlite3.connect(db_file, timeout=1) as connection:
            connection.execute("INSERT INTO cad_ai_message (design_pk, role, text, input_tokens, output_tokens, created_at)"
                               " VALUES (1, 'user', 'Zweiter Tab', 0, 0, '2026-12-28 10:00:00.000000')")
        connection.close()

    ai.before_reply = second_tab
    response = correct(client, url)
    assert (response.status_code, response.json()["errors"][0]["code"]) == (409, "conversation_changed")
    assert [message["text"] for message in client.get(url).json()["messages"]][2:] == ["Zweiter Tab"]
    with Session(get_engine()) as session:
        assert len(session.exec(select(CadAiUsage)).all()) == 2


def test_ai_not_reachable(client, ai, fake_builds):
    url = new_design(client)
    ai.replies = [answer_text(short()), 429]
    send(client, url)
    before = build(client, url)
    response = correct(client, url)
    assert (response.status_code, response.json()["errors"][0]["code"]) == (503, "ai_limit")
    assert client.get(url).json() == before and failed_checks(before)


def test_unknown_design(client, ai):
    assert correct(client, f"{AI}/designs/99").status_code == 404


def test_at_most_20_points_in_the_question():
    todo = {"round": 2, "max": 2, "points": [f"P{n}" for n in range(23)], "take_back": False}
    lines = correcting.question_text(todo).splitlines()
    assert lines[0] == "Automatische Prüfung, Korrektur 2 von 2:" and lines[20:] == ["- P19", "- und 3 weitere"]
    assert len(todo["points"]) == 23
