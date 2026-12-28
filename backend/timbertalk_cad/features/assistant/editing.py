"""Bauteile eines freien Modells direkt ändern, ohne KI, und Versionen vergleichen."""

from timbertalk_cad.cad import build_parts
from timbertalk_cad.cad.read_bom import round_mm
from timbertalk_cad.cad.read_parts import listing

SCOPE_PART = "teil"
SCOPE_KIND = "bauteilart"
FIELDS = {"breite_mm": ("Breite", " mm"), "hoehe_mm": ("Höhe", " mm"), "material": ("Material", "")}


def raise_axis(part: dict, height: int) -> dict:
    """`start` und `ende` so verschieben, dass die Unterkante bei der neuen Höhe liegen bleibt.

    Nur bei liegenden und schrägen Teilen. Senkrechte Teile bleiben mittig, ebenso Teile, deren
    Höhe durch die Drehung zur Seite zeigt.
    """
    start, end = ([part[field][axis] for axis in build_parts.AXES] for field in build_parts.POINT_FIELDS)
    _, ex, _, ez = build_parts.part_axes(start, end, part["drehung_grad"])
    if abs(ez[2]) < 1e-9 or abs(ex[2]) > 1 - 1e-9:
        return {}
    up = 1 if ez[2] > 0 else -1  # über 90° gedreht zeigt die Höhenachse nach unten
    # Einmal runden und beide Punkte gleich verschieben, damit die Richtung bleibt.
    shift = [round_mm(up * (height - part["hoehe_mm"]) / 2 * axis) for axis in ez]
    return {
        field: {axis: value + d for axis, value, d in zip(build_parts.AXES, point, shift)}
        for field, point in zip(build_parts.POINT_FIELDS, (start, end))
    }


def edit_parts(parts: list[dict], name: str, scope: str, changes: dict, delete: bool) -> tuple[list[dict], list[str]]:
    """Ein Teil oder alle seiner Bauteilart ändern oder löschen. Ergebnis: (neue Liste, Probleme)."""
    chosen = next(part for part in parts if part["name"] == name)

    def is_meant(part: dict) -> bool:
        return part["bauteil"] == chosen["bauteil"] if scope == SCOPE_KIND else part["name"] == name

    if delete:
        rest = [part for part in parts if not is_meant(part)]
        return rest, [] if rest else ["Das letzte Bauteil lässt sich nicht löschen."]
    result = [{**part, **changes} if is_meant(part) else part for part in parts]
    # Erst prüfen, dann rechnen: Die neue Höhe kann alles Mögliche sein.
    problems = build_parts.part_problems(result)
    if not problems and "hoehe_mm" in changes:
        result = [{**new, **raise_axis(old, changes["hoehe_mm"])} if is_meant(old) else new for old, new in zip(parts, result)]
        problems = build_parts.part_problems(result)
    if not problems and result == parts:
        problems = ["Es ändert sich nichts. Bitte geben Sie einen neuen Wert ein."]
    return result, problems


def describe_edit(part: dict, scope: str, changes: dict, delete: bool) -> str:
    """Text der Nutzernachricht: „Zu Sparren 3: Höhe 200 mm“."""
    target = f"Zu allen Teilen der Art {part['bauteil']}" if scope == SCOPE_KIND else f"Zu {part['name']}"
    values = ", ".join(f"{FIELDS[field][0]} {value}{FIELDS[field][1]}" for field, value in changes.items())
    return f"{target}: {'Löschen' if delete else values}"


def compare_parts(old: list[dict], new: list[dict]) -> str:
    """Was sich zur vorigen Version geändert hat, nach `name`."""
    before, after = ({part["name"]: part for part in parts} for parts in (old, new))
    groups = {
        "Geändert": [name for name in after if name in before and after[name] != before[name]],
        "Neu": [name for name in after if name not in before],
        "Entfernt": [name for name in before if name not in after],
    }
    return " · ".join(f"{word}: {listing(names)}" for word, names in groups.items() if names) or "Keine Bauteile geändert"
