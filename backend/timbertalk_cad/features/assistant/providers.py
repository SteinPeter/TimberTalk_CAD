"""Auswahl der KIs und Aufruf der Anbieter.

Adressen und Modelle kommen nur aus ki_modelle.yaml, Schlüssel nur aus Umgebung oder .env.
Ins Protokoll kommen Fehlerart und Status, nie Schlüssel oder Nachrichtentext.
"""

import asyncio
import logging
from pathlib import Path

import anthropic
import openai
import yaml

from timbertalk_cad.features.assistant.answer import SCHEMA
from timbertalk_cad.settings import read_key

logger = logging.getLogger(__name__)
# Auf Stufe DEBUG schrieben die Pakete den Nachrichtentext ins Protokoll (auch über ANTHROPIC_LOG
# und OPENAI_LOG).
for name in ("anthropic", "openai"):
    logging.getLogger(name).setLevel(logging.INFO)

MODELS_FILE = Path(__file__).resolve().parent / "ki_modelle.yaml"
# Fest gesetzt, damit keine Umgebungsvariable die Adresse ändert. Tests ersetzen den Wert.
ANTHROPIC_URL = "https://api.anthropic.com"
MAX_OUTPUT_TOKENS = 32000

OK, REFUSED, TOO_LONG, INVALID = "ok", "refused", "too_long", "invalid"
ANTHROPIC_OUTCOMES = {
    "end_turn": OK, "refusal": REFUSED, "max_tokens": TOO_LONG, "model_context_window_exceeded": TOO_LONG,
}
OPENAI_OUTCOMES = {"stop": OK, "content_filter": REFUSED, "length": TOO_LONG}


class AiError(Exception):
    """Gescheiterte Anfrage: HTTP-Status, Code und Meldung für die Antwort der API."""

    def __init__(self, status: int, code: str, meldung: str):
        super().__init__(code)
        self.status, self.code, self.meldung = status, code, meldung


def load_models() -> list[dict]:
    return yaml.safe_load(MODELS_FILE.read_text(encoding="utf-8"))


def is_available(entry: dict) -> bool:
    return entry["key_env"] is None or bool(read_key(entry["key_env"]))


def find_model(model_id: str) -> dict:
    """Eintrag zur ID. AiError, wenn es die KI nicht gibt oder ihr Schlüssel fehlt."""
    entry = next((entry for entry in load_models() if entry["id"] == model_id), None)
    if entry is None:
        raise AiError(422, "ai_unknown_model", "Diese KI gibt es nicht. Bitte wählen Sie eine andere aus.")
    if not is_available(entry):
        raise AiError(409, "ai_key_missing",
                      f"Für {entry['label']} ist kein Schlüssel hinterlegt (backend/.env, {entry['key_env']}).")
    return entry


def _reply(text, outcome, input_tokens, output_tokens) -> dict:
    # Halbe Unicode-Paare ließen sich weder speichern noch zurückschicken.
    clean = (text or "").encode("utf-8", errors="replace").decode("utf-8")
    return {"text": clean, "outcome": outcome, "input_tokens": input_tokens or 0, "output_tokens": output_tokens or 0}


async def _call_anthropic(entry, key, system, messages, seconds, schema) -> dict:
    async with anthropic.AsyncAnthropic(api_key=key, base_url=ANTHROPIC_URL, timeout=seconds, max_retries=0) as client:
        response = await client.messages.create(
            model=entry["model"], max_tokens=MAX_OUTPUT_TOKENS, system=system, messages=messages,
            output_config={"format": {"type": "json_schema", "schema": schema}},
        )
    # Die Antwort beginnt oft mit einem thinking-Block, deshalb nicht content[0].
    text = "".join(block.text for block in response.content if block.type == "text")
    return _reply(text, ANTHROPIC_OUTCOMES.get(response.stop_reason, INVALID),
                  response.usage.input_tokens, response.usage.output_tokens)


async def _call_openai(entry, key, system, messages, seconds, schema) -> dict:
    response_format = {"type": entry["json_format"]}
    if entry["json_format"] == "json_schema":
        response_format["json_schema"] = {"name": "antwort", "strict": True, "schema": schema}
    async with openai.AsyncOpenAI(
        api_key=key or "ohne", base_url=entry["base_url"], timeout=seconds, max_retries=0
    ) as client:
        # Das Paket liest OPENAI_ORG_ID und OPENAI_PROJECT_ID; fremde Anbieter gehen sie nichts an.
        client.organization = client.project = None
        response = await client.chat.completions.create(
            model=entry["model"], messages=[{"role": "system", "content": system}, *messages],
            response_format=response_format, **{entry["limit_param"]: MAX_OUTPUT_TOKENS},
        )
    usage = response.usage
    tokens = (usage.prompt_tokens, usage.completion_tokens) if usage else (0, 0)
    if not response.choices:
        return _reply("", INVALID, *tokens)
    choice = response.choices[0]
    outcome = REFUSED if choice.message.refusal else OPENAI_OUTCOMES.get(choice.finish_reason, INVALID)
    return _reply(choice.message.content, outcome, *tokens)


CALLS = {"anthropic": _call_anthropic, "openai": _call_openai}


def _status_error(status: int) -> AiError:
    if status in (401, 403):
        return AiError(502, "ai_key_rejected", "Der Anbieter hat den Schlüssel abgelehnt. Bitte den Schlüssel in backend/.env prüfen.")
    if status in (402, 429):  # 402: So meldet DeepSeek ein leeres Guthaben.
        return AiError(503, "ai_limit", "Das Limit oder Guthaben beim Anbieter ist erschöpft. Bitte später erneut versuchen oder eine andere KI wählen.")
    if status >= 500:
        return AiError(502, "ai_unavailable", "Der Anbieter ist gerade nicht erreichbar. Bitte später erneut versuchen.")
    return AiError(502, "ai_request_rejected",
                   "Der Anbieter hat die Anfrage abgelehnt. Bitte Name und Einstellungen der KI in ki_modelle.yaml prüfen.")


def call_model(entry: dict, system: str, messages: list[dict], seconds: float, schema: dict = SCHEMA) -> dict:
    """Fragt eine KI einmal. Ergebnis: text, outcome, input_tokens, output_tokens. Sonst AiError.

    `seconds` gilt für den ganzen Aufruf. Der timeout der Pakete gilt nur je Leseschritt: Schickt
    ein Anbieter beim Warten Leerzeilen (DeepSeek), liefe er nie ab. Deshalb asyncio.wait_for.
    """
    key = read_key(entry["key_env"]) if entry["key_env"] else ""
    status = None
    if not (key.isascii() and key.isprintable()):  # lässt sich nicht als HTTP-Kopf senden
        logger.warning("KI %s: Der Schlüssel enthält ungültige Zeichen", entry["id"])
        raise _status_error(401)
    try:
        return asyncio.run(asyncio.wait_for(CALLS[entry["provider"]](entry, key, system, messages, seconds, schema), seconds))
    except (TimeoutError, anthropic.APITimeoutError, openai.APITimeoutError) as exc:
        kind = type(exc).__name__
        error = AiError(504, "ai_timeout", "Die KI hat nicht rechtzeitig geantwortet. Bitte erneut versuchen oder das Modell in Teilen beschreiben.")
    except (anthropic.APIStatusError, openai.APIStatusError) as exc:
        kind, status = type(exc).__name__, exc.status_code
        error = _status_error(status)
    except (anthropic.APIError, openai.APIError, AttributeError, TypeError, ValueError) as exc:
        # Keine Verbindung oder eine Antwort, die gar nicht die Form des Anbieters hat.
        kind = type(exc).__name__
        error = _status_error(503)
    logger.warning("KI %s: %s (%s, Status %s)", entry["id"], error.code, kind, status)
    raise error
