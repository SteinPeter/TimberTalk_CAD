"""Schreibt die vorhandene CAD-Stückliste mit FreeCADs Standardbibliothek."""

import csv
from decimal import Decimal
from pathlib import Path

FIELDS = ("bauteil", "material", "querschnitt_mm", "laenge_mm", "anzahl", "volumen_m3")
FILENAMES = {"csv": "stueckliste.csv", "pdf": "stueckliste.pdf"}


def _rows(bom):
    for part in bom:
        yield (
            part["bauteil"], part["material"], " x ".join(map(str, part["querschnitt_mm"])),
            str(part["laenge_mm"]), str(part["anzahl"]), format(Decimal(part["volumen_m3"]), ".6f"),
        )


def _pdf_string(value):
    # WinAnsi deckt die deutschen Stücklistentexte ab. Klammern und Backslash
    # müssen in PDF-Textliteralen maskiert werden.
    return value.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)").encode("cp1252")


def _write_pdf(path, rows):
    """Erzeugt eine einfache A4-Tabelle mit dem eingebauten PDF-Standardfont."""
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"",
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    pages = []
    for offset in range(0, max(1, len(rows)), 36):
        commands = [b"BT /F1 17 Tf 40 797 Td (%s) Tj ET" % _pdf_string("TimberTalk - Carport-Stückliste")]
        table = [("Bauteil", "Material", "Querschnitt mm", "Länge mm", "Anzahl", "Volumen m3")]
        table.extend(rows[offset:offset + 36])
        for index, row in enumerate(table):
            y = 765 - index * 19
            for x, value in zip((40, 130, 260, 355, 424, 476), row):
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


def export_bom(kind, directory, bom):
    """Schreibt einen Export und gibt seinen Dateinamen zurück."""
    name = FILENAMES[kind]
    path = Path(directory) / name
    rows = list(_rows(bom))
    if kind == "csv":
        with path.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream, delimiter=";")
            writer.writerow(FIELDS)
            writer.writerows((*row[:-1], row[-1].replace(".", ",")) for row in rows)
    else:
        _write_pdf(path, rows)
    return name
