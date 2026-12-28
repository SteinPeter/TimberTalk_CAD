"""Gemeinsame Test-Hilfen: eigene temporäre SQLite-Datei je Test, nie die echte Datenbank."""

import copy
import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from timbertalk_cad.features.assistant import providers
from timbertalk_cad.features.usage import sending
from timbertalk_cad.main import app
from timbertalk_cad.settings import find_freecadcmd

CARPORT_YAML = Path(__file__).resolve().parent / "seeds" / "carport.yaml"


# --- Tests mit FreeCAD ----------------------------------------------------------


def freecad_skip_reason() -> str | None:
    """Grund zum Überspringen der FreeCAD-Tests oder None, wenn freecadcmd gefunden wird."""
    if find_freecadcmd() is not None:
        return None
    return (
        "FreeCAD nicht gefunden: TIMBERTALK_FREECADCMD setzen oder freecadcmd auf den PATH legen "
        "(siehe README, Abschnitt „FreeCAD“)."
    )


def pytest_collection_modifyitems(config, items):
    """Tests mit @pytest.mark.freecad werden übersprungen, wenn freecadcmd fehlt."""
    reason = freecad_skip_reason()
    if reason is None:
        return
    for item in items:
        if "freecad" in item.keywords:
            item.add_marker(pytest.mark.skip(reason=reason))


# --- KI: nie eine echte -----------------------------------------------------------

USAGE_NAMES = ("TIMBERTALK_USAGE_URL", "TIMBERTALK_USAGE_TOKEN")
KEY_NAMES = {entry["key_env"] for entry in providers.load_models() if entry["key_env"]}


@pytest.fixture(autouse=True)
def no_real_ai(monkeypatch):
    """Alle Schlüssel leer: Ein echter Schlüssel in backend/.env zählt in Tests nicht.

    Dasselbe gilt für den Uni-Server. Am Ende läuft keine Übertragung weiter.
    """
    for name in (*KEY_NAMES, *USAGE_NAMES):
        monkeypatch.setenv(name, "")
    yield
    sending.stop(10)
    assert not [thread for thread in threading.enumerate() if thread.name == "verbrauch"]


def answer_text(teile=(), nachricht="Wie tief soll das Dach werden?", titel="Terrassendach") -> str:
    return json.dumps({"titel": titel, "nachricht": nachricht, "teile": list(teile)}, ensure_ascii=False)


def anthropic_reply(text, stop_reason="end_turn", sent=100, received=50) -> dict:
    return {
        "id": "msg_1", "type": "message", "role": "assistant", "model": "test", "stop_sequence": None,
        "content": [{"type": "thinking", "thinking": "", "signature": "x"}, {"type": "text", "text": text}],
        "stop_reason": stop_reason, "usage": {"input_tokens": sent, "output_tokens": received},
    }


def openai_reply(text, finish_reason="stop", sent=100, received=50, refusal=None) -> dict:
    return {
        "id": "c1", "object": "chat.completion", "created": 1, "model": "test",
        "choices": [{"index": 0, "finish_reason": finish_reason, "logprobs": None,
                     "message": {"role": "assistant", "content": text, "refusal": refusal}}],
        "usage": {"prompt_tokens": sent, "completion_tokens": received, "total_tokens": sent + received},
    }


class FakeAi:
    """Lokaler Testserver für beide Schnittstellen. `replies` nacheinander: Text, dict oder HTTP-Status."""

    def __init__(self):
        self.replies, self.requests = [], []
        self.drip_seconds = 0  # so lange nur Leerzeilen schicken, wie DeepSeek beim Warten
        self.before_reply = None
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                fake.requests.append({"path": self.path, "headers": {name.lower(): value for name, value in self.headers.items()}, "body": body})
                if fake.before_reply:
                    fake.before_reply()
                reply = fake.replies.pop(0)
                if isinstance(reply, str):
                    reply = (anthropic_reply if self.path.endswith("/messages") else openai_reply)(reply)
                status = reply if isinstance(reply, int) else 200
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                try:
                    end = time.monotonic() + fake.drip_seconds
                    while time.monotonic() < end:
                        self.wfile.write(b"\n")
                        self.wfile.flush()
                        time.sleep(0.05)
                    self.wfile.write(json.dumps({"error": {"message": "abgelehnt"}} if status != 200 else reply).encode())
                except OSError:
                    pass  # Der Client hat aufgelegt.

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()


TEST_KEY = "test-schluessel-geheim"


@pytest.fixture
def fake_ai(tmp_path, monkeypatch) -> FakeAi:
    """Drei Test-KIs („claude“, „mini“, „strikt“) am lokalen Server und eine ohne Schlüssel („zu“)."""
    fake = FakeAi()
    common = {"provider": "openai", "base_url": fake.url + "/v1", "model": "m-1"}
    entries = [
        {"id": "claude", "label": "Test Claude", "provider": "anthropic", "model": "c-1", "key_env": "TT_TEST_KEY"},
        {**common, "id": "mini", "label": "Test Mini", "key_env": "TT_TEST_KEY", "json_format": "json_object", "limit_param": "max_tokens"},
        {**common, "id": "strikt", "label": "Test Strikt", "key_env": None, "json_format": "json_schema", "limit_param": "max_completion_tokens"},
        {**common, "id": "zu", "label": "Test Zu", "key_env": "TT_TEST_FEHLT", "json_format": "json_object", "limit_param": "max_tokens"},
    ]
    models = tmp_path / "ki_modelle.yaml"
    models.write_text(yaml.safe_dump(entries, allow_unicode=True), encoding="utf-8")
    monkeypatch.setattr(providers, "MODELS_FILE", models)
    monkeypatch.setattr(providers, "ANTHROPIC_URL", fake.url)
    monkeypatch.setenv("TT_TEST_KEY", TEST_KEY)
    yield fake
    fake.server.shutdown()
    fake.server.server_close()


class UsageServer:
    """Lokaler Uni-Server, prüft den Vertrag streng (docs/schnittstelle-server.md).

    `replies` nacheinander: HTTP-Status, (Status, Kopfzeilen) oder Funktion Meldungen → Antwort.
    Ohne Eintrag gilt der Vertrag. `counted`: angenommene Meldungen nach Nummer.
    """

    FIELDS = {"meldung_id", "projekt", "modul", "ki", "token_gesendet", "token_erhalten", "tag"}

    def __init__(self, token: str, port: int = 0):
        self.token, self.replies, self.requests, self.counted = token, [], [], {}
        self.before_reply = None
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                raw = self.rfile.read(int(self.headers["Content-Length"]))
                fake.requests.append({"path": self.path, "raw": raw, "headers": dict(self.headers.items())})
                if fake.before_reply:
                    fake.before_reply()
                reply = fake.replies.pop(0) if fake.replies else fake.check
                status, headers, payload = 200, {}, {"errors": []}
                if callable(reply):
                    status, payload = fake.answer(self.path, self.headers, raw, reply)
                else:
                    status, headers = reply if isinstance(reply, tuple) else (reply, {})
                body = json.dumps(payload).encode()
                self.send_response(status)
                for name, value in {"Content-Length": str(len(body)), **headers}.items():
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        self.port = self.server.server_port
        self.url = f"http://127.0.0.1:{self.port}"
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()

    def answer(self, path, headers, raw, reply):
        if headers.get("Authorization") != f"Bearer {self.token}":
            return 401, {"errors": [{"code": "zugang_ungueltig", "meldung": ""}]}
        body = json.loads(raw)
        if path != "/api/reports" or set(body) != {"version", "meldungen"} or body["version"] != 1:
            return 400, {"errors": [{"code": "inhalt_ungueltig", "meldung": ""}]}
        if len(body["meldungen"]) > 500 or len(raw) > 256 * 1024:
            return 413, {"errors": [{"code": "zu_gross", "meldung": ""}]}
        return 200, reply(body["meldungen"])

    def check(self, reports) -> dict:
        result = {"angenommen": [], "bekannt": [], "abgelehnt": []}
        for report in reports:
            valid = (
                set(report) == self.FIELDS and report["modul"] in ("app", "cad")
                and re.fullmatch(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", report["meldung_id"])
                and (report["projekt"] is None or re.fullmatch(r"[0-9A-HJKMNP-TV-Z]{8}", report["projekt"]))
                and re.fullmatch(r"[a-zA-Z0-9._:/-]{1,80}", report["ki"])
                and all(type(report[key]) is int and 0 <= report[key] <= 100_000_000 for key in ("token_gesendet", "token_erhalten"))
                and re.fullmatch(r"\d{4}-\d\d-\d\d", report["tag"])
            )
            if not valid:
                result["abgelehnt"].append({"meldung_id": report.get("meldung_id"), "code": "feld_ungueltig"})
            elif report["meldung_id"] in self.counted:
                result["bekannt"].append(report["meldung_id"])
            else:
                self.counted[report["meldung_id"]] = report
                result["angenommen"].append(report["meldung_id"])
        return result

    def reports(self, index: int = -1) -> list[dict]:
        return json.loads(self.requests[index]["raw"])["meldungen"]

    def close(self):
        self.server.shutdown()
        self.server.server_close()


USAGE_TOKEN = "zugang-geheim-4711"


@pytest.fixture
def usage_server(monkeypatch) -> UsageServer:
    """Uni-Server auf diesem Rechner, in den Einstellungen eingetragen."""
    fake = UsageServer(USAGE_TOKEN)
    monkeypatch.setenv("TIMBERTALK_USAGE_URL", fake.url)
    monkeypatch.setenv("TIMBERTALK_USAGE_TOKEN", USAGE_TOKEN)
    yield fake
    sending.stop(10)
    fake.close()


# --- Datenbank und App -----------------------------------------------------------


@pytest.fixture
def db_file(tmp_path, monkeypatch) -> Path:
    """Leere SQLite-Datei; TIMBERTALK_DB_PATH zeigt darauf."""
    path = tmp_path / "test.db"
    path.touch()
    monkeypatch.setenv("TIMBERTALK_DB_PATH", str(path))
    return path


@pytest.fixture
def client(db_file) -> TestClient:
    """App mit Start-Ablauf: Migrationen laufen, carport.yaml ist geladen."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def carport() -> dict:
    """Frische Kopie des Carport-Baums als dict (darf im Test verändert werden)."""
    return copy.deepcopy(_carport_cache())


_cache: dict = {}


def _carport_cache() -> dict:
    if "carport" not in _cache:
        _cache["carport"] = yaml.safe_load(CARPORT_YAML.read_text(encoding="utf-8"))
    return _cache["carport"]


# Antworten der beiden Demo-Fälle (docs/schnittstellen/beispiele/job_*.json).
COMMON_ANSWERS = {
    "intended_use": "vehicle_parking",
    "inner_depth": 5000,
    "inner_clear_height": 2500,
    "width_limit_status": "unlimited",
    "depth_limit_status": "unlimited",
    "height_limit_status": "unlimited",
    "roof_form": "mono_pitch",
    "roof_fall_direction": "front",
    "post_section_width": 140,
    "post_section_depth": 140,
    "beam_section_width": 140,
    "beam_section_height": 220,
    "roof_overhang": 250,
}
DEMO_ONE = {**COMMON_ANSWERS, "parking_spaces": 1, "inner_width": 3200, "roof_pitch": 5}
DEMO_TWO = {**COMMON_ANSWERS, "parking_spaces": 2, "inner_width": 6200, "roof_pitch": 25}


# --- Freies Modell ----------------------------------------------------------------


def make_part(name, start, end, section=(100, 100), kind="Balken", material="KVH Fichte", roll=0) -> dict:
    """Ein Bauteil im Format der KI-Antwort und von job.json."""
    return {
        "name": name, "bauteil": kind, "material": material, "breite_mm": section[0], "hoehe_mm": section[1],
        "start": dict(zip("xyz", start)), "ende": dict(zip("xyz", end)), "drehung_grad": roll,
    }


def terrace_parts() -> list[dict]:
    """Terrassendach wie in den Zielbildern: 16 Bauteile, schräge Sparren, zwei Kopfbänder."""
    parts = []
    for number, x in enumerate((60, 2000, 3940), start=1):
        parts.append(make_part(f"Pfosten vorne {number}", (x, 60, 0), (x, 60, 2200), (120, 120), "Pfosten"))
        parts.append(make_part(f"Pfosten hinten {number}", (x, 2940, 0), (x, 2940, 2700), (120, 120), "Pfosten"))
    parts.append(make_part("Pfette vorne", (0, 60, 2300), (4000, 60, 2300), (120, 200), "Pfette"))
    parts.append(make_part("Pfette hinten", (0, 2940, 2800), (4000, 2940, 2800), (120, 200), "Pfette"))
    for number in range(6):
        x = 40 + 784 * number
        parts.append(make_part(f"Sparren {number + 1}", (x, -300, 2419), (x, 3300, 3044), (80, 160), "Sparren"))
    parts.append(make_part("Kopfband links", (120, 60, 1720), (600, 60, 2200), (80, 100), "Kopfband"))
    parts.append(make_part("Kopfband rechts", (3880, 60, 1720), (3400, 60, 2200), (80, 100), "Kopfband"))
    return parts
