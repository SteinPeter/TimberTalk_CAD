"""Freie Modelle: Gespräch mit der KI speichern, Versionen bauen und lesen."""

import json
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import func, update
from sqlmodel import Session, select

from timbertalk_cad.cad import adapter, run_job
from timbertalk_cad.errors import problem
from timbertalk_cad.features.assistant import asking, correcting, editing, providers
from timbertalk_cad.features.assistant.answer import is_storable
from timbertalk_cad.features.assistant.models import ROLE_ASSISTANT, ROLE_USER, CadAiDesign, CadAiMessage
from timbertalk_cad.features.builds import BUILD_OUTPUTS, build_summary, file_of_build, read_build, store_build
from timbertalk_cad.features.usage import recording
from timbertalk_cad.settings import get_settings

MAX_TEXT = 4000
MAX_HISTORY = 20
VOLUME_KEYS = ("volumen_gesamt_m3",)


def now() -> datetime:
    return datetime.now(UTC)


def models_response() -> list[dict]:
    """Auswahl für die Oberfläche, ohne Schlüssel und Adressen."""
    return [
        {"id": entry["id"], "label": entry["label"], "available": providers.is_available(entry)}
        for entry in providers.load_models()
    ]


def create_design(session: Session) -> CadAiDesign:
    design = CadAiDesign(created_at=now())
    session.add(design)
    session.commit()
    session.refresh(design)
    return design


def adopt_carport(session: Session, design_id: int, parts: list[dict], project_code: str | None) -> int:
    """Neues freies Modell mit den Bauteilen eines Carports als erster Version. Speichert noch nicht endgültig.

    Frage und Antwort als Paar: Ein Verlauf, der mit einer Antwort beginnt, lehnen Anbieter ab.
    """
    timestamp = now()
    name = f"Carport-Entwurf #{design_id}"
    design = CadAiDesign(title=name, source_design_pk=design_id, project_code=project_code, created_at=timestamp)
    session.add(design)
    session.flush()
    add_pair(session, design.id, f"{name} als freies Modell übernehmen.", f"{name} als freies Modell übernommen.",
             parts, timestamp)
    return design.id


def add_pair(session: Session, design_id: int, text: str, reply: str, parts: list[dict], timestamp: datetime,
             correction: int = 0, **answer) -> None:
    """Nutzernachricht und Antwort anlegen. `answer`: model_id und Token, wenn eine KI geantwortet hat."""
    session.add(CadAiMessage(design_pk=design_id, role=ROLE_USER, text=text, correction=correction, created_at=timestamp))
    session.flush()  # erst die Frage, dann die Antwort: Die Nummern geben die Reihenfolge vor.
    session.add(CadAiMessage(
        design_pk=design_id, role=ROLE_ASSISTANT, text=reply,
        parts_json=json.dumps(parts, ensure_ascii=False) if parts else None, correction=correction,
        created_at=timestamp, **answer,
    ))
    session.flush()


def get_design(session: Session, design_id: int) -> CadAiDesign | None:
    return session.get(CadAiDesign, design_id)


def load_messages(session: Session, design_id: int) -> list[CadAiMessage]:
    return list(session.exec(
        select(CadAiMessage).where(CadAiMessage.design_pk == design_id).order_by(CadAiMessage.id)
    ))


def latest_version(messages: list[CadAiMessage]) -> CadAiMessage | None:
    """Neueste Antwort mit Bauteilen."""
    return next((message for message in reversed(messages) if message.parts_json), None)


# --- Bau einer Version ------------------------------------------------------------


def version_directory(version: CadAiMessage) -> Path:
    return get_settings().designs_dir.resolve() / f"ki-{version.design_pk}" / str(version.id)


def version_stamp(version: CadAiMessage) -> str:
    # SQLite gibt Zeiten ohne Zeitzone zurück.
    return version.created_at.replace(tzinfo=None).isoformat()


def load_build(version: CadAiMessage) -> dict | None:
    """Bau der Version oder None.

    Wird die Datenbank neu angelegt, beginnen die Nummern wieder bei 1, der Ordner data/designs
    bleibt aber liegen. Der Zeitstempel verhindert, dass ein fremder alter Bau erscheint.
    """
    result = read_build(version_directory(version), VOLUME_KEYS)
    return result if result and result.get("version_created_at") == version_stamp(version) else None


def comparison_version(messages: list[CadAiMessage], version: CadAiMessage) -> CadAiMessage | None:
    """Letzte Fassung vor dem Wunsch. Korrekturen gehören zum Wunsch davor und zählen nie."""
    wish_id = max(message.id for message in messages
                  if message.role == ROLE_USER and not message.correction and message.id < version.id)
    return latest_version([message for message in messages if message.id < wish_id])


def build_order(version: CadAiMessage) -> dict:
    """Alles für den Bau einer Version. Danach wird die Datenbanksitzung nicht mehr gebraucht."""
    directory = version_directory(version)
    return {"directory": directory, "stamp": version_stamp(version), "job": {
        "job_version": run_job.JOB_VERSION, "design_id": version.design_pk, "parts": json.loads(version.parts_json),
        "outputs": list(BUILD_OUTPUTS), "out_dir": str(directory),
    }}


def run_order(order: dict) -> dict:
    result = adapter.run_job(order["job"], script="run_parts_job.py")
    return {**result, "version_created_at": order["stamp"]}


def open_points(result: dict, earlier_order: dict | None, earlier_build: dict | None) -> list[str] | None:
    """Neue Fehler dieses Baus oder None, wenn sie sich nicht bestimmen lassen.

    Fehlt der Bau der Vergleichsfassung, wird er nachgeholt. Aber nur, wenn es etwas zu vergleichen gibt.
    """
    if not result["ok"]:
        return correcting.error_points(result)
    if not result.get("befunde"):
        return result.get("befunde")
    if earlier_order and not (earlier_build and earlier_build["ok"] and "befunde" in earlier_build):
        earlier_build = run_order(earlier_order)
        if not earlier_build["ok"] or "befunde" not in earlier_build:
            return None  # nicht speichern: Ein vorhandener alter Bau bleibt.
        store_build(earlier_order["directory"], earlier_build)
    return correcting.new_points(result, earlier_build)


def build_design(session: Session, design: CadAiDesign) -> tuple[int, dict]:
    """Baut die neueste Version. Eine fertig gebaute Version wird nicht noch einmal gebaut.

    Alte Bauten ohne `parts` gelten nicht als fertig, sonst ließen sich ihre Bauteile nie auswählen.
    """
    messages = load_messages(session, design.id)
    version = latest_version(messages)
    if version is None:
        return 409, {"errors": [problem(None, "no_parts", "Es gibt noch keine Bauteile. Bitte zuerst beschreiben, was gebaut werden soll.")]}
    directory = version_directory(version)
    existing = load_build(version)
    if existing and existing["ok"] and "parts" in existing and all(file_of_build(directory, existing, art) for art in BUILD_OUTPUTS):
        return 200, {"ok": True, **{key: build_summary(existing)[key] for key in ("files", "kennwerte", "checks")}}
    from_ai = version.model_id is not None  # Nur Antworten einer KI werden korrigiert.
    order = build_order(version)
    earlier = comparison_version(messages, version) if from_ai else None
    earlier_order, earlier_build = (build_order(earlier), load_build(earlier)) if earlier else (None, None)
    # SQLite-Lesetransaktion vor den separaten FreeCAD-Prozessen beenden.
    session.rollback()
    result = run_order(order)
    result["offen"] = open_points(result, earlier_order, earlier_build) if from_ai else None
    return store_build(directory, result)


def current_build(session: Session, design: CadAiDesign) -> tuple[Path, dict] | None:
    """Ordner und Ergebnis der neuesten Version, wenn sie erfolgreich gebaut ist."""
    version = latest_version(load_messages(session, design.id))
    result = load_build(version) if version else None
    return (version_directory(version), result) if result and result["ok"] else None


def bom_response(session: Session, design: CadAiDesign) -> dict | None:
    found = current_build(session, design)
    if found is None:
        return None
    _, result = found
    return {"design_id": design.id, "rows": result["bom"], **{key: result["kennwerte"][key] for key in VOLUME_KEYS}}


def built_file(session: Session, design: CadAiDesign, art: str) -> Path | None:
    found = current_build(session, design)
    return file_of_build(*found, art) if found else None


# --- Gespräch ---------------------------------------------------------------------


def pending_correction(messages: list[CadAiMessage]) -> dict | None:
    """Die anstehende Korrektur oder None. Liest nur gespeicherte Bauten."""
    if not messages or not messages[-1].parts_json:
        return None
    before = latest_version(messages[:-1])
    return correcting.pending(messages[-1], load_build(messages[-1]), load_build(before) if before else None)


def design_response(session: Session, design: CadAiDesign) -> dict:
    """Antwort von POST /ai/designs, GET /ai/designs/{id} und POST …/messages, …/edits, …/corrections."""
    messages = load_messages(session, design.id)
    labels = {entry["id"]: entry["label"] for entry in providers.load_models()}
    version = latest_version(messages)
    build = load_build(version) if version else None
    counts, differences, previous = {}, {}, None
    for message in messages:
        if message.parts_json:
            parts = json.loads(message.parts_json)
            counts[message.id] = len(parts)
            if previous is not None:
                differences[message.id] = editing.compare_parts(previous, parts)
            previous = parts
    return {
        "id": design.id,
        "title": design.title,
        "created_at": design.created_at.isoformat(),
        "source_design_id": design.source_design_pk,
        "project_code": design.project_code,
        "messages": [
            {
                "id": message.id, "role": message.role, "text": message.text,
                "model_id": message.model_id, "model_label": labels.get(message.model_id, message.model_id),
                # Zahl der Bauteile dieser Version, null ohne Bauteile.
                "part_count": counts.get(message.id),
                # Unterschied zur vorigen Version, null bei der ersten und ohne Bauteile.
                "difference": differences.get(message.id),
                # Runde der automatischen Korrektur, 0 = normale Nachricht.
                "correction": message.correction,
            }
            for message in messages
        ],
        "input_tokens": sum(message.input_tokens for message in messages),
        "output_tokens": sum(message.output_tokens for message in messages),
        "build": build_summary(build) if build else None,
        "correction": pending_correction(messages),
    }


def ai_messages(messages: list[CadAiMessage], text: str, part: dict | None = None, with_hints: bool = True) -> list[dict]:
    """Verlauf nur als Text, dazu die neue Nachricht mit aktuellem Stand und offenen Hinweisen."""
    history = [{"role": message.role, "content": message.text} for message in messages[-MAX_HISTORY:]]
    content = text
    if part:
        content += f"\n\nAngeklicktes Bauteil (JSON):\n{json.dumps(part, ensure_ascii=False)}"
    version = latest_version(messages)
    if version:
        content += f"\n\nAktueller Stand der Bauteile (JSON):\n{version.parts_json}"
        build = load_build(version) if with_hints else None
        hints = [check["meldung"] for check in (build or {}).get("checks", []) if not check["ok"]]
        if hints:
            content += "\n\nOffene Hinweise aus dem letzten Bau:\n" + "\n".join(f"- {hint}" for hint in hints)
    return [*history, {"role": ROLE_USER, "content": content}]


def last_message_id(session: Session, design_id: int) -> int | None:
    return session.exec(select(func.max(CadAiMessage.id)).where(CadAiMessage.design_pk == design_id)).one()


def text_problem(text: str) -> dict | None:
    if 1 <= len(text) <= MAX_TEXT and is_storable(text):
        return None
    return problem(None, "text_invalid", f"Bitte geben Sie einen Text mit 1 bis {MAX_TEXT} Zeichen ein.")


def part_unknown(name: str) -> dict:
    return problem(None, "part_unknown", f"Das Bauteil „{name}“ gibt es im aktuellen Modell nicht.")


def wish(text: str, part_name: str | None) -> str:
    """So steht ein Wunsch im Gespräch."""
    return f"Zu {part_name}: {text}" if part_name else text


def find_part(messages: list[CadAiMessage], name: str) -> dict | None:
    """Bauteil der neuesten Version."""
    version = latest_version(messages)
    parts = json.loads(version.parts_json) if version else []
    return next((part for part in parts if part["name"] == name), None)


def edit_design(session: Session, design: CadAiDesign, part_name: str, scope: str, changes: dict, delete: bool) -> tuple[int, dict]:
    """Direkte Änderung ohne KI: neue Version mit 0 Token. Baut nicht."""
    design_id = design.id
    # Neue Transaktion, das UPDATE zuerst: Ab hier warten andere Schreiber, der gelesene Stand bleibt der neueste.
    session.rollback()
    session.exec(update(CadAiDesign).where(CadAiDesign.id == design_id).values(title=CadAiDesign.title))
    messages = load_messages(session, design.id)
    part = find_part(messages, part_name)
    if part is None:
        session.rollback()
        return 422, {"errors": [part_unknown(part_name)]}
    parts, problems = editing.edit_parts(json.loads(latest_version(messages).parts_json), part_name, scope, changes, delete)
    if problems:
        session.rollback()
        return 422, {"errors": [problem(None, "edit_invalid", text) for text in problems]}
    add_pair(session, design.id, editing.describe_edit(part, scope, changes, delete), "Direkt geändert, ohne KI.", parts, now())
    session.commit()
    return 200, design_response(session, design)


def send_message(session: Session, design: CadAiDesign, text: str, model_id: str, part_name: str | None = None) -> tuple[int, dict]:
    """Fragt die KI und speichert Nachricht und Antwort zusammen. Baut nicht."""
    text = text.strip()
    invalid = text_problem(text)
    if invalid:
        return 422, {"errors": [invalid]}
    design_id = design.id
    try:
        entry = providers.find_model(model_id)
        messages = load_messages(session, design_id)
        last_id = messages[-1].id if messages else None
        part = find_part(messages, part_name) if part_name is not None else None
        if part_name is not None and part is None:
            return 422, {"errors": [part_unknown(part_name)]}
        text = wish(text, part_name)
        question = ai_messages(messages, text, part)
        # Lesetransaktion beenden: Die KI braucht bis zu vier Minuten.
        session.rollback()
        answer, sent, received = asking.ask(entry, question, on_usage=recording.recorder(CadAiDesign, design_id))
    except providers.AiError as error:
        return error.status, {"errors": [problem(None, error.code, error.meldung)]}

    saved = save_answer(session, design_id, last_id, text, answer["nachricht"], answer["teile"], title=answer["titel"],
                        model_id=entry["id"], input_tokens=sent, output_tokens=received)
    if not saved:
        return 409, {"errors": [problem(None, "conversation_changed", "Das Gespräch wurde inzwischen an anderer Stelle fortgesetzt. Bitte prüfen Sie den neuen Stand und senden Sie Ihre Nachricht erneut.")]}
    return 200, design_response(session, get_design(session, design_id))


def save_answer(session: Session, design_id: int, last_id: int | None, text: str, reply: str, parts: list[dict],
                title: str = "", **answer) -> bool:
    """Frage und Antwort speichern. False, wenn seit `last_id` eine Nachricht dazukam: Dann bleibt alles, wie es ist."""
    # Das UPDATE steht vor der Prüfung, damit SQLite ab hier andere Schreiber warten lässt.
    # Ohne neuen Titel bleibt der alte.
    session.exec(update(CadAiDesign).where(CadAiDesign.id == design_id).values(title=title or CadAiDesign.title))
    if last_message_id(session, design_id) != last_id:
        session.rollback()
        return False
    add_pair(session, design_id, text, reply, parts, now(), **answer)
    session.commit()
    return True


def correct_design(session: Session, design: CadAiDesign, model_id: str) -> tuple[int, dict]:
    """Eine Runde der automatischen Korrektur: die neuen Fehler an die KI geben oder die Fassung davor zurückholen. Baut nicht."""
    design_id = design.id
    messages = load_messages(session, design_id)
    todo = pending_correction(messages)
    if todo is None:
        return 409, {"errors": [problem(None, "nothing_to_correct", "Es gibt nichts automatisch zu korrigieren.")]}
    last_id = messages[-1].id
    text = correcting.question_text(todo)
    if todo["take_back"]:
        parts = json.loads(latest_version(messages[:-1]).parts_json)
        reply, answer = "Die Korrektur hat es nicht besser gemacht. Die Fassung davor gilt wieder.", {}
        session.rollback()
    else:
        current = json.loads(messages[-1].parts_json)
        question = ai_messages(messages, f"{text}\n\n{correcting.RULES}", with_hints=False)
        try:
            entry = providers.find_model(model_id)
            # Lesetransaktion beenden: Die KI braucht bis zu vier Minuten.
            session.rollback()
            found, sent, received = asking.ask(entry, question, on_usage=recording.recorder(CadAiDesign, design_id))
        except providers.AiError as error:
            return error.status, {"errors": [problem(None, error.code, error.meldung)]}
        reply, answer = found["nachricht"], {"model_id": entry["id"], "input_tokens": sent, "output_tokens": received}
        # Nichts geändert: als Antwort ohne Bauteile speichern, sonst folgt noch eine nutzlose Runde.
        parts = [] if correcting.same_parts(current, found["teile"]) else found["teile"]
    if not save_answer(session, design_id, last_id, text, reply, parts, correction=todo["round"], **answer):
        return 409, {"errors": [problem(None, "conversation_changed", "Das Gespräch wurde inzwischen an anderer Stelle fortgesetzt. Die Korrektur wurde nicht übernommen.")]}
    return 200, design_response(session, get_design(session, design_id))
