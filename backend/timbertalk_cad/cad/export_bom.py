"""Schreibt die vorhandene CAD-Stückliste mit FreeCADs Standardbibliothek."""

import csv
import unicodedata
from decimal import Decimal
from pathlib import Path

FIELDS = ("bauteil", "material", "querschnitt_mm", "laenge_mm", "anzahl", "volumen_m3")
FILENAMES = {"csv": "stueckliste.csv", "pdf": "stueckliste.pdf"}
TITLE = "TimberTalk - Carport-Stückliste"

COLUMN_X = (40, 130, 260, 355, 424, 476)
COLUMN_GAP = 6
FONT_SIZE = 10
# Zeichenbreiten von Helvetica (1/1000 der Schriftgröße) für ASCII 32 bis 126.
HELVETICA = (
    278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278,
    556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 278, 278, 584, 584, 584, 556, 1015,
    667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667, 944,
    667, 667, 611, 278, 278, 278, 469, 556, 333,
    556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556, 556, 556, 333, 500, 278, 556, 500, 722,
    500, 500, 500, 334, 260, 334, 584,
)
# So beginnende Texte führt Excel als Formel aus.
FORMULA_START = ("=", "+", "-", "@")


def _rows(bom):
    for part in bom:
        yield (
            part["bauteil"], part["material"], " x ".join(map(str, part["querschnitt_mm"])),
            str(part["laenge_mm"]), str(part["anzahl"]), format(Decimal(part["volumen_m3"]), ".6f"),
        )


def _pdf_string(value):
    # WinAnsi deckt die deutschen Stücklistentexte ab. Klammern und Backslash
    # müssen in PDF-Textliteralen maskiert werden.
    return value.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)").encode("cp1252", errors="replace")


def _text_width(text):
    """Breite in Punkt. Umlaute sind so breit wie ihr Grundbuchstabe, Unbekanntes zählt voll."""
    total = 0
    for char in text:
        code = ord(unicodedata.normalize("NFD", char)[0])
        total += HELVETICA[code - 32] if 32 <= code <= 126 else 1000
    return total * FONT_SIZE / 1000


def _fit(text, width):
    """Text auf die Spaltenbreite kürzen; Gekürztes endet mit „…“."""
    text = text.encode("cp1252", errors="replace").decode("cp1252")
    if _text_width(text) <= width:
        return text
    while text and _text_width(text + "…") > width:
        text = text[:-1]
    return text.rstrip() + "…"


def _csv_text(text):
    """Text für Excel entschärfen: Ein Apostroph davor verhindert, dass er als Formel gilt."""
    return "'" + text if text.lstrip().startswith(FORMULA_START) else text


def _write_pdf(path, rows, title):
    """Erzeugt eine einfache A4-Tabelle mit dem eingebauten PDF-Standardfont."""
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"",
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    pages = []
    for offset in range(0, max(1, len(rows)), 36):
        commands = [b"BT /F1 17 Tf 40 797 Td (%s) Tj ET" % _pdf_string(title)]
        table = [("Bauteil", "Material", "Querschnitt mm", "Länge mm", "Anzahl", "Volumen m3")]
        table.extend(rows[offset:offset + 36])
        for index, row in enumerate(table):
            y = 765 - index * 19
            for column, (x, value) in enumerate(zip(COLUMN_X, row)):
                if column < 2:  # Bauteil und Material sind freie Texte
                    value = _fit(value, COLUMN_X[column + 1] - x - COLUMN_GAP)
                commands.append(b"BT /F1 10 Tf %d %d Td (%s) Tj ET" % (x, y, _pdf_string(value)))
        stream = b"\n".join(commands) + b"\n"
        page_id = len(objects) + 1
        pages.append(f"{page_id} 0 R")
        objects.extend((
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources "
            f"<< /Font << /F1 3 0 R >> >> /Contents {page_id + 1} 0 R >>".encode(),
            b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"endstream",
        ))
    objects[1] = f"<< /Type /Pages /Count {len(pages)} /Kids [{' '.join(pages)}] >>".encode()

    data = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for index, obj in enumerate(objects, 1):
        offsets.append(len(data))
        data.extend(b"%d 0 obj\n%s\nendobj\n" % (index, obj))
    xref = len(data)
    data.extend(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1))
    for offset in offsets:
        data.extend(b"%010d 00000 n \n" % offset)
    data.extend(b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref))
    path.write_bytes(data)


def export_bom(kind, directory, bom, title=TITLE):
    """Schreibt einen Export und gibt seinen Dateinamen zurück."""
    name = FILENAMES[kind]
    path = Path(directory) / name
    rows = list(_rows(bom))
    if kind == "csv":
        with path.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream, delimiter=";")
            writer.writerow(FIELDS)
            writer.writerows(
                (_csv_text(row[0]), _csv_text(row[1]), *row[2:-1], row[-1].replace(".", ",")) for row in rows)
    else:
        _write_pdf(path, rows, title)
    return name
