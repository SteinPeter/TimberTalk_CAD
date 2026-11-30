# Schnittstellen Modul B

Stand: job_version 1, template_revision `0.1.0-draft.5`. Entwurf, gilt ab B01 als Vertrag zwischen Backend, CAD-Team und Frontend-Team.

```
Frontend ──HTTP /api/cad──▶ Backend ──job.json──▶ freecadcmd (cad/) ──result.json──▶ Backend
```

- Das **Frontend** kennt nur die HTTP-API. Es wertet keine Bedingungen aus.
- Das **Backend** prüft Antworten, baut `job.json`, startet FreeCAD als eigenen Prozess mit Zeitlimit und liest `result.json`.
- Das **CAD-Team** liest `job.json`, baut das Modell, liest die Stückliste aus den Bauteilen und schreibt `result.json`. Es kennt weder Datenbank noch Entscheidungsbaum.

Beispieldateien: [`schnittstellen/beispiele/`](schnittstellen/beispiele/). Der Test `backend/timbertalk_cad/test_contracts.py` prüft, dass sie zur YAML passen.

---

## 1. job.json (Backend → FreeCAD)

Liegt in `out_dir`. Beispiele: [`job_1_stellplatz_5grad.json`](schnittstellen/beispiele/job_1_stellplatz_5grad.json), [`job_2_stellplaetze_25grad.json`](schnittstellen/beispiele/job_2_stellplaetze_25grad.json).

| Feld | Typ | Bedeutung |
|---|---|---|
| `job_version` | int | Version dieses Formats (siehe Versionierung). Aktuell `1`. |
| `design_id` | int | Entwurf, zu dem der Auftrag gehört. Nur zur Nachverfolgung. |
| `template` | str | `template_id` aus der YAML, z. B. `"carport"`. |
| `template_revision` | str | `template_revision` der YAML, mit der die Antworten gegeben wurden. |
| `params` | object | **Alle** `cad_alias` der Vorlage, jeder genau einmal. Gefragte Werte aus den Antworten, nicht gefragte (`asked: false`) aus `default`. |
| `outputs` | list[str] | Gewünschte Dateien, Teilmenge von `fcstd`, `csv`, `pdf`, `glb`. |
| `out_dir` | str | Absoluter Pfad `…/data/designs/<id>/`. Alle Ausgaben landen hier. |

Regeln für `params`:
- Längen in mm als ganze Zahl (`int`), Winkel in Grad (`int` oder `float`), Anzahlen als `int`.
- Schlüssel sind die Aliase der FreeCAD-Tabelle `Params`. Das Bauskript schreibt sie in die Tabelle und baut neu.
- Berechnete Aliase des Makros (`aussenbreite_pfosten`, `dachbreite`, `hoehe_hinterer_pfosten` …) stehen **nicht** in `params`; sie kommen als `kennwerte` zurück.
- Die Bedienhilfen des Makros `breite_eins`, `breite_zwei`, `winkel_eins`, `winkel_zwei` stehen nicht in `params`. Das Bauskript setzt `lichte_breite` und `dachwinkel` direkt (siehe Hinweise ans CAD-Team).
- Unbekannte oder fehlende Aliase → `result.json` mit Fehler `job_invalid`, kein Bau.

| Alias | Knoten | Einheit | gefragt |
|---|---|---|---|
| `stellplaetze` | `parking_spaces` | Anzahl | ja |
| `lichte_breite` | `inner_width` | mm | ja |
| `lichte_tiefe` | `inner_depth` | mm | ja |
| `lichte_hoehe` | `inner_clear_height` | mm | ja |
| `dachwinkel` | `roof_pitch` | Grad | ja |
| `pfosten` | `post_section_width`, `post_section_depth` | mm | ja (offener Punkt 1) |
| `traeger_tiefe` | `beam_section_width` | mm | ja |
| `traeger_hoehe` | `beam_section_height` | mm | ja |
| `dach_ueberstand` | `roof_overhang` | mm | ja |
| `dach_dicke` | `roof_thickness` | mm | nein, 70 |
| `sparren_breite` | `rafter_width` | mm | nein, 80 |
| `sparren_hoehe` | `rafter_height` | mm | nein, 160 |
| `sparren_abstand_max` | `rafter_spacing_max` | mm | nein, 650 |
| `kopfband_ausladung` | `knee_brace_reach` | mm | nein, 550 |
| `kopfband_breite` | `knee_brace_width` | mm | nein, 100 |
| `kopfband_staerke` | `knee_brace_thickness` | mm | nein, 100 |

```json
{
  "job_version": 1,
  "design_id": 41,
  "template": "carport",
  "template_revision": "0.1.0-draft.5",
  "params": { "stellplaetze": 1, "lichte_breite": 3200, "lichte_tiefe": 5000, "lichte_hoehe": 2500,
              "dachwinkel": 5, "pfosten": 140, "traeger_tiefe": 140, "traeger_hoehe": 220,
              "dach_ueberstand": 250, "dach_dicke": 70, "sparren_breite": 80, "sparren_hoehe": 160,
              "sparren_abstand_max": 650, "kopfband_ausladung": 550, "kopfband_breite": 100,
              "kopfband_staerke": 100 },
  "outputs": ["fcstd", "csv", "pdf", "glb"],
  "out_dir": "/srv/timbertalk/backend/data/designs/41"
}
```

## 2. result.json (FreeCAD → Backend)

Liegt in `out_dir`. FreeCAD schreibt sie **immer**, auch im Fehlerfall. Fehlt sie nach Prozessende oder Zeitlimit, erzeugt der Adapter selbst einen Fehler (`freecad_timeout`, `freecad_failed`, `result_missing`) im gleichen Format.
Beispiele: [`result_ok_1_stellplatz.json`](schnittstellen/beispiele/result_ok_1_stellplatz.json), [`result_fehler.json`](schnittstellen/beispiele/result_fehler.json).

| Feld | Typ | Bedeutung |
|---|---|---|
| `job_version` | int | Die Version aus `job.json`, unverändert zurück. |
| `ok` | bool | `true` nur, wenn alle angeforderten Dateien geschrieben sind und `errors` leer ist. |
| `freecad_version` | str | z. B. `"1.1.0"` (aus `FreeCAD.Version()`). |
| `files` | object | Art → Dateiname relativ zu `out_dir`, nur für tatsächlich geschriebene Dateien. |
| `bom` | list | Stücklistenzeilen, gelesen aus den Bauteilen des gebauten Modells. |
| `kennwerte` | object | Berechnete Werte des Modells, Längen in mm (`int`), Volumen als Text. |
| `checks` | list | Prüfungen am Modell: `{id, ok, meldung}`. Ein `ok: false` ist ein Hinweis, kein Abbruch. |
| `errors` | list | `{code, meldung}`; `meldung` auf Deutsch, für den Zimmerer verständlich. |

Stücklistenzeile (`bom[]`), gleiche Bauteile (Bauteil, Querschnitt, Länge) sind zusammengefasst:

| Feld | Typ | Beispiel |
|---|---|---|
| `bauteil` | str | `"Pfosten"`, `"Querträger"`, `"Kopfband"`, `"Sparren"`, `"Dachplatte"` |
| `material` | str | `"Holz"`, `"Dachplatte (schematisch)"` |
| `querschnitt_mm` | [int, int] | `[140, 220]` (Breite, Höhe wie im Makro ausgelesen) |
| `laenge_mm` | int | `3480` (Rundung: offener Punkt 3) |
| `anzahl` | int | `2` |
| `volumen_m3` | str | `"0.214368"` – Summe der Zeile aus `Shape.Volume`, 6 Nachkommastellen, Punkt als Trenner. Das Backend liest es als `Decimal`. |

Fehlercodes in `errors[].code`:

| Code | Wann |
|---|---|
| `job_invalid` | `job.json` fehlt, ist kein JSON, falsche `job_version`, Alias fehlt oder unbekannt |
| `params_invalid` | Werte passen nicht zum Modell (z. B. Breite ≤ 2 × Pfosten, Stellplätze ≠ 1/2) |
| `build_failed` | Modell lässt sich nicht neu berechnen |
| `bom_mismatch` | Stückliste passt nicht zum Modell (Volumen, Bauteilanzahl, unbekannte Objekte) |
| `export_failed` | eine angeforderte Datei konnte nicht geschrieben werden |
| `freecad_timeout`, `freecad_failed`, `result_missing` | nur vom Adapter: Zeitlimit, Prozess-Absturz, keine `result.json` |

Rechenweg des Beispiels (1 Stellplatz, 5°, Formeln aus dem Makro v2):
- Höhe hinterer Pfosten = 2500 + (5000 + 140) · tan 5° = 2949,7 → 2950 mm
- Dachbreite = 3200 + 2 · 140 + 2 · 250 = 3980 mm; Sparren = ⌈(3980 − 80) / 650⌉ + 1 = 7
- Sparrenlänge = (5000 + 2 · 140 + 2 · 250) / cos 5° = 5802,1 → 5802 mm; Kopfband = 550 · √2 = 777,8 → 778 mm
- Für 2 Stellplätze / 25° ergäben sich: hinterer Pfosten 4897 mm, 12 Sparren à 6378 mm, 8 Kopfbänder, 6 Pfosten.

## 3. HTTP-API unter `/api/cad`

Alle Antworten JSON (außer Dateien). Fehler haben immer dieses Format:

```json
{ "errors": [ { "node": "inner_width", "code": "below_minimum", "meldung": "Die lichte Innenbreite muss mindestens 1 mm betragen." } ] }
```

`node` ist die Knoten-ID oder `null`, wenn der Fehler keinen Knoten betrifft. Warnungen haben dasselbe Format.

Die Bedingungen `visible_if`, `required_if`, `confirm_if` und die `plausibility_rules` wertet **nur das Backend** aus. Das Frontend zeigt die Knoten aus `visible_nodes` in der Reihenfolge von `order`.

Codes für Antwortfehler: `unknown_node`, `wrong_type`, `below_minimum`, `above_maximum`, `invalid_option`, `required_missing`, `confirmation_required`. Warnungen: Regel-ID aus `plausibility_rules` (z. B. `outer_width_below_inner`) und `cad_not_supported`.

### GET /templates/carport
Fragebogen zur Vorlage: nur gefragte Knoten, ohne Bedingungen und ohne CAD-Aliase. Vollständiges Beispiel: [`template_carport.json`](schnittstellen/beispiele/template_carport.json).

```json
200
{ "template_id": "carport", "template_revision": "0.1.0-draft.5", "status": "draft_not_accepted",
  "title": "Carport – Bedarf und Geometrie", "notice_de": "Dieser Entwurf dient …",
  "nodes": [ { "id": "parking_spaces", "order": 20, "question_de": "Wie viele Stellplätze werden benötigt?",
               "type": "integer", "unit": "count", "bounds": {"minimum": 1, "maximum": null},
               "default": null, "required": true, "cad_supported_values": [1, 2], "term_de": "Stellplätze" }, … ] }
```

### POST /designs
```json
→ { "template_id": "carport" }
201
{ "id": 41, "template_id": "carport", "template_revision": "0.1.0-draft.5",
  "answers": {}, "confirmations": [], "build": null }
```

### GET /designs/{id}
```json
200
{ "id": 41, "template_id": "carport", "template_revision": "0.1.0-draft.5",
  "answers": { "parking_spaces": 1, "inner_width": 3200, "…": "…" }, "confirmations": [],
  "build": { "status": "ok", "built_at": "2026-12-10T14:03:12Z",
             "files": ["fcstd", "csv", "pdf", "glb"], "errors": [] } }
```
`build.status`: `null` (nie gebaut), `ok`, `failed`. Fehlt der Entwurf: `404` mit `{"errors":[{"node":null,"code":"not_found","meldung":"Entwurf 41 gibt es nicht."}]}`.

### PUT /designs/{id}/answers
Ersetzt alle Antworten. `confirmations` listet Knoten, deren Wert der Nutzer ausdrücklich bestätigt hat (`confirm_if`).
```json
→ { "answers": { "intended_use": "vehicle_parking", "parking_spaces": 2, "inner_width": 6200, "roof_form": "gable" },
    "confirmations": [] }
200
{ "visible_nodes": ["intended_use", "parking_spaces", "inner_width", "inner_depth", "inner_clear_height",
                    "width_limit_status", "depth_limit_status", "height_limit_status", "roof_form",
                    "roof_pitch", "ridge_direction", "post_section_width", "post_section_depth",
                    "beam_section_width", "beam_section_height", "roof_overhang"],
  "errors": [ { "node": "inner_width", "code": "confirmation_required",
                "meldung": "Bitte bestätigen Sie die lichte Innenbreite für 2 Stellplätze." },
              { "node": "inner_depth", "code": "required_missing", "meldung": "Bitte geben Sie die lichte Innentiefe an." } ],
  "warnings": [ { "node": "roof_form", "code": "cad_not_supported",
                  "meldung": "Ein Satteldach wird erfasst, kann im CAD-Modell aber noch nicht gebaut werden." } ],
  "complete": false }
```
Antworten werden auch mit Fehlern gespeichert. `complete` ist `true`, wenn `errors` leer ist. Antworten auf unsichtbare Knoten werden ignoriert und nicht an CAD übergeben.

### POST /designs/{id}/build
Baut synchron (Zeitlimit siehe offener Punkt 5). Voraussetzung: `complete` und keine Warnung `cad_not_supported`.
```json
→ (kein Inhalt)
200
{ "ok": true, "files": ["fcstd", "csv", "pdf", "glb"],
  "kennwerte": { "dachbreite_mm": 3980, "hoehe_hinterer_pfosten_mm": 2950, "anzahl_sparren": 7, "…": "…" },
  "checks": [ { "id": "kopfband_unter_lichter_hoehe", "ok": false, "meldung": "Die Kopfbänder reichen …" } ] }
```
Fehler: `409` bei unvollständigen Antworten oder `cad_not_supported` (`errors` wie bei PUT), `422` wenn FreeCAD `ok: false` meldet (`errors` aus `result.json`, `node: null`), `504` bei `freecad_timeout`.

### GET /designs/{id}/bom
```json
200
{ "design_id": 41, "template_revision": "0.1.0-draft.5",
  "rows": [ { "bauteil": "Pfosten", "material": "Holz", "querschnitt_mm": [140, 140],
              "laenge_mm": 2500, "anzahl": 2, "volumen_m3": "0.098000" }, … ],
  "volumen_holz_m3": "0.978975", "volumen_gesamt_m3": "2.595434" }
```
Noch nicht gebaut: `404` mit Code `not_built`.

### GET /designs/{id}/files/{art}
`art` ∈ `fcstd`, `csv`, `pdf`, `glb`. Liefert die Datei als Download.

| art | Content-Type | Dateiname |
|---|---|---|
| `fcstd` | `application/octet-stream` | `carport_<id>.FCStd` |
| `csv` | `text/csv; charset=utf-8` | `stueckliste_<id>.csv` |
| `pdf` | `application/pdf` | `stueckliste_<id>.pdf` |
| `glb` | `model/gltf-binary` | `carport_<id>.glb` |

Unbekannte `art`: `404` `unknown_file_type`; noch nicht gebaut: `404` `not_built`.

## 4. Versionierung

**job_version** (ganze Zahl, Vertrag Backend ↔ CAD):
- `+1` bei jeder Änderung, die eine Seite brechen würde: Feld umbenannt, entfernt, Typ oder Einheit geändert, Bedeutung geändert.
- Kein Sprung für neue optionale Felder in `result.json` (`kennwerte`, `checks`), die das Backend ignorieren darf.
- Das CAD-Skript lehnt eine unbekannte `job_version` mit `job_invalid` ab. Erhöhung nur gemeinsam mit dem CAD-Team und mit angepassten Beispieldateien.

**template_revision** (Text, Stand des Entscheidungsbaums):
- Solange `status: draft_not_accepted`: `0.1.0-draft.N`, bei jeder Änderung an der YAML `N + 1`.
- Nach Abnahme `MAJOR.MINOR.PATCH`: PATCH für Texte (Fragen, Hilfen), MINOR für neue Knoten, Optionen oder Aliase, MAJOR für Entfernen oder Umbenennen von Knoten, Optionen oder Aliasen und für geänderte Einheiten.
- Jeder Entwurf speichert die `template_revision`, mit der er beantwortet wurde; sie geht unverändert in `job.json`.
- Ändert sich ein `cad_alias`, ändern sich auch die Beispiel-`job.json` (der Konsistenztest erzwingt das).

## 5. Hinweise ans CAD-Team (aus der Prüfung des Makros v2)

1. **`lichte_breite` und `dachwinkel` sind im Makro Formeln** (`=B2 == 2 ? B4 : B3`). Das Bauskript sollte sie direkt als Wert setzen; die Bedienhilfen `breite_eins/zwei`, `winkel_eins/zwei` entfallen im Bauskript.
2. **Das Makro prüft `B3`/`B4` statt `lichte_breite`** (`ausfuehren()`, Zeile 183). Wird nur `lichte_breite` gesetzt, rechnen Prüfung und Sparrenanzahl mit dem alten Wert. Im Bauskript `lichte_breite` lesen.
3. **Ohne Oberfläche nicht lauffähig**: `Gui.activeDocument()`, `ViewObject`, `QFileDialog` und `QMessageBox` gibt es in `freecadcmd` nicht. Der PDF-Export über `QPrinter`/`QTextDocument` braucht eine Qt-Anwendung – früh mit `freecadcmd` testen (Risiko für B02). Ebenso den GLB-Export ohne Oberfläche (B03).
4. **Speichern/Überschreiben**: Das Makro speichert die geöffnete Datei mit `doc.save()`. Im Bauskript immer `saveAs` nach `out_dir`, nie in die Vorlage.
5. Bauteilnamen in der Stückliste mit Umlauten (`Querträger`), Dateinamen ohne Variantenzusatz (`stueckliste.csv`), da jeder Entwurf einen eigenen Ordner hat.
6. Die Gesamthöhe wird nicht ausgegeben. Für die Grenze `outer_max_height` wäre ein Kennwert `gesamthoehe_mm` (höchster Punkt der Dachplatte) nötig – Vorschlag, siehe offene Punkte.

## 6. Offene Punkte

Nicht entschieden. Bis zur Entscheidung gelten die Beispiele wie oben.

1. **Pfosten quadratisch oder zwei Maße?** Die YAML fragt `post_section_width` und `post_section_depth`, das Modell kennt nur `pfosten`. Möglichkeiten: (a) ein Knoten `post_section` statt zwei, (b) Backend verlangt beide Werte gleich und meldet sonst einen Fehler, (c) CAD-Team führt `pfosten_breite`/`pfosten_tiefe` ein. Beide Knoten tragen vorläufig `cad_alias: pfosten`.
2. **Bedeutung von „lichte Höhe“.** Das Modell misst bis Unterkante vorderer Querträger. Die Kopfbänder ragen an den Pfosten `kopfband_ausladung` = 550 mm darunter (Beispiel: 1950 mm), hinten liegt der Träger höher. Die Frage in der YAML fragt aber nach der „niedrigsten Stelle“. Entscheiden: Frage anpassen oder Modell anpassen (z. B. `lichte_hoehe` bis Unterkante Kopfband). Bis dahin meldet der Check `kopfband_unter_lichter_hoehe` den Unterschied.
3. **Rundungsregel für Längen.** Die Beispiele runden kaufmännisch auf ganze mm (777,8 → 778). Alternativen: immer aufrunden (Zuschnitt), auf 10 mm aufrunden (Bestellung). Volumen bleiben ungerundet aus `Shape.Volume` (6 Stellen).
4. **Stellplätze ≠ 1/2, Flachdach als 0°-Pultdach?** `cad_supported_values: [1, 2]` und `cad_supported: false` sind neue Felder (Vorschlag). Geometrisch baut das Makro auch 0° – ob ein Flachdach als Pultdach mit 0° gebaut werden darf, ist fachlich offen.
5. **Zeitlimit und synchroner Bau.** Vorschlag 120 s, Bau synchron. Falls ein Bau länger dauert, später Job mit Statusabfrage.
6. **Vorgaben für nicht gefragte Werte.** `safety.defaults_policy: propose_only` sagt, Vorgaben sind nur Vorschläge. Die neuen Knoten mit `asked: false` übernehmen `default` ohne Rückfrage. Ist das so gewollt, oder sollen diese Werte für den Zimmerer sichtbar und änderbar sein?
7. **Wo ist „vorne“?** Im Modell liegt vorne bei y = 0 (niedrige Seite). Der Hilfetext von `roof_fall_direction` verweist auf eine noch festzulegende Modellansicht. Ist vorne die Einfahrt?
8. **Grenzen (`bounds`).** Bleiben `representation_only`, bis das CAD-Team in Woche 3 misst. Das Makro selbst verlangt bereits Breite und Tiefe > 2 × Pfosten.
9. **Kennwerte für Grenzen.** Für die Prüfung von `outer_max_width/depth/height` braucht das Backend `dachbreite_mm`, `dachtiefe_nenn_mm` und eine Gesamthöhe (noch nicht im Makro). Prüfung vor oder nach dem Bau?
