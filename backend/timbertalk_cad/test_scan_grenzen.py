"""Tests für scripts/scan_grenzen.py (AP-2.16) ohne FreeCAD: Raster, Bewertung, Abgleich mit der YAML."""

import importlib.util
from decimal import Decimal
from pathlib import Path

import pytest

from timbertalk_cad.cad.build_carport import check_values

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "scan_grenzen.py"
_spec = importlib.util.spec_from_file_location("scan_grenzen", SCRIPT)
scan = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(scan)

BASES = scan.load_bases()
PARAMS_ONE = BASES["1SP_5grad"]["params"]


def bbox(x0, x1, y0=0.0, y1=100.0, z0=0.0, z1=100.0):
    return [x0, x1, y0, y1, z0, z1]


def make_record(changes=None, ok=True, errors=(), checks=(), kennwerte=None, inspect=None, dauer_s=5.0,
                basis="1SP_5grad"):
    changes = changes or {}
    spec = scan.make_spec(basis, changes, "raster")
    return {
        **spec,
        "params": {**BASES[basis]["params"], **changes},
        "result": {"ok": ok, "errors": [{"code": code, "meldung": code} for code in errors],
                   "checks": list(checks), "kennwerte": kennwerte or {"unterkante_kopfband_mm": 1950}, "bom": []},
        "dauer_s": dauer_s,
        "fcstd": None,
        "inspect": inspect,
    }


def model(pairs=(), extra_parts=None):
    """Kleine Messung: zwei Sparren auf zwei Trägern, Dachplatte darüber."""
    parts = {
        "Sparren01": {"group": "SparrenGruppe", "bbox": bbox(0, 80)},
        "Sparren02": {"group": "SparrenGruppe", "bbox": bbox(600, 680)},
        "TraegerVorne": {"group": "TraegerGruppe", "bbox": bbox(0, 1000, 10, 90)},
        "TraegerHinten": {"group": "TraegerGruppe", "bbox": bbox(0, 1000, 10, 90)},
        "Dachplatte": {"group": "DachGruppe", "bbox": bbox(-100, 1100, -50, 150, 0, 3000)},
    }
    parts.update(extra_parts or {})
    return {"parts": parts, "pairs": list(pairs), "error": None}


# --- Raster -----------------------------------------------------------------------------


def test_grid_runs_each_value_once_per_base_and_baseline_once():
    specs = scan.grid_specs(BASES)
    keys = [spec["key"] for spec in specs]
    assert len(keys) == len(set(keys))
    assert keys.count("1SP_5grad|") == 1
    # Basiswerte (3200, 5°) laufen nicht ein zweites Mal als Rasterpunkt.
    assert "1SP_5grad|dachwinkel=5" not in keys
    assert "2SP_25grad|dachwinkel=25" not in keys
    assert all(len(spec["changes"]) <= 1 for spec in specs)


def test_total_runs_stay_within_budget():
    grid = scan.unique(scan.grid_specs(BASES))
    zero = scan.unique(scan.zero_specs(BASES), [spec["key"] for spec in grid])
    assert 300 <= len(grid) <= 380
    assert len(grid) + len(zero) + 100 <= 500  # 100 Läufe Reserve für --refine


def test_zero_specs_share_keys_with_grid():
    grid_keys = {spec["key"] for spec in scan.grid_specs(BASES)}
    zero = scan.zero_specs(BASES)
    assert "1SP_5grad|dachwinkel=0" in grid_keys
    assert any(spec["key"] == "1SP_5grad|dachwinkel=0" for spec in zero)
    assert any(spec["key"] == "2SP_25grad|dach_ueberstand=1000,dachwinkel=0,sparren_hoehe=500" for spec in zero)


def test_run_key_and_value_format():
    assert scan.run_key("1SP_5grad", {"dachwinkel": Decimal("60")}) == "1SP_5grad|dachwinkel=60"
    assert scan.fmt(Decimal("89.90")) == "89.9"
    assert scan.parse_value("dachwinkel", "0.5") == Decimal("0.5")
    assert scan.parse_value("pfosten", "140") == 140


@pytest.mark.parametrize(("alias", "low", "high", "expected"), [
    ("lichte_hoehe", 300, 549, 424),
    ("lichte_hoehe", 549, 550, None),
    ("dachwinkel", Decimal("80"), Decimal("89.9"), Decimal("85")),
    ("dachwinkel", Decimal("0"), Decimal("0.5"), None),
])
def test_midpoint(alias, low, high, expected):
    assert scan.midpoint(alias, low, high) == expected


# --- Bewertung -----------------------------------------------------------------------------


@pytest.mark.parametrize(("brace", "post"), [
    ("KopfbandVorneLinks", "PfostenVorneLinks"),
    ("KopfbandHintenRechts", "PfostenHintenRechts"),
    ("KopfbandVorneMitteLinks", "PfostenVorneMitte"),
    ("KopfbandHintenMitteRechts", "PfostenHintenMitte"),
])
def test_own_post(brace, post):
    assert scan.own_post(brace) == post


def test_clean_model_is_valid():
    verdict = scan.classify(make_record(inspect=model()))
    assert verdict == {"fehler": [], "geometrie": [], "hinweise": [], "gueltig": True, "gesamthoehe_mm": 3000}


def test_failed_build_is_not_valid():
    verdict = scan.classify(make_record(ok=False, errors=["params_invalid"]))
    assert verdict["fehler"] == ["params_invalid"]
    assert not verdict["gueltig"]


def test_brace_in_ground():
    verdict = scan.classify(make_record(kennwerte={"unterkante_kopfband_mm": 0}, inspect=model()))
    assert verdict["geometrie"] == ["kopfband_im_boden"]
    assert not verdict["gueltig"]


def test_brace_collision_and_foreign_post_but_not_own_post():
    own = {"kind": "kopfband_pfosten", "a": "KopfbandVorneLinks", "b": "PfostenVorneLinks", "common_mm3": 5000.0}
    assert scan.classify(make_record(inspect=model([own])))["geometrie"] == []

    foreign = {**own, "b": "PfostenVorneRechts"}
    braces = {"kind": "kopfband_kopfband", "a": "KopfbandVorneLinks", "b": "KopfbandVorneRechts", "common_mm3": 10.0}
    noise = {**braces, "b": "KopfbandVorneMitteLinks", "common_mm3": 0.5}
    verdict = scan.classify(make_record(inspect=model([foreign, braces, noise])))
    assert verdict["geometrie"] == ["kopfband_durch_pfosten", "kopfband_kollision"]


def test_braces_at_the_same_middle_post_do_not_collide():
    # Gemessen an der Basis 2SP_25grad: Schnitt genau 100 × 100 × 100 mm³ auf der Pfostenachse.
    middle = {"kind": "kopfband_kopfband", "a": "KopfbandVorneMitteLinks", "b": "KopfbandVorneMitteRechts",
              "common_mm3": 1000000.0}
    assert scan.classify(make_record(inspect=model([middle]), basis="2SP_25grad"))["geometrie"] == []


def test_rafter_overlap():
    pair = {"kind": "sparren_sparren", "a": "Sparren01", "b": "Sparren02", "common_mm3": 200.0}
    assert scan.classify(make_record(inspect=model([pair])))["geometrie"] == ["sparren_ueberlappen"]


def test_rafter_floating_only_counts_above_the_beam():
    floating = {"kind": "sparren_traeger", "a": "Sparren01", "b": "TraegerVorne", "common_mm3": 0.0, "dist_mm": 30.0}
    assert scan.classify(make_record(inspect=model([floating])))["geometrie"] == ["sparren_schwebt"]

    # Randsparren im Überstand, neben dem Träger: Abstand > 0 ist dort kein Befund.
    edge = {**floating, "a": "SparrenRand"}
    parts = {"SparrenRand": {"group": "SparrenGruppe", "bbox": bbox(-250, -170)}}
    inspect = model([edge], extra_parts=parts)
    assert "sparren_schwebt" not in scan.classify(make_record(inspect=inspect))["geometrie"]


def test_rafter_sunk_into_beam_uses_share_of_beam():
    # Träger 140 × 220, Sparren 80 breit → Trägerstück 2 464 000 mm³; Hälfte = 1 232 000 mm³.
    small = {"kind": "sparren_traeger", "a": "Sparren01", "b": "TraegerVorne", "common_mm3": 17000.0, "dist_mm": 0.0}
    assert scan.classify(make_record(inspect=model([small])))["geometrie"] == []
    large = {**small, "common_mm3": 1300000.0}
    assert scan.classify(make_record(inspect=model([large])))["geometrie"] == ["sparren_im_traeger"]


def test_beam_outside_roof_and_rafter_gap_too_large():
    parts = {"TraegerVorne": {"group": "TraegerGruppe", "bbox": bbox(0, 1000, -80, 90)},
             "Sparren02": {"group": "SparrenGruppe", "bbox": bbox(700, 780)}}
    verdict = scan.classify(make_record(inspect=model(extra_parts=parts)))
    assert verdict["geometrie"] == ["sparren_abstand_zu_gross", "traeger_ausserhalb_dach"]


def test_hints_are_valid_but_reported():
    tall = model(extra_parts={"Dachplatte": {"group": "DachGruppe", "bbox": bbox(-100, 1100, -50, 150, 0, 5200)}})
    check = {"id": "kopfband_unter_lichter_hoehe", "ok": False, "meldung": "…"}
    verdict = scan.classify(make_record(inspect=tall, checks=[check], dauer_s=61.0))
    assert verdict["hinweise"] == ["gesamthoehe_ueber_5m", "kopfband_unter_lichter_hoehe", "laufzeit_lang"]
    assert verdict["gueltig"]


def test_over_production_time_limit_is_an_error():
    verdict = scan.classify(make_record(inspect=model(), dauer_s=125.0))
    assert verdict["fehler"] == ["zeitlimit_120s"]
    assert not verdict["gueltig"]


def test_failed_inspection_is_an_error():
    verdict = scan.classify(make_record(inspect={"parts": {}, "pairs": [], "error": "RuntimeError: x"}))
    assert verdict["fehler"] == ["vermessung_fehlgeschlagen"]


def test_built_but_unmeasured_model_is_not_valid():
    verdict = scan.classify(make_record(inspect=None))
    assert verdict["fehler"] == ["nicht_vermessen"]
    assert not verdict["gueltig"]


def test_resume_measures_models_left_over_from_an_aborted_run(monkeypatch, tmp_path):
    record = {**make_record({"dach_dicke": 1}), "fcstd": "carport.FCStd"}
    scan.save_records([record], tmp_path)

    def measure(records, scan_dir):
        for item in records:
            item["inspect"] = model()

    monkeypatch.setattr(scan, "inspect_models", measure)
    spec = scan.make_spec("1SP_5grad", {"dach_dicke": 1}, "raster")
    records = scan.process([spec], scan.load_records(tmp_path), BASES, tmp_path, 1)
    assert len(records) == 1
    assert scan.classify(records[0])["gueltig"]
    assert scan.load_records(tmp_path)[0]["inspect"] == model()


@pytest.mark.parametrize(("top", "expected"), [(100.5, []), (134.0, ["kopfband_ueber_traeger"])])
def test_brace_through_the_top_of_its_beam(top, expected):
    # Träger der Testmessung: Oberkante 100 mm.
    parts = {"KopfbandHintenMitteLinks": {"group": "KopfbandGruppe", "bbox": bbox(0, 100, z1=top)}}
    assert scan.classify(make_record(inspect=model(extra_parts=parts)))["geometrie"] == expected


@pytest.mark.parametrize("args", [
    ["--docs"], ["--docs", "--zero"], ["--pilot", "--zero", "--refine", "--docs"],
    ["--only", "pfosten", "--zero", "--refine", "--docs"],
])
def test_docs_needs_the_full_scan(args, tmp_path, capsys):
    with pytest.raises(SystemExit) as stop:
        scan.main([*args, "--out", str(tmp_path / "scan")])
    assert stop.value.code == 2
    assert "vollen Messung" in capsys.readouterr().err
    assert not (tmp_path / "scan").exists()


# --- Auswertung --------------------------------------------------------------------------


def points_for(values_valid):
    records = [make_record(inspect=model())]  # Basis lichte_hoehe = 2500, gültig
    for value, valid in values_valid:
        kennwerte = {"unterkante_kopfband_mm": 1 if valid else 0}
        records.append(make_record({"lichte_hoehe": value}, kennwerte=kennwerte, inspect=model()))
    return scan.alias_points(records, "1SP_5grad", "lichte_hoehe", BASES)


def test_alias_points_include_baseline_and_sort():
    points = points_for([(549, False), (3000, True)])
    assert [value for value, _ in points] == [549, 2500, 3000]


def test_limits_and_segments():
    points = points_for([(300, False), (550, False), (551, True), (5000, True)])
    assert scan.limits(points) == ("550: kopfband_im_boden", "– (nicht erreicht)")
    valid = scan.runs_of(points, lambda record: scan.classify(record)["gueltig"])
    assert scan.segments(valid) == "551–5000"


def test_compare_bounds():
    points = points_for([(300, False), (551, True)])
    assert scan.compare_bounds({"minimum": 1, "maximum": None}, points) == "YAML zu weit (300)"
    assert scan.compare_bounds({"minimum": 551, "maximum": None}, points) == "passt"
    assert scan.compare_bounds({"minimum": 551, "maximum": 1000}, points) == "YAML zu eng (2500)"


def test_refine_bisects_only_where_validity_changes():
    records = [make_record(inspect=model())]
    for value, bottom in ((300, 0), (1800, 1)):
        records.append(make_record({"lichte_hoehe": value}, kennwerte={"unterkante_kopfband_mm": bottom},
                                   inspect=model()))
    keys = [spec["key"] for spec in scan.refine_specs(records, BASES)]
    assert keys == ["1SP_5grad|lichte_hoehe=1050"]


def test_yaml_nodes_cover_all_aliases():
    nodes = scan.yaml_nodes()
    assert set(scan.GRID) == set(nodes)
    assert set(scan.GRID) == set(scan.DEPENDS_ON)
    assert [node["id"] for node in nodes["pfosten"]] == ["post_section_width", "post_section_depth"]


def test_report_renders_without_freecad(tmp_path):
    records = [make_record(inspect=model()), make_record({"lichte_hoehe": 300}, kennwerte={"unterkante_kopfband_mm": -250},
                                                         inspect=model()),
               make_record({"dachwinkel": Decimal(0)}, ok=False, errors=["build_failed"])]
    report = scan.build_report(records, BASES, scan.yaml_nodes())
    assert "| lichte_hoehe | 1SP_5grad |" in report
    assert "300: kopfband_im_boden" in report
    scan.write_csv(records, tmp_path / "scan.csv")
    assert (tmp_path / "scan.csv").read_text(encoding="utf-8").count("\n") == 4


# --- Beziehungen, Beobachtungen, Hinweise --------------------------------------------------


def relation(relation_id):
    return next(item for item in scan.RELATIONS if item["id"] == relation_id)


@pytest.mark.parametrize(("basis", "changes", "clash"), [
    # 1 SP: Achsabstand lichte_breite + pfosten; Berühren (2 · 550 = 960 + 140) ist noch keine Kollision.
    ("1SP_5grad", {"lichte_breite": 960}, False),
    ("1SP_5grad", {"lichte_breite": 952}, True),
    # 2 SP: halber Achsabstand (6200 + 140) / 2 = 3170.
    ("2SP_25grad", {"kopfband_ausladung": 1585}, False),
    ("2SP_25grad", {"kopfband_ausladung": 1593}, True),
])
def test_brace_clash_formula_matches_measured_brackets(basis, changes, clash):
    params = {**BASES[basis]["params"], **changes}
    assert relation("R2")["vorhersage"](params) is clash


def test_rafter_spacing_formula():
    # Basis 1 SP: Dachbreite 3980, 7 Sparren → (3980 − 80) / 6 = 650.
    assert scan.rafter_spacing(PARAMS_ONE) == 650
    assert relation("R3")["vorhersage"]({**PARAMS_ONE, "sparren_breite": 571}) is True
    assert relation("R3")["vorhersage"]({**PARAMS_ONE, "sparren_breite": 568}) is False


def test_consistency_reports_mismatching_runs():
    in_ground = make_record({"lichte_hoehe": 550}, kennwerte={"unterkante_kopfband_mm": 0}, inspect=model())
    wrong = make_record({"lichte_hoehe": 551}, kennwerte={"unterkante_kopfband_mm": 0}, inspect=model())
    unbuilt = make_record({"lichte_hoehe": 1}, ok=False, errors=["build_failed"])
    assert scan.consistency([in_ground, wrong, unbuilt], relation("R1")) == (1, 2, ["1SP_5grad|lichte_hoehe=551"])


RULE_IDS = ("R4", "B1", "B2", "B3", "B4")


@pytest.mark.parametrize(("changes", "broken"), [
    ({}, []),
    ({"lichte_breite": 280}, ["R4"]),
    ({"lichte_tiefe": 280}, ["R4"]),
    ({"lichte_tiefe": 281}, []),
    ({"dachwinkel": Decimal("-1")}, ["B1"]),
    ({"dachwinkel": Decimal("89.9")}, []),
    ({"dachwinkel": Decimal("90")}, ["B1"]),
    ({"dach_ueberstand": -1}, ["B2"]),
    ({"dach_ueberstand": 0}, []),
    ({"stellplaetze": 0}, ["B3"]),
    ({"stellplaetze": 3}, ["B3"]),
    ({"pfosten": 0}, ["B4"]),
    ({"dach_dicke": 0}, ["B4"]),
    ({"dach_ueberstand": -1, "stellplaetze": 3}, ["B2", "B3"]),
])
def test_rules_match_the_build_script_for_any_message_text(changes, broken):
    # Ablehnung kommt vom echten Bauskript; der Meldungstext wird ersetzt, weil er nicht zählen darf.
    errors = check_values({**PARAMS_ONE, **changes})
    assert bool(errors) is bool(broken)
    record = make_record(changes, ok=not errors, errors=[error["code"] for error in errors])
    for error in record["result"]["errors"]:
        error["meldung"] = "beliebiger Text"
    assert [rule for rule in RULE_IDS if relation(rule)["messung"](record)] == broken
    for rule in RULE_IDS:
        assert scan.consistency([record], relation(rule)) == (1, 1, [])


def test_rule_mismatch_between_formula_and_build_script_is_reported():
    # Bauskript lehnt ab, was keine Regel erklärt – und baut, was eine Regel verbietet.
    unexplained = make_record({"lichte_hoehe": 2000}, ok=False, errors=["params_invalid"])
    accepted = make_record({"dachwinkel": Decimal("90")}, inspect=model())
    other_error = make_record({"lichte_hoehe": 1800}, ok=False, errors=["build_failed"])
    records = [unexplained, accepted, other_error]
    assert scan.consistency(records, relation("B1")) == (1, 3, [unexplained["key"], accepted["key"]])
    assert scan.consistency(records, relation("B2")) == (2, 3, [unexplained["key"]])


def test_only_technical_lists_aliases_without_any_invalid_run():
    records = [make_record(inspect=model()),
               make_record({"dach_dicke": 1}, inspect=model()),
               make_record({"pfosten": 0}, ok=False, errors=["params_invalid"])]
    technical = scan.only_technical(records)
    assert "dach_dicke" in technical
    assert "pfosten" not in technical
    assert "sparren_hoehe" not in technical  # gar nicht getestet


def test_brace_hint_is_left_out_of_the_table_column():
    check = {"id": "kopfband_unter_lichter_hoehe", "ok": False, "meldung": "…"}
    points = [(2500, make_record(inspect=model(), checks=[check]))]
    assert scan.hint_text(points) == "–"
    assert "1 von 1 gültigen" in scan.brace_hint_note([points[0][1]])


def test_parking_spaces_too_wide_is_covered_by_supported_values():
    nodes = scan.yaml_nodes()["stellplaetze"]
    points = [(1, make_record({"stellplaetze": 1}, inspect=model())),
              (3, make_record({"stellplaetze": 3}, ok=False, errors=["params_invalid"]))]
    verdict = scan.bounds_verdict(nodes, nodes[0]["bounds"], points)
    assert verdict == "YAML zu weit (3) – durch cad_supported_values [1, 2] schon abgedeckt"


def test_edge_rafters_beside_the_beam():
    pair = {"kind": "sparren_traeger", "a": "SparrenRand", "b": "TraegerVorne", "common_mm3": 0.0, "dist_mm": 170.0}
    parts = {"SparrenRand": {"group": "SparrenGruppe", "bbox": bbox(-250, -170)}}
    edge, rafters, gap = scan._edge_rafters(make_record(inspect=model([pair], extra_parts=parts)))
    assert (edge, len(rafters), gap) == (["SparrenRand"], 3, 170)
