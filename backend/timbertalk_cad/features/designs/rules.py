"""Prüft die Antworten eines Entwurfs gegen den Entscheidungsbaum.

Reines Python ohne Datenbank: Eingabe ist der Baum in YAML-Form (wie
templates.service.load_tree ihn liefert) und die Antworten je Knoten.

Regeln:
- Eine Antwort zählt nur, wenn ihr Knoten sichtbar ist, der Wert gültig ist
  und sie, falls confirm_if zutrifft, bestätigt ist. Nur zählende Antworten
  gehen in Bedingungen und Plausibilitätsregeln ein.
- Antworten auf unsichtbare Knoten bleiben gespeichert, zählen nicht und
  erzeugen die Warnung hidden_answer_ignored.
- Nicht gefragte Knoten (asked: false) zählen immer mit ihrem gespeicherten
  Wert bzw. dem Standardwert.
- Standardwerte gefragter Knoten sind nur Vorschläge und zählen nicht.
- Haben mehrere zählende Antworten denselben cad_alias, aber verschiedene
  Werte, gibt es die Warnung cad_not_supported (job.json trägt je Alias
  nur einen Wert).
"""

from decimal import Decimal

from timbertalk_cad.errors import problem
from timbertalk_cad.features.templates.validation import coerce_value, to_decimal, value_to_text

UNIT_SUFFIX = {"mm": " mm", "deg": "°", "count": ""}


# --- Texte für Zimmerer ------------------------------------------------------


def term(node: dict) -> str:
    text = node["terminology"]["term_de"] or node["id"]
    return text[:1].upper() + text[1:]


def show(node: dict, value) -> str:
    """Wert mit Einheit, deutsch geschrieben: 2,5°, 3200 mm, „Pultdach“."""
    if node["type"] == "single_choice":
        labels = {option["value"]: option["label_de"] for option in node.get("options") or []}
        return f"„{labels.get(value, value)}“"
    unit = node.get("unit")
    suffix = UNIT_SUFFIX.get(unit, f" {unit}" if unit else "")
    if isinstance(value, (int, Decimal)):
        value = value_to_text(value).replace(".", ",")
    return f"{value}{suffix}"


# --- Einzelner Wert ------------------------------------------------------------


def check_value(node: dict, raw) -> tuple[object, dict | None]:
    """Typ, Option und Grenzen prüfen. Gibt (Wert, None) oder (None, Fehler) zurück."""
    node_id = node["id"]
    try:
        value = coerce_value(node["type"], raw)
    except ValueError:
        if node["type"] == "integer":
            text = "Bitte eine ganze Zahl ohne Punkt und Komma eingeben"
        elif node["type"] == "number":
            text = "Bitte eine Zahl eingeben"
        else:
            text = "Bitte eine der angebotenen Antworten wählen"
        unit = node.get("unit")
        if unit == "mm":
            text += " (in Millimeter)"
        return None, problem(node_id, "wrong_type", f"{term(node)}: {text}.")

    if node["type"] == "single_choice":
        if value not in [option["value"] for option in node["options"]]:
            return None, problem(node_id, "invalid_option", f"{term(node)}: „{value}“ ist keine der angebotenen Antworten.")
        return value, None

    bounds = node.get("bounds") or {}
    minimum, maximum = to_decimal(bounds.get("minimum")), to_decimal(bounds.get("maximum"))
    if minimum is not None and Decimal(value) < minimum:
        return None, problem(node_id, "below_minimum", f"{term(node)}: Der Wert muss mindestens {show(node, minimum)} betragen.")
    if maximum is not None and Decimal(value) > maximum:
        return None, problem(node_id, "above_maximum", f"{term(node)}: Der Wert darf höchstens {show(node, maximum)} betragen.")
    return value, None


def cad_support_warning(node: dict, value) -> dict | None:
    if node["type"] == "single_choice":
        option = next(o for o in node["options"] if o["value"] == value)
        if option.get("cad_supported", True):
            return None
        text = f"{show(node, value)} wird als Wunsch festgehalten, kann im CAD-Modell aber noch nicht gebaut werden."
        return problem(node["id"], "cad_not_supported", f"{term(node)}: {text}")
    supported = node.get("cad_supported_values")
    if supported is None:
        return None
    supported = [coerce_value(node["type"], v) for v in supported]
    if value in supported:
        return None
    allowed = " oder ".join(show(node, v) for v in supported)
    text = f"{show(node, value)} wird als Wunsch festgehalten, das CAD-Modell baut bisher nur {allowed}."
    return problem(node["id"], "cad_not_supported", f"{term(node)}: {text}")


def show_together(node: dict, values: list) -> str:
    """Mehrere Werte eines Maßes: „140 × 160 mm“ (Einheit nur einmal am Ende)."""
    unit_text = show(node, 0)[1:]  # Einheit, wie show() sie schreibt, z. B. " mm"
    return " × ".join(show(node, value).removesuffix(unit_text) for value in values) + unit_text


def shared_alias_warnings(nodes: list[dict], effective) -> list[dict]:
    """Warnung, wenn Knoten mit demselben cad_alias verschiedene zählende Werte haben.

    job.json kann je Alias nur einen Wert tragen (offener Punkt 1, z. B. pfosten).
    Die Warnung hängt am ersten Knoten, dessen Wert abweicht.
    """
    by_alias: dict[str, list[dict]] = {}
    for node in sorted(nodes, key=lambda n: n["order"]):
        if node.get("cad_alias") and effective(node["id"]) is not None:
            by_alias.setdefault(node["cad_alias"], []).append(node)
    warnings = []
    for sharing in by_alias.values():
        values = [effective(node["id"]) for node in sharing]
        differing = next((node for node, value in zip(sharing, values) if value != values[0]), None)
        if differing is None:
            continue
        first = sharing[0]
        terms = " / ".join(dict.fromkeys(term(node) for node in sharing))
        if first["type"] == "single_choice":
            wished = " / ".join(show(first, value) for value in values)
            same = show(first, values[0])
        else:
            # Die Knoten haben laut Prüfung der YAML dieselbe Einheit.
            wished = show_together(first, values)
            same = show_together(first, [values[0]] * len(values))
        text = f"{wished} wird als Wunsch festgehalten, das CAD-Modell baut bisher nur gleiche Werte (z. B. {same})."
        warnings.append(problem(differing["id"], "cad_not_supported", f"{terms}: {text}"))
    return warnings


# --- Entwurf -------------------------------------------------------------------


def evaluate(tree: dict, answers: dict[str, dict]) -> dict:
    """Prüft alle Antworten eines Entwurfs.

    answers: node_id → {"value": Rohwert oder gespeicherter Text, "confirmed": bool}.
    Unbekannte Knoten-IDs werden übergangen (das meldet der Service).
    Ergebnis: {"visible_nodes", "errors", "warnings", "complete"}.
    """
    nodes = {node["id"]: node for node in tree["nodes"]}
    checked = {node_id: check_value(nodes[node_id], answer["value"]) for node_id, answer in answers.items() if node_id in nodes}

    visible_memo: dict[str, bool] = {}
    effective_memo: dict[str, object] = {}

    def fixed_value(node: dict):
        value, error = checked.get(node["id"], (None, None))
        if value is not None:
            return value
        return None if node.get("default") is None else coerce_value(node["type"], node["default"])

    def is_visible(node_id: str) -> bool:
        if node_id not in visible_memo:
            condition = nodes[node_id].get("visible_if")
            visible_memo[node_id] = condition is None or holds(condition)
        return visible_memo[node_id]

    def needs_confirmation(node_id: str) -> bool:
        condition = nodes[node_id].get("confirm_if")
        return condition is not None and holds(condition)

    def is_confirmed(node_id: str) -> bool:
        return bool(answers.get(node_id, {}).get("confirmed"))

    def effective(node_id: str):
        """Der zählende Wert eines Knotens oder None."""
        if node_id not in effective_memo:
            node = nodes[node_id]
            if not node.get("asked", True):
                result = fixed_value(node)
            elif not is_visible(node_id):
                result = None
            else:
                result, _ = checked.get(node_id, (None, None))
                if result is not None and needs_confirmation(node_id) and not is_confirmed(node_id):
                    result = None
            effective_memo[node_id] = result
        return effective_memo[node_id]

    def holds(condition: dict) -> bool:
        # Fehlt ein Wert, ist eine Bedingung nicht erfüllt.
        if "all" in condition:
            return all(holds(part) for part in condition["all"])
        left = effective(condition["node"])
        if left is None:
            return False
        operator = condition["operator"]
        if operator == "eq":
            return left == coerce_value(nodes[condition["node"]]["type"], condition["value"])
        if operator == "gte":
            return Decimal(left) >= Decimal(coerce_value("number", condition["value"]))
        if operator == "lt_node":
            right = effective(condition["other_node"])
            return right is not None and Decimal(left) < Decimal(right)
        raise ValueError(f"Unbekannter Operator: {operator}")

    visible_nodes, errors, warnings = [], [], []
    for node in sorted(tree["nodes"], key=lambda n: n["order"]):
        node_id = node["id"]
        if not node.get("asked", True):
            continue
        answered = node_id in answers
        if not is_visible(node_id):
            if answered:
                warnings.append(
                    problem(
                        node_id,
                        "hidden_answer_ignored",
                        f"{term(node)}: Diese Antwort zählt nicht, weil die Frage bei Ihren übrigen Antworten nicht gestellt wird.",
                    )
                )
            continue
        visible_nodes.append(node_id)

        if not answered:
            required_if = node.get("required_if")
            if node["required"] or (required_if is not None and holds(required_if)):
                errors.append(problem(node_id, "required_missing", f"Bitte beantworten Sie noch: {node['question_de']}"))
            continue
        value, error = checked[node_id]
        if error:
            errors.append(error)
            continue
        if needs_confirmation(node_id) and not is_confirmed(node_id):
            errors.append(
                problem(node_id, "confirmation_required", f"{term(node)}: Bitte bestätigen Sie {show(node, value)} ausdrücklich.")
            )
        warning = cad_support_warning(node, value)
        if warning:
            warnings.append(warning)

    warnings += shared_alias_warnings(tree["nodes"], effective)

    for rule in tree.get("plausibility_rules") or []:
        # Nur aktive Regeln mit Bedingung; Regeln gegen CAD-Kennwerte kommen mit B02.
        if rule["enabled"] and rule.get("condition") and holds(rule["condition"]):
            warnings.append(problem(None, rule["id"], rule["message_de"]))

    return {"visible_nodes": visible_nodes, "errors": errors, "warnings": warnings, "complete": not errors}
