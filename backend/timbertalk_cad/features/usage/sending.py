"""Offene Meldungen an den Uni-Server übertragen. Vertrag: docs/schnittstelle-server.md.

Höchstens ein Hintergrund-Thread. Er überträgt alles Offene und endet dann. Niemand wartet auf ihn.
Der Zugang steht nie in Protokoll, Antworten oder Datenbank.
"""

import asyncio
import logging
import re
import threading
from datetime import UTC, datetime
from urllib.parse import urlsplit

import httpx2
from sqlalchemy import update
from sqlmodel import Session, col, select

from timbertalk_cad.db import db_exists, get_engine
from timbertalk_cad.features.usage.models import STATUS_OPEN, STATUS_REJECTED, STATUS_SENT, CadAiUsage
from timbertalk_cad.settings import get_settings, read_key

logger = logging.getLogger(__name__)

TOKEN_NAME = "TIMBERTALK_USAGE_TOKEN"
LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")
MAX_REPORTS = 500
REQUEST_SECONDS = 15
WAIT_SECONDS = (60, 5 * 60, 15 * 60, 60 * 60)  # nach vorübergehenden Fehlern, dann je 60 Minuten

UNREACHABLE = "Der Server ist gerade nicht erreichbar, es wird automatisch erneut versucht."
BUSY = "Der Server nimmt gerade nichts an, es wird automatisch erneut versucht."
TOKEN_REJECTED = "Der Zugang wurde abgelehnt."
NOT_UNDERSTOOD = "Der Server versteht die Meldung nicht. Bitte Adresse prüfen."


# --- Einstellungen ----------------------------------------------------------------


def server_url(address: str) -> str | None:
    """Adresse für die Meldungen oder None, wenn sie ungültig ist.

    http:// nur auf dem eigenen Rechner: Der Zugang ginge sonst unverschlüsselt durchs Netz.
    """
    try:
        parts = urlsplit(address)
        host, port = parts.hostname or "", parts.port
    except ValueError:
        return None
    if parts.username is not None or parts.path not in ("", "/") or parts.query or parts.fragment:
        return None
    if not (re.fullmatch(r"[a-z0-9.-]+", host) or host == "::1"):
        return None
    if parts.scheme != "https" and not (parts.scheme == "http" and host in LOCAL_HOSTS):
        return None
    # Aus den geprüften Teilen neu zusammensetzen, damit genau diese Adresse benutzt wird.
    return f"{parts.scheme}://{f'[{host}]' if ':' in host else host}{f':{port}' if port else ''}/api/reports"


def read_config() -> tuple[str, str, str]:
    """(Adresse, Zugang, Hinweis). Ist nichts oder etwas Falsches eingetragen, sind Adresse und Zugang leer."""
    address, token = get_settings().usage_url.strip(), read_key(TOKEN_NAME)
    if not address and not token:
        return "", "", ""
    if not address or not token:
        missing = "die Adresse (TIMBERTALK_USAGE_URL)" if not address else f"der Zugang ({TOKEN_NAME})"
        return "", "", f"In backend/.env fehlt {missing}."
    url = server_url(address)
    if url is None:
        return "", "", "Die Adresse in TIMBERTALK_USAGE_URL ist ungültig. Sie muss mit https:// beginnen und darf keinen Pfad enthalten."
    if not re.fullmatch(r"[!-~]+", token):  # lässt sich nicht als HTTP-Kopf senden
        return "", "", f"Der Zugang in {TOKEN_NAME} enthält ungültige Zeichen."
    return url, token, ""


# --- Ein Paket --------------------------------------------------------------------


def build_report(rows: list[CadAiUsage]) -> dict:
    """Inhalt einer Anfrage. Auch die Vorschau auf der Seite kommt von hier."""
    return {
        "version": 1,
        "meldungen": [
            {
                "meldung_id": row.report_id, "projekt": row.project_code, "modul": "cad", "ki": row.model,
                "token_gesendet": row.input_tokens, "token_erhalten": row.output_tokens, "tag": row.day,
            }
            for row in rows
        ],
    }


def open_rows(session: Session, limit: int) -> list[CadAiUsage]:
    """Offene Meldungen, älteste zuerst."""
    return list(session.exec(
        select(CadAiUsage).where(CadAiUsage.status == STATUS_OPEN).order_by(col(CadAiUsage.id)).limit(limit)
    ))


async def _post(url: str, token: str, report: dict) -> httpx2.Response:
    # Der timeout des Pakets gilt nur je Leseschritt, deshalb zusätzlich ein Limit für alles.
    # Einem Proxy aus der Umgebung nur https anvertrauen: Bei http läse er den Zugang mit.
    async with httpx2.AsyncClient(
        timeout=REQUEST_SECONDS, follow_redirects=False, trust_env=url.startswith("https:")
    ) as client:
        request = client.post(url, json=report, headers={"Authorization": f"Bearer {token}"})
        return await asyncio.wait_for(request, REQUEST_SECONDS)


def _mark(report_ids: list[str], **values) -> None:
    with Session(get_engine()) as session:
        session.exec(update(CadAiUsage).where(
            col(CadAiUsage.report_id).in_(report_ids), CadAiUsage.status == STATUS_OPEN).values(**values))
        session.commit()


def _save_result(response: httpx2.Response, sent_ids: set[str]) -> bool:
    """Antwort 200 auswerten. False, wenn sie keine einzige Meldung aus diesem Paket nennt."""
    try:
        data = response.json()
        done = {value for key in ("angenommen", "bekannt") for value in data[key] if isinstance(value, str)} & sent_ids
        rejected = {item["meldung_id"]: re.sub(r"[^\w-]", "", str(item["code"]))[:40] for item in data["abgelehnt"]
                    if isinstance(item["meldung_id"], str) and item["meldung_id"] in sent_ids - done}
    except (ValueError, KeyError, TypeError):
        return False
    if done:
        _mark(list(done), status=STATUS_SENT, sent_at=datetime.now(UTC))
    for code in set(rejected.values()):
        _mark([key for key, value in rejected.items() if value == code], status=STATUS_REJECTED, reject_code=code)
    return bool(done or rejected)


def _retry_after(response: httpx2.Response) -> int | None:
    value = response.headers.get("Retry-After", "").strip()
    return min(max(int(value), 1), 60 * 60) if re.fullmatch(r"[0-9]{1,9}", value) else None


NOTHING, SENT, SMALLER, RETRY, HALT = "nothing", "sent", "smaller", "retry", "halt"


def send_packet(limit: int) -> tuple[str, str, int | None]:
    """Ein Paket übertragen. Ergebnis: (Ausgang, Meldung für die Seite, Zahl).

    Zahl: bei RETRY die Wartezeit laut Server, bei SMALLER die nächste Paketgröße, sonst None.
    """
    url, token, _ = read_config()
    if not url:
        return NOTHING, "", None
    with Session(get_engine()) as session:
        rows = open_rows(session, limit)
        report, ids = build_report(rows), [row.report_id for row in rows]
    # Ab hier ist keine Transaktion offen: Andere dürfen schreiben, während der Server antwortet.
    if not ids:
        return NOTHING, "", None
    try:
        response = asyncio.run(_post(url, token, report))
    except (httpx2.HTTPError, httpx2.InvalidURL, TimeoutError, OSError) as error:
        logger.warning("Verbrauch nicht übertragen (%s)", type(error).__name__)
        return RETRY, UNREACHABLE, None
    status = response.status_code
    if status == 200 and _save_result(response, set(ids)):
        return SENT, "", None
    logger.warning("Verbrauch nicht übertragen (Status %d, %d Meldungen)", status, len(ids))
    if status == 413:
        if len(ids) == 1:
            _mark(ids, status=STATUS_REJECTED, reject_code="zu_gross")
            return SENT, "", None
        return SMALLER, "", len(ids) // 2
    if status == 429:
        return RETRY, BUSY, _retry_after(response)
    if status == 401:
        return HALT, TOKEN_REJECTED, None
    if 300 <= status < 500:
        return HALT, NOT_UNDERSTOOD, None
    return RETRY, UNREACHABLE, None


# --- Hintergrund-Thread -----------------------------------------------------------

_lock = threading.Lock()
# run: laufende Übertragung oder None. halted: angehalten bis zum Neustart oder Knopf.
_state: dict = {"run": None, "halted": False, "message": ""}


def _pause(run: dict, seconds: float) -> None:
    """Warten, bis die Zeit um ist oder der Knopf gedrückt wird. Tests ersetzen die Funktion."""
    run["wake"].wait(seconds)


def _work(run: dict) -> None:
    limit, tries = MAX_REPORTS, 0
    while True:
        with _lock:
            run["again"], run["waiting"] = False, False
        try:
            outcome, message, number = send_packet(limit)
        except Exception as error:  # zum Beispiel eine gesperrte Datenbank
            logger.error("Übertragung des Verbrauchs gescheitert (%s)", type(error).__name__)
            outcome, message, number = RETRY, "Die Übertragung ist gescheitert, es wird automatisch erneut versucht.", None
        with _lock:
            if run["stopped"]:
                return
            _state["message"] = message
            # Kam während der letzten Abfrage ein Auslöser, noch einmal nachsehen.
            if outcome == HALT or (outcome == NOTHING and not run["again"]):
                _state.update(run=None, halted=outcome == HALT)
                return
            if outcome == RETRY:
                run["waiting"] = True
                run["wake"].clear()
        if outcome == SMALLER:
            limit = number
        elif outcome == SENT:
            tries = 0
        elif outcome == RETRY:
            _pause(run, number or WAIT_SECONDS[min(tries, len(WAIT_SECONDS) - 1)])
            tries += 1


def start(resume: bool = False) -> bool:
    """Übertragung anstoßen, ohne zu warten. False, wenn nichts eingerichtet ist.

    `resume` (Knopf, Start der App) hebt ein Anhalten auf und beendet eine Wartezeit.
    """
    if not read_config()[0] or not db_exists():
        return False
    with _lock:
        if _state["halted"] and not resume:
            return True
        _state["halted"] = False
        run = _state["run"]
        if run is not None:
            run["again"] = True
            if resume:
                run["wake"].set()
            return True
        run = {"wake": threading.Event(), "again": False, "waiting": False, "stopped": False}
        run["thread"] = threading.Thread(target=_work, args=(run,), name="verbrauch", daemon=True)
        _state.update(run=run, message="")
        run["thread"].start()
    return True


def start_at_startup() -> None:
    """Beim Start der App: Offenes vom letzten Mal übertragen."""
    start(resume=True)


def stop(seconds: float = 2) -> None:
    """Beim Beenden der App: Übertragung anhalten. Offenes bleibt in der Datenbank."""
    with _lock:
        run = _state["run"]
        _state.update(run=None, halted=False, message="")
        if run is None:
            return
        run["stopped"] = True
        run["wake"].set()
    run["thread"].join(seconds)


def current_state() -> dict:
    """halted, message und active: Es wird gerade übertragen, also lohnt baldiges Nachsehen."""
    with _lock:
        run = _state["run"]
        return {"halted": _state["halted"], "message": _state["message"], "active": run is not None and not run["waiting"]}
