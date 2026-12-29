"""Automatische Korrektur: welche Punkte offen sind und ob eine Runde ansteht.

Nur Entscheidungen, ohne Datenbank, KI und FreeCAD. Gebaut, gefragt und gespeichert wird in service.py.
"""

from timbertalk_cad.features.assistant.models import CadAiMessage

MAX_ROUNDS = 2
MAX_POINTS = 20
# Nur diese Baufehler liegen an den Bauteilen. Bei Zeitlimit oder fehlendem FreeCAD hilft keine KI.
MODEL_ERRORS = ("build_failed", "bom_mismatch")

RULES = """Regeln für diese Korrektur:
- Behebe nur die genannten Punkte. Der Wunsch des Nutzers gilt weiter.
- Entferne keine Bauteile, die der Nutzer wollte. Lass alle übrigen Teile unverändert.
- Ist ein Punkt gewollt oder nicht zu beheben, lass `teile` leer und erkläre es kurz in `nachricht`."""


def _key(finding: dict) -> tuple:
    """Woran ein Befund wiedererkannt wird. Der Text zählt nicht, dort stehen Maße."""
    return finding["pruefung"], *sorted(finding["teile"])


def new_points(result: dict, earlier: dict | None) -> list[str]:
    """Befunde eines gelungenen Baus, die es in der Vergleichsfassung noch nicht gab. Ohne Vergleichsfassung alle."""
    old, unchecked = set(), set()
    if earlier:
        old = {_key(finding) for finding in earlier["befunde"]}
        # Dort nicht prüfbar: Dann ist nicht bekannt, ob ein Befund neu ist.
        unchecked = {check["id"] for check in earlier["checks"] if not check["ok"]} - {key[0] for key in old}
    return [finding["meldung"] for finding in result["befunde"]
            if _key(finding) not in old and finding["pruefung"] not in unchecked]


def error_points(result: dict) -> list[str] | None:
    """Offene Punkte eines gescheiterten Baus. None = nichts, was die KI beheben kann."""
    return [error["meldung"] for error in result["errors"] if error["code"] in MODEL_ERRORS] or None


def _badness(build: dict) -> tuple[bool, int]:
    """Zum Vergleichen zweier Fassungen: Eine, die sich nicht bauen lässt, ist immer schlechter."""
    return not build["ok"], len(build["offen"])


def pending(answer: CadAiMessage | None, build: dict | None, build_before: dict | None) -> dict | None:
    """Was nach der letzten Antwort zu tun ist, als `correction` für die Oberfläche. None = nichts.

    `build` ist der Bau dieser Antwort, `build_before` der Bau der Fassung davor.
    """
    if answer is None or not answer.parts_json or not answer.model_id or not (build or {}).get("offen"):
        return None
    done = answer.correction
    worse = done > 0 and (build_before or {}).get("offen") is not None and _badness(build) > _badness(build_before)
    if done >= MAX_ROUNDS and not worse:
        return None
    return {"round": done if worse else done + 1, "max": MAX_ROUNDS, "points": build["offen"], "take_back": worse}


def question_text(todo: dict) -> str:
    """So steht die Prüfung im Gespräch, und so bekommt sie die KI."""
    points = todo["points"][:MAX_POINTS]
    if len(todo["points"]) > MAX_POINTS:
        points.append(f"und {len(todo['points']) - MAX_POINTS} weitere")
    title = "Automatische Prüfung nach Korrektur" if todo["take_back"] else "Automatische Prüfung, Korrektur"
    return f"{title} {todo['round']} von {todo['max']}:\n" + "\n".join(f"- {point}" for point in points)


def same_parts(old: list[dict], new: list[dict]) -> bool:
    """Dieselben Bauteile, egal in welcher Reihenfolge?"""
    return {part["name"]: part for part in old} == {part["name"]: part for part in new}
