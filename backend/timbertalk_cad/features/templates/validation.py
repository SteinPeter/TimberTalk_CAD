"""Prüfung eines Entscheidungsbaums (YAML als dict), bevor er geladen wird.

Reines Python, ohne Datenbank. Außerdem hier: Umwandlung von Antwortwerten
je Knotentyp, die auch der Auswerter in designs/rules.py nutzt.
"""

import re
from decimal import Decimal, InvalidOperation

NODE_TYPES = ("single_choice", "integer", "number")
NUMERIC_TYPES = ("integer", "number")

# Operatoren der Bedingungen. Neue Operatoren hier und in designs/rules.py
# eintragen und in docs/schnittstellen.md dokumentieren.
VALUE_OPERATORS = ("eq", "gte")
NODE_OPERATORS = ("lt_node",)
NUMERIC_OPERATORS = ("gte", "lt_node")

CONDITION_FIELDS = ("visible_if", "required_if", "confirm_if")
ID_PATTERN = re.compile(r"^[a-z][a-z0-9_]*$")
# Ganze Zahl als Text: nur Ziffern. "3.000" könnte 3 oder 3000 heißen und wird deshalb abgelehnt.
INTEGER_TEXT = re.compile(r"[+-]?[0-9]+")


class TemplateError(ValueError):
    """Der Entscheidungsbaum ist fehlerhaft und darf nicht geladen werden."""


# --- Werte -----------------------------------------------------------------


def coerce_value(node_type: str, raw) -> int | Decimal | str:
    """Wandelt eine Antwort in den Typ des Knotens um. ValueError, wenn das nicht geht.

    integer → int, number → Decimal (nie float), single_choice → str.
    Zahlen dürfen auch als Text kommen ("3200", "5,5"). Bei integer darf der
    Text weder Punkt noch Komma enthalten; die JSON-Zahl 3200.0 ist gültig.
    """
    if node_type == "single_choice":
        if not isinstance(raw, str):
            raise ValueError("Text erwartet")
        return raw
    if isinstance(raw, bool) or raw is None:
        raise ValueError("Zahl erwartet")
    if isinstance(raw, int):
        number = Decimal(raw)
    elif isinstance(raw, float):
        number = Decimal(repr(raw))  # kürzeste Darstellung, z. B. 5.5 statt 5.4999…
    elif isinstance(raw, Decimal):
        number = raw
    elif isinstance(raw, str):
        if node_type == "integer" and not INTEGER_TEXT.fullmatch(raw.strip()):
            raise ValueError("keine ganze Zahl")
        try:
            number = Decimal(raw.strip().replace(",", "."))
        except InvalidOperation as error:
            raise ValueError("keine Zahl") from error
    else:
        raise ValueError("Zahl erwartet")
    if not number.is_finite():
        raise ValueError("keine endliche Zahl")
    if node_type == "integer":
        if number != number.to_integral_value():
            raise ValueError("keine ganze Zahl")
        return int(number)
    return normalize_decimal(number)


def normalize_decimal(number: Decimal) -> Decimal:
    """5.50 → 5.5, 25.0 → 25 (ohne Exponent wie 2.5E+1)."""
    number = number.normalize()
    if number == number.to_integral_value():
        return number.quantize(Decimal(1))
    return number


def value_to_text(value: int | Decimal | str) -> str:
    if isinstance(value, Decimal):
        return format(value, "f")
    return str(value)


def to_decimal(value) -> Decimal | None:
    if value is None:
        return None
    return value if isinstance(value, Decimal) else Decimal(value)


# --- Bedingungen -------------------------------------------------------------


def condition_nodes(condition) -> set[str]:
    """Alle Knoten, auf die eine Bedingung verweist."""
    if condition is None:
        return set()
    if "all" in condition:
        nodes = set()
        for part in condition["all"]:
            nodes |= condition_nodes(part)
        return nodes
    nodes = {condition["node"]}
    if "other_node" in condition:
        nodes.add(condition["other_node"])
    return nodes


def check_condition(condition, nodes_by_id: dict, where: str) -> list[str]:
    if condition is None:
        return []
    if not isinstance(condition, dict):
        return [f"{where}: Bedingung muss ein Objekt sein."]
    if "all" in condition:
        parts = condition["all"]
        if set(condition) != {"all"} or not isinstance(parts, list) or not parts:
            return [f"{where}: 'all' braucht eine nicht leere Liste und sonst nichts."]
        errors = []
        for part in parts:
            errors += check_condition(part, nodes_by_id, where)
        return errors

    operator = condition.get("operator")
    node_id = condition.get("node")
    if node_id not in nodes_by_id:
        return [f"{where}: Bedingung verweist auf unbekannten Knoten '{node_id}'."]
    node = nodes_by_id[node_id]
    if operator in VALUE_OPERATORS:
        if set(condition) != {"node", "operator", "value"}:
            return [f"{where}: '{operator}' braucht genau node, operator und value."]
        try:
            value = coerce_value(node["type"], condition["value"])
        except ValueError:
            return [f"{where}: Wert {condition['value']!r} passt nicht zum Typ von '{node_id}'."]
        if node["type"] == "single_choice" and value not in option_values(node):
            return [f"{where}: '{value}' ist keine Option von '{node_id}'."]
    elif operator in NODE_OPERATORS:
        other_id = condition.get("other_node")
        if set(condition) != {"node", "operator", "other_node"}:
            return [f"{where}: '{operator}' braucht genau node, operator und other_node."]
        if other_id not in nodes_by_id:
            return [f"{where}: Bedingung verweist auf unbekannten Knoten '{other_id}'."]
        if nodes_by_id[other_id]["type"] not in NUMERIC_TYPES:
            return [f"{where}: '{operator}' geht nur mit Zahlenknoten, '{other_id}' ist keiner."]
    else:
        known = ", ".join(("all",) + VALUE_OPERATORS + NODE_OPERATORS)
        return [f"{where}: unbekannter Operator '{operator}' (bekannt: {known})."]
    if operator in NUMERIC_OPERATORS and node["type"] not in NUMERIC_TYPES:
        return [f"{where}: '{operator}' geht nur mit Zahlenknoten, '{node_id}' ist keiner."]
    return []


def option_values(node: dict) -> list[str]:
    return [option["value"] for option in node.get("options") or []]


def find_cycle(edges: dict[str, set[str]]) -> list[str] | None:
    """Sucht einen Kreis in den Verweisen der Bedingungen (Tiefensuche)."""
    state: dict[str, str] = {}
    path: list[str] = []

    def visit(node_id: str) -> list[str] | None:
        state[node_id] = "open"
        path.append(node_id)
        for target in sorted(edges.get(node_id, ())):
            if state.get(target) == "open":
                return path[path.index(target) :] + [target]
            if target not in state:
                cycle = visit(target)
                if cycle:
                    return cycle
        state[node_id] = "done"
        path.pop()
        return None

    for node_id in sorted(edges):
        if node_id not in state:
            cycle = visit(node_id)
            if cycle:
                return cycle
    return None


# --- Baum ------------------------------------------------------------------


def check_template(data) -> list[str]:
    """Prüft einen Entscheidungsbaum. Leere Liste = in Ordnung."""
    if not isinstance(data, dict):
        return ["Die Datei enthält kein YAML-Objekt."]
    errors = []
    for key in ("template_id", "template_revision", "schema_version", "status", "title", "locale", "length_unit"):
        if not isinstance(data.get(key), str) or not data.get(key):
            errors.append(f"Pflichtfeld '{key}' fehlt oder ist kein Text.")
    nodes = data.get("nodes")
    if not isinstance(nodes, list) or not nodes:
        return errors + ["'nodes' fehlt oder ist leer."]
    if not all(isinstance(node, dict) for node in nodes):
        return errors + ["Jeder Eintrag in 'nodes' muss ein Objekt sein."]

    nodes_by_id = {}
    for node in nodes:
        node_id = node.get("id")
        if not isinstance(node_id, str) or not ID_PATTERN.match(node_id):
            errors.append(f"Knoten mit ungültiger id {node_id!r} (erlaubt: a-z, 0-9, _).")
        elif node_id in nodes_by_id:
            errors.append(f"Knoten '{node_id}' kommt doppelt vor.")
        else:
            nodes_by_id[node_id] = node
    if errors:
        return errors

    orders: dict = {}
    for node in nodes:
        errors += check_node(node, nodes_by_id)
        order = node.get("order")
        if order in orders:
            errors.append(f"Knoten '{node['id']}': order {order} hat schon '{orders[order]}'.")
        orders[order] = node["id"]

    errors += check_cad_aliases(nodes)

    edges = {
        node["id"]: set().union(*(condition_nodes(node.get(field)) for field in CONDITION_FIELDS))
        for node in nodes
    }
    if not errors:
        cycle = find_cycle(edges)
        if cycle:
            errors.append("Bedingungen verweisen im Kreis: " + " → ".join(cycle))

    errors += check_rules(data.get("plausibility_rules") or [], nodes_by_id)
    return errors


def check_node(node: dict, nodes_by_id: dict) -> list[str]:
    where = f"Knoten '{node['id']}'"
    errors = []
    node_type = node.get("type")
    if node_type not in NODE_TYPES:
        return [f"{where}: unbekannter Typ {node_type!r} (erlaubt: {', '.join(NODE_TYPES)})."]
    if not isinstance(node.get("order"), int) or isinstance(node.get("order"), bool):
        errors.append(f"{where}: 'order' muss eine ganze Zahl sein.")
    if not isinstance(node.get("parameter"), str):
        errors.append(f"{where}: 'parameter' fehlt.")
    if "cad_alias" not in node:
        errors.append(f"{where}: Feld 'cad_alias' fehlt (null, wenn ohne Geometrie).")
    elif node["cad_alias"] is not None and not (isinstance(node["cad_alias"], str) and node["cad_alias"]):
        errors.append(f"{where}: 'cad_alias' muss Text oder null sein.")
    if not isinstance(node.get("required"), bool):
        errors.append(f"{where}: 'required' muss true oder false sein.")
    if not isinstance(node.get("terminology"), dict) or not isinstance(node["terminology"].get("term_de"), str):
        errors.append(f"{where}: 'terminology.term_de' fehlt.")
    depends_on = node.get("depends_on", [])
    if not isinstance(depends_on, list):
        errors.append(f"{where}: 'depends_on' muss eine Liste sein.")
    else:
        errors += [f"{where}: depends_on verweist auf unbekannten Knoten '{d}'." for d in depends_on if d not in nodes_by_id]

    asked = node.get("asked", True)
    if not isinstance(asked, bool):
        errors.append(f"{where}: 'asked' muss true oder false sein.")
    elif asked:
        if not isinstance(node.get("question_de"), str) or not node["question_de"].strip():
            errors.append(f"{where}: Gefragte Knoten brauchen 'question_de'.")
    else:
        if node.get("default") is None:
            errors.append(f"{where}: Nicht gefragte Knoten brauchen einen Standardwert.")
        if not node.get("cad_alias"):
            errors.append(f"{where}: Nicht gefragte Knoten brauchen einen cad_alias.")
        if any(node.get(field) for field in CONDITION_FIELDS):
            errors.append(f"{where}: Nicht gefragte Knoten dürfen keine Bedingungen haben.")

    if node_type == "single_choice":
        errors += check_options(node, where)
    elif node.get("options"):
        errors.append(f"{where}: Nur single_choice darf Optionen haben.")
    errors += check_bounds(node, where)
    errors += check_typed_values(node, where)
    for field in CONDITION_FIELDS:
        errors += check_condition(node.get(field), nodes_by_id, f"{where}, {field}")
    return errors


def check_options(node: dict, where: str) -> list[str]:
    options = node.get("options")
    if not isinstance(options, list) or not options:
        return [f"{where}: single_choice braucht Optionen."]
    errors = []
    seen = set()
    for option in options:
        if not isinstance(option, dict) or not isinstance(option.get("value"), str) or not isinstance(option.get("label_de"), str):
            errors.append(f"{where}: Jede Option braucht 'value' und 'label_de' als Text.")
            continue
        if option["value"] in seen:
            errors.append(f"{where}: Option '{option['value']}' kommt doppelt vor.")
        seen.add(option["value"])
        if not isinstance(option.get("cad_supported", True), bool):
            errors.append(f"{where}: 'cad_supported' bei Option '{option['value']}' muss true oder false sein.")
    return errors


def check_bounds(node: dict, where: str) -> list[str]:
    bounds = node.get("bounds")
    if bounds is None:
        return []
    if node["type"] not in NUMERIC_TYPES:
        return [f"{where}: Grenzen gibt es nur bei Zahlenknoten."]
    if not isinstance(bounds, dict):
        return [f"{where}: 'bounds' muss ein Objekt sein."]
    limits = {}
    for key in ("minimum", "maximum"):
        value = bounds.get(key)
        if value is None:
            continue
        try:
            limits[key] = coerce_value("number", value)
        except ValueError:
            return [f"{where}: bounds.{key} ist keine Zahl."]
    if len(limits) == 2 and limits["minimum"] > limits["maximum"]:
        return [f"{where}: bounds.minimum ist größer als bounds.maximum."]
    return []


def check_typed_values(node: dict, where: str) -> list[str]:
    """Standardwert und cad_supported_values müssen zum Typ passen."""
    errors = []
    candidates = []
    if node.get("default") is not None:
        candidates.append(("default", node["default"]))
    supported = node.get("cad_supported_values")
    if supported is not None:
        if not isinstance(supported, list) or not supported:
            return [f"{where}: 'cad_supported_values' muss eine nicht leere Liste sein."]
        candidates += [("cad_supported_values", value) for value in supported]
    for field, raw in candidates:
        try:
            value = coerce_value(node["type"], raw)
        except ValueError:
            errors.append(f"{where}: {field} {raw!r} passt nicht zum Typ {node['type']}.")
            continue
        if node["type"] == "single_choice" and value not in option_values(node):
            errors.append(f"{where}: {field} '{value}' ist keine Option.")
    return errors


def check_cad_aliases(nodes: list[dict]) -> list[str]:
    """cad_alias muss eindeutig sein.

    Ausnahme (offener Punkt 1, Pfosten): Mehrere Knoten dürfen denselben Alias
    tragen, wenn sie dasselbe Maß beschreiben (gleicher Typ, gleiche Einheit,
    gleicher Bezug). Wie zwei Antworten zu einem CAD-Wert werden, klärt B02.
    """
    by_alias: dict[str, list[dict]] = {}
    for node in nodes:
        if node.get("cad_alias"):
            by_alias.setdefault(node["cad_alias"], []).append(node)
    errors = []
    for alias, sharing in by_alias.items():
        if len(sharing) < 2:
            continue
        kinds = {(n.get("type"), n.get("unit"), n.get("dimension_reference"), n.get("asked", True)) for n in sharing}
        if len(kinds) > 1:
            ids = ", ".join(n["id"] for n in sharing)
            errors.append(f"cad_alias '{alias}' ist mehrfach vergeben ({ids}) und die Knoten beschreiben nicht dasselbe Maß.")
    return errors


def check_rules(rules, nodes_by_id: dict) -> list[str]:
    if not isinstance(rules, list):
        return ["'plausibility_rules' muss eine Liste sein."]
    errors = []
    seen = set()
    for rule in rules:
        rule_id = rule.get("id") if isinstance(rule, dict) else None
        if not isinstance(rule_id, str) or not ID_PATTERN.match(rule_id):
            errors.append(f"Plausibilitätsregel mit ungültiger id {rule_id!r}.")
            continue
        where = f"Regel '{rule_id}'"
        if rule_id in seen:
            errors.append(f"{where} kommt doppelt vor.")
        seen.add(rule_id)
        if not isinstance(rule.get("enabled"), bool):
            errors.append(f"{where}: 'enabled' muss true oder false sein.")
        for key in ("category", "severity", "message_de"):
            if not isinstance(rule.get(key), str):
                errors.append(f"{where}: '{key}' fehlt.")
        recheck_on = rule.get("recheck_on", [])
        if not isinstance(recheck_on, list):
            errors.append(f"{where}: 'recheck_on' muss eine Liste sein.")
        else:
            errors += [f"{where}: recheck_on verweist auf unbekannten Knoten '{n}'." for n in recheck_on if n not in nodes_by_id]
        if rule.get("enabled") and rule.get("condition") is None:
            errors.append(f"{where}: Aktive Regel ohne Bedingung.")
        errors += check_condition(rule.get("condition"), nodes_by_id, where)
    return errors


def validate_template(data) -> None:
    """Wirft TemplateError mit allen Fehlern, wenn der Baum nicht geladen werden darf."""
    errors = check_template(data)
    if errors:
        raise TemplateError("Entscheidungsbaum fehlerhaft:\n- " + "\n- ".join(errors))
