"""Eine Anfrage an die KI mit höchstens zwei Korrekturen."""

import logging
import time
from pathlib import Path

from timbertalk_cad.features.assistant import providers
from timbertalk_cad.features.assistant.answer import parse_answer
from timbertalk_cad.features.assistant.providers import AiError

logger = logging.getLogger(__name__)

SYSTEM_FILE = Path(__file__).resolve().parent / "systemtext.md"
MAX_ATTEMPTS = 3
TOTAL_SECONDS = 240
MIN_SECONDS = 20  # für einen weiteren Versuch
MAX_PROBLEMS = 20


def _correction(text: str, problems: list[str]) -> list[dict]:
    """Verworfene Antwort und ihre Verstöße als weitere Nachrichten."""
    shown = problems[:MAX_PROBLEMS]
    if len(problems) > MAX_PROBLEMS:
        shown.append(f"und {len(problems) - MAX_PROBLEMS} weitere Fehler")
    lines = "\n".join(f"- {problem}" for problem in shown)
    return [
        {"role": "assistant", "content": text},
        {"role": "user", "content": f"Die Antwort ist ungültig:\n{lines}\n\nBitte schicken Sie die vollständige, korrigierte Antwort als JSON."},
    ]


def ask(entry: dict, messages: list[dict], clock=time.monotonic) -> tuple[dict, int, int]:
    """Fragt die KI, bis die Antwort gültig ist. Ergebnis: (Antwort, gesendete, erhaltene Token)."""
    system = SYSTEM_FILE.read_text(encoding="utf-8")
    deadline = clock() + TOTAL_SECONDS
    sent = received = 0
    conversation = messages
    try:
        for attempt in range(MAX_ATTEMPTS):
            rest = deadline - clock()
            if attempt and rest < MIN_SECONDS:
                break
            reply = providers.call_model(entry, system, conversation, rest)
            sent += reply["input_tokens"]
            received += reply["output_tokens"]
            if reply["outcome"] == providers.REFUSED:
                raise AiError(422, "ai_refused", "Die KI hat die Anfrage abgelehnt. Bitte formulieren Sie sie anders.")
            if reply["outcome"] == providers.TOO_LONG:
                raise AiError(422, "ai_too_long", "Das Modell ist zu groß für eine Antwort. Bitte beschreiben Sie es in Teilen.")
            if reply["outcome"] == providers.OK and reply["text"].strip():
                answer, problems = parse_answer(reply["text"])
                if answer is not None:
                    return answer, sent, received
                conversation = messages + _correction(reply["text"], problems)
            else:  # leer oder vom Anbieter verworfen: unverändert erneut fragen
                conversation = messages
        raise AiError(422, "ai_answer_invalid", "Die KI hat keine brauchbare Bauteilliste geliefert. Bitte erneut versuchen, genauer beschreiben oder eine andere KI wählen.")
    except AiError as error:
        logger.warning("KI %s: Anfrage gescheitert (%s), %d Token gesendet, %d erhalten",
                       entry["id"], error.code, sent, received)
        raise
