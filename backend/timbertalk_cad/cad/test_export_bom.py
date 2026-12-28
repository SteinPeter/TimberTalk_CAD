"""Freie Texte in PDF und CSV."""

import csv

from timbertalk_cad.cad import export_bom


def row(kind, material="Holz"):
    return {"bauteil": kind, "material": material, "querschnitt_mm": [80, 160], "laenge_mm": 3654, "anzahl": 1,
            "volumen_m3": "0.046771"}


def test_pdf_shortens_long_texts_and_replaces_unknown_characters(tmp_path):
    long = "Querträger mit sehr langem Namen (vorne)"
    export_bom.export_bom("pdf", tmp_path, [row(long, "木 Fichte"), row("Pfosten")], "TimberTalk - Test")
    data = (tmp_path / "stueckliste.pdf").read_bytes()
    assert b"(TimberTalk - Test)" in data
    assert long.encode("cp1252") not in data
    assert "Querträger mit".encode("cp1252") in data and "…".encode("cp1252") in data
    assert b"(? Fichte)" in data


def test_fitted_text_stays_in_column():
    for text in ("W" * 40, "i" * 40, "Ä" * 40):
        fitted = export_bom._fit(text, 84)
        assert fitted.endswith("…") and export_bom._text_width(fitted) <= 84
    assert export_bom._fit("Dachplatte (schematisch)", 124) == "Dachplatte (schematisch)"


def test_csv_keeps_full_name_and_disarms_formulas(tmp_path):
    long = "x" * 40
    export_bom.export_bom("csv", tmp_path, [row(long, '=HYPERLINK("http://a")')])
    with (tmp_path / "stueckliste.csv").open(encoding="utf-8-sig", newline="") as stream:
        line = list(csv.reader(stream, delimiter=";"))[1]
    assert line[0] == long
    assert line[1] == '\'=HYPERLINK("http://a")'
