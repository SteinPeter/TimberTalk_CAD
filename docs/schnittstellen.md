# Schnittstellen Modul B

Stand: job_version 1, template_revision `0.1.0-draft.7`. Alles hier Beschriebene ist gebaut: Fragebogen, Entwürfe und Antworten mit B01, Bau, Stückliste und Downloads mit B02, GLB mit B03, das freie Modell mit KI (Abschnitt 7) mit [`features/ki-modell.md`](features/ki-modell.md), der Token-Verbrauch (Abschnitt 8) mit [`features/token-verbrauch.md`](features/token-verbrauch.md), die Prüfung der Auflager (Abschnitt 7) mit [`features/selbstchecks.md`](features/selbstchecks.md), die automatische Korrektur (Abschnitt 7) mit [`features/auto-korrektur.md`](features/auto-korrektur.md).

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
  "template_revision": "0.1.0-draft.7",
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
| `parts` | list | Bauteile des gebauten Modells im Format der freien Modelle (Abschnitt 7), dazu je Teil `laenge_mm` (int). Reihenfolge wie die Materialien im GLB. Fehlt in Bauten von vor dem 28.12.2026. |
| `kennwerte` | object | Berechnete Werte des Modells, Längen in mm (`int`), Volumen als Text. |
| `checks` | list | Prüfungen am Modell: `{id, ok, meldung}`. Ein `ok: false` ist ein Hinweis, kein Abbruch. |
| `errors` | list | `{code, meldung}`; `meldung` auf Deutsch, für den Zimmerer verständlich. |

Stücklistenzeile (`bom[]`), gleiche Bauteile (Bauteil, Querschnitt, Länge) sind zusammengefasst:

| Feld | Typ | Beispiel |
|---|---|---|
| `bauteil` | str | `"Pfosten"`, `"Querträger"`, `"Kopfband"`, `"Sparren"`, `"Dachplatte"` |
| `material` | str | `"Holz"`, `"Dachplatte (schematisch)"`; beim freien Modell der Text der KI |
| `querschnitt_mm` | [int, int] | `[140, 220]` (Breite, Höhe wie im Makro ausgelesen) |
| `laenge_mm` | int | `3480` (Rundung: offener Punkt 3) |
| `anzahl` | int | `2` |
| `volumen_m3` | str | `"0.214368"` – Summe der Zeile aus `Shape.Volume`, 6 Nachkommastellen, Punkt als Trenner. Das Backend liest es als `Decimal`. |

**GLB:** Jedes Bauteil hat ein eigenes Material. Der Index des Materials ist der Index des Bauteils in `parts`. Namen im GLB sind dafür zu unsicher, FreeCAD ändert doppelte Beschriftungen.

Zu `kennwerte`: `gesamthoehe_mm` (int) ist der höchste Punkt aller Bauteile über dem Boden, kaufmännisch gerundet (3428 bei 1 Stellplatz / 5°, 5506 bei 2 Stellplätzen / 25°). `null`, wenn das Modell keine Bauteile hat (dann ist `ok` immer `false`). Der Wert ist neu und optional, `job_version` bleibt `1`; ältere `result.json` ohne ihn bleiben lesbar.

Drei Prüfungen in `checks` ergänzt **das Backend** nach einem erfolgreichen Bau, bevor es `result.json` im Entwurfsordner speichert. Das CAD-Skript kennt die Grenzen nicht.

| `id` | verglichen wird | mit der Antwort |
|---|---|---|
| `aussenbreite_im_rahmen` | `dachbreite_mm` | `outer_max_width` |
| `aussentiefe_im_rahmen` | `dachtiefe_nenn_mm` | `outer_max_depth` |
| `gesamthoehe_im_rahmen` | `gesamthoehe_mm` | `outer_max_height` |

Einen Eintrag gibt es nur, wenn die Grenze eine zählende Antwort hat. Genau gleich groß ist erlaubt (`ok: true`). Zu groß ist ein Hinweis (`ok: false`, z. B. „Der Carport ist 5506 mm hoch, erlaubt sind höchstens 3000 mm.“), der Bau bleibt gültig.

Fehlercodes in `errors[].code`:

| Code | Wann |
|---|---|
| `job_invalid` | `job.json` fehlt, ist kein JSON, falsche `job_version`, Alias fehlt oder unbekannt |
| `params_invalid` | Werte passen nicht zum Modell (z. B. Breite ≤ 2 × Pfosten, Stellplätze ≠ 1/2) |
| `build_failed` | Modell lässt sich nicht neu berechnen |
| `bom_mismatch` | Stückliste passt nicht zum Modell (Volumen, Bauteilanzahl, unbekannte Objekte) |
| `export_failed` | eine angeforderte Datei konnte nicht geschrieben oder `parts` nicht aus dem Modell gelesen werden |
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

`node` ist die Knoten-ID oder `null`, wenn der Fehler keinen einzelnen Knoten betrifft (z. B. Plausibilitätsregeln, fehlende Datenbank). Warnungen haben dasselbe Format.
Ausnahme: Ist der Anfrage-Körper kein gültiges JSON in der erwarteten Form, antwortet FastAPI mit `422` und seinem eigenen Format `{"detail": […]}`.

Allgemeine Fehler: `503 db_missing` (Datenbank-Datei fehlt; sie wird nie angelegt), `404 template_not_found`, `404 not_found` (Entwurf).

Die Bedingungen `visible_if`, `required_if`, `confirm_if` und die `plausibility_rules` wertet **nur das Backend** aus. Das Frontend zeigt die Knoten aus `visible_nodes` in dieser Reihenfolge (nach `order` sortiert).

**Regeln der Prüfung** (`features/designs/rules.py`):
- Eine Antwort **zählt**, wenn ihr Knoten sichtbar ist, der Wert gültig ist und sie, falls `confirm_if` zutrifft, bestätigt ist. Nur zählende Antworten gehen in Bedingungen und Plausibilitätsregeln ein. Fehlt ein Wert, ist eine Bedingung nicht erfüllt.
- **Unsichtbare Knoten**: Antworten bleiben gespeichert, zählen aber nicht und erzeugen die Warnung `hidden_answer_ignored` (auch bei ungültigem Wert kein Fehler).
- **Standardwerte** gefragter Knoten sind nur Vorschläge (`defaults_policy: propose_only`); sie zählen erst, wenn das Frontend sie als Antwort mitschickt. Nicht gefragte Knoten (`asked: false`) bekommen beim Anlegen des Entwurfs ihren Standardwert mit Quelle „Standard“ und stehen in `fixed_values`.
- **Typen**: `integer` → ganze Zahl: als JSON-Zahl `3200` oder `3200.0` (nicht `3200.5`), als Text nur Ziffern mit optionalem Vorzeichen (`"3200"`). Text mit Punkt oder Komma (`"3.000"`, `"3200.0"`) ergibt `wrong_type`; `number` → Dezimalzahl, intern `Decimal` (auch `"5,5"`); `single_choice` → einer der `value` der Optionen. `true`/`false` sind keine Zahlen.
- **Grenzen** `minimum`/`maximum` gelten einschließlich; `null` = keine Grenze.
- **Operatoren** in Bedingungen: `all` (alle Teile erfüllt), `eq` (gleich `value`), `gte` (größer oder gleich `value`, nur Zahlen), `lt_node` (kleiner als der Wert von `other_node`, nur Zahlen). Andere Operatoren lehnt das Laden der YAML ab.
- `depends_on` wird nur gespeichert, nicht ausgewertet; Sichtbarkeit steuert allein `visible_if`.
- **Gemeinsamer `cad_alias`**: Haben mehrere zählende Antworten denselben `cad_alias`, aber verschiedene Werte, gibt es die Warnung `cad_not_supported` am ersten abweichenden Knoten, denn `job.json` trägt je Alias nur einen Wert. Die Meldung entsteht aus den Bezeichnungen der YAML, z. B. „Pfostenquerschnitt: 140 × 160 mm wird als Wunsch festgehalten, das CAD-Modell baut bisher nur gleiche Werte (z. B. 140 × 140 mm).“ (`node: post_section_depth`). Gleiche Werte ergeben keine Warnung. `complete` bleibt unberührt; den Bau blockiert die Warnung wie jede `cad_not_supported`.

Codes für Fehler: `unknown_node`, `not_asked` (Antwort auf nicht gefragten Knoten), `wrong_type`, `below_minimum`, `above_maximum`, `invalid_option`, `required_missing`, `confirmation_required`.
Codes für Warnungen: `cad_not_supported` (Option oder Wert nicht baubar, verschiedene Werte für einen gemeinsamen `cad_alias`), `hidden_answer_ignored` und die Regel-ID aus `plausibility_rules` (z. B. `outer_width_below_inner`, mit `node: null`).

### GET /templates/carport
Fragebogen der aktuellen Revision: nur gefragte Knoten, ohne Bedingungen und ohne CAD-Aliase. Jede Option hat `cad_supported` (`true`, wenn die YAML nichts angibt). Vollständiges Beispiel: [`template_carport.json`](schnittstellen/beispiele/template_carport.json) – ein Test stellt sicher, dass es der echten Antwort entspricht.

```json
200
{ "template_id": "carport", "template_revision": "0.1.0-draft.7", "status": "draft_not_accepted",
  "title": "Carport – Bedarf und Geometrie", "locale": "de-DE", "length_unit": "mm", "notice_de": "Dieser Entwurf dient …",
  "nodes": [ { "id": "parking_spaces", "order": 20, "question_de": "Wie viele Stellplätze werden benötigt?",
               "type": "integer", "unit": "count", "bounds": {"minimum": 1, "maximum": null},
               "default": null, "required": true, "cad_supported_values": [1, 2], "term_de": "Stellplätze" }, … ] }
```

### POST /designs
Legt einen Entwurf zur aktuellen Revision an. Antwort wie bei GET /designs/{id}.
```json
→ { "template_id": "carport" }
201
{ "id": 41, "template_id": "carport", "template_revision": "0.1.0-draft.7", "status": "draft",
  "created_at": "2026-12-01T09:00:00+00:00", "updated_at": "2026-12-01T09:00:00+00:00",
  "answers": {}, "confirmations": [],
  "fixed_values": { "roof_thickness": 70, "rafter_width": 80, "rafter_height": 160, "rafter_spacing_max": 650,
                    "knee_brace_reach": 550, "knee_brace_width": 100, "knee_brace_thickness": 100 },
  "visible_nodes": ["intended_use", "parking_spaces", "…"],
  "errors": [ { "node": "intended_use", "code": "required_missing",
                "meldung": "Bitte beantworten Sie noch: Wofür soll der Carport genutzt werden?" }, … ],
  "warnings": [], "complete": false, "build": null, "changed_fixed_values": [], "last_change": null }
```

### GET /designs/{id}
Wie POST, mit den gespeicherten Antworten und dem Prüfergebnis. Ungültig gespeicherte Werte kommen als Text zurück (z. B. `"breit"`), gültige im Typ des Knotens. Ein Entwurf wird immer gegen den Baum **seiner** `template_revision` geprüft.
```json
200
{ "id": 41, "template_id": "carport", "template_revision": "0.1.0-draft.7", "status": "draft",
  "created_at": "…", "updated_at": "…",
  "answers": { "parking_spaces": 1, "inner_width": 3200, "roof_pitch": 5, "…": "…" }, "confirmations": [],
  "fixed_values": { "roof_thickness": 70, "…": "…" },
  "visible_nodes": ["…"], "errors": [], "warnings": [], "complete": true,
  "build": null,
  "changed_fixed_values": [ { "node": "rafter_height", "term": "Sparrenhöhe", "value": "200 mm", "default": "160 mm" } ],
  "last_change": { "id": 3, "text": "Alle Sparren 200 hoch", "part": "Sparren 04", "message": "Gilt für alle Sparren.",
                   "created_at": "…", "values": [ { "term": "Sparrenhöhe", "before": "160 mm", "after": "200 mm" } ], "can_undo": true } }
```
`changed_fixed_values` nennt nicht gefragte Werte, die vom Standard abweichen, als fertige Texte. `last_change` ist die letzte Änderung am Fragebogen über `…/changes` oder `null` (auch nach „Rückgängig“); `can_undo` ist `false`, sobald der Entwurf danach geändert wurde.

`project_code` (fehlt oben im Beispiel): Code, unter dem der Uni-Server das Projekt sieht, `null` vor der ersten KI-Anfrage (Abschnitt 8). `status`: `draft` oder `confirmed` (Bestätigen kommt mit einem späteren Feature). `build` ist `null`, solange der aktuelle Antwortstand nicht gebaut ist (auch nach geänderten Antworten), sonst:
```json
{ "status": "ok", "built_at": "2026-12-27T16:00:00+00:00", "files": ["fcstd", "csv", "pdf", "glb"], "errors": [],
  "kennwerte": { "dachbreite_mm": 3980, "gesamthoehe_mm": 3428, "…": "…" },
  "checks": [ { "id": "gesamthoehe_im_rahmen", "ok": false, "meldung": "Der Carport ist 3428 mm hoch, erlaubt sind höchstens 3000 mm." } ],
  "parts": [ { "name": "Sparren 04", "bauteil": "Sparren", "laenge_mm": 5802, "…": "…" } ] }
```
`parts` kommt aus `result.json` und ist `null` bei alten Bauten. Dann bittet die Oberfläche, das Modell einmal neu zu bauen.
Nach einem gescheiterten Bau ist `status` `"failed"`, `files` leer und `errors` gefüllt; `kennwerte` und `checks` fehlen dann.

### PUT /designs/{id}/answers
Ersetzt **alle** Antworten des Nutzers (nicht gesendete werden gelöscht). `null` als Wert = keine Antwort. `confirmations` listet Knoten, deren **mitgesendeten** Wert der Nutzer ausdrücklich bestätigt (`confirm_if`); ändert sich der Wert, muss das Frontend die Bestätigung neu einholen.
```json
→ { "answers": { "intended_use": "vehicle_parking", "parking_spaces": 2, "inner_width": 6200, "roof_form": "gable",
                 "roof_fall_direction": "front" },
    "confirmations": [] }
200
{ "visible_nodes": ["intended_use", "parking_spaces", "inner_width", "inner_depth", "inner_clear_height",
                    "width_limit_status", "depth_limit_status", "height_limit_status", "roof_form",
                    "roof_pitch", "ridge_direction", "post_section_width", "post_section_depth",
                    "beam_section_width", "beam_section_height", "roof_overhang"],
  "errors": [ { "node": "inner_width", "code": "confirmation_required",
                "meldung": "Lichte Innenbreite: Bitte bestätigen Sie 6200 mm ausdrücklich." },
              { "node": "inner_depth", "code": "required_missing",
                "meldung": "Bitte beantworten Sie noch: Welche lichte Innentiefe wird benötigt?" }, … ],
  "warnings": [ { "node": "roof_form", "code": "cad_not_supported",
                  "meldung": "Dachform: „Satteldach“ wird als Wunsch festgehalten, kann im CAD-Modell aber noch nicht gebaut werden." },
                { "node": "roof_fall_direction", "code": "hidden_answer_ignored",
                  "meldung": "Gefällerichtung: Diese Antwort zählt nicht, weil die Frage bei Ihren übrigen Antworten nicht gestellt wird." } ],
  "complete": false }
```
Ungültige Werte werden gespeichert und als Fehler gemeldet. Antworten auf unbekannte oder nicht gefragte Knoten werden **nicht** gespeichert; ihr Fehler (`unknown_node`, `not_asked`) steht nur in dieser Antwort, nicht in einem späteren GET. `complete` ist `true`, wenn `errors` leer ist. Warnungen blockieren nicht.

Hat die KI nicht gefragte Werte geändert, bleiben sie beim Speichern des Formulars erhalten. `not_asked` nennt den geltenden Wert.

### POST /designs/{id}/build
Baut synchron (Zeitlimit siehe offener Punkt 5). Voraussetzung: `complete` und keine Warnung `cad_not_supported`. Seit B03 fordert der Bau FCStd, CSV, PDF und GLB an (`carport.glb`, Download unter `files/glb`).
```json
→ (kein Inhalt)
200
{ "ok": true, "files": ["fcstd", "csv", "pdf", "glb"],
  "kennwerte": { "dachbreite_mm": 3980, "hoehe_hinterer_pfosten_mm": 2950, "gesamthoehe_mm": 3428, "anzahl_sparren": 7, "…": "…" },
  "checks": [ { "id": "kopfband_unter_lichter_hoehe", "ok": false, "meldung": "Die Kopfbänder reichen …" } ] }
```
Fehler: `409` bei unvollständigen Antworten oder `cad_not_supported` (`errors` wie bei PUT), `422` wenn FreeCAD `ok: false` meldet (`errors` aus `result.json`, `node: null`), `504` bei `freecad_timeout`.
Auch ein gescheiterter GLB-Export (`export_failed`) macht den ganzen Bau ungültig: Dann liefern `…/bom` und alle `files/{art}` `404` `not_built`, selbst wenn FCStd, CSV und PDF geschrieben wurden.

### POST /designs/{id}/changes
Ändert den Carport nach einem Wunsch in eigenen Worten. Die KI entscheidet über den Weg, unser Code prüft jeden Wert mit denselben Regeln wie beim Ausfüllen von Hand. Baut nicht. Dauert bis zu 240 s.
```json
→ { "text": "Mach das Dach etwas steiler, 10 Grad.", "model": "claude-sonnet", "teil": "Sparren 04" }
200
{ "decision": "fragebogen", "message": "Der Winkel gilt für alle Sparren …",
  "values": [ { "term": "Dachneigung", "before": "5°", "after": "10°" } ],
  "ai_design_id": null, "design": { "…": "wie GET /designs/{id}" } }
```
`teil` ist ein Name aus `build.parts` oder `null`. Voraussetzung ist ein vollständiger, erfolgreich gebauter Entwurf.

| `decision` | Folge |
|---|---|
| `fragebogen` | Werte sind gespeichert (Quelle `ai`), auch nicht gefragte. Danach `POST …/build`. Verlangt ein Wert eine Bestätigung, steht `confirmation_required` in `design.errors`; der Code bestätigt nie selbst. |
| `freies_modell` | Neues freies Modell `ai_design_id` mit den Bauteilen des Carports als erster Version. Der Carport bleibt unverändert. Den Wunsch schickt das Frontend danach an `/ai/designs/{ai_design_id}/messages`. |
| `rueckfrage` | Nur `message`, nichts geändert. |

| Code | HTTP | Wann |
|---|---|---|
| `not_built` | 409 | Entwurf unvollständig, nicht gebaut oder Bau ohne `parts` |
| `design_changed` | 409 | Entwurf wurde während der Anfrage geändert, nichts gespeichert |
| `part_unknown` | 422 | Bauteil gibt es im aktuellen Bau nicht |

Dazu `text_invalid` und die `ai_…`-Codes aus Abschnitt 7.

### POST /designs/{id}/changes/undo
Stellt Werte und Bestätigungen vor der letzten Änderung wieder her. Antwort wie GET. Geht nur einmal und nur, solange der Entwurf seitdem gleich geblieben ist, sonst `409` `design_changed`. Baut nicht.

### GET /designs/{id}/bom
```json
200
{ "design_id": 41, "template_revision": "0.1.0-draft.7",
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

Unbekannte `art`: `404` `unknown_file_type`; noch nicht gebaut: `404` `not_built`. Reihenfolge der Prüfung: Entwurf (`not_found`), dann `art` (`unknown_file_type`), dann Bau (`not_built`).


## 4. Versionierung

**job_version** (ganze Zahl, Vertrag Backend ↔ CAD):
- `+1` bei jeder Änderung, die eine Seite brechen würde: Feld umbenannt, entfernt, Typ oder Einheit geändert, Bedeutung geändert.
- Kein Sprung für neue optionale Felder in `result.json` (`kennwerte`, `checks`, `parts`), die das Backend ignorieren darf.
- Das CAD-Skript lehnt eine unbekannte `job_version` mit `job_invalid` ab. Erhöhung nur gemeinsam mit dem CAD-Team und mit angepassten Beispieldateien.

**template_revision** (Text, Stand des Entscheidungsbaums):
- Solange `status: draft_not_accepted`: `0.1.0-draft.N`, bei jeder Änderung an der YAML `N + 1`.
- Nach Abnahme `MAJOR.MINOR.PATCH`: PATCH für Texte (Fragen, Hilfen), MINOR für neue Knoten, Optionen oder Aliase, MAJOR für Entfernen oder Umbenennen von Knoten, Optionen oder Aliasen und für geänderte Einheiten.
- Jeder Entwurf speichert die `template_revision`, mit der er beantwortet wurde; sie geht unverändert in `job.json`.
- Beim Start wird jede Revision als eigene Zeile in `cad_template` gespeichert (mit eigenen Knoten). Neue Revision → zusätzlich laden und als aktuell markieren; gleiche Revision, gleicher Inhalt → nichts tun; gleiche Revision, **anderer Inhalt** → der Start bricht ab mit „Bitte template_revision in der YAML erhöhen“. Kommentare in der YAML zählen nicht als Inhalt.
- Ändert sich ein `cad_alias`, ändern sich auch die Beispiel-`job.json` (der Konsistenztest erzwingt das).

## 5. Hinweise ans CAD-Team (aus der Prüfung des Makros v2)

1. **`lichte_breite` und `dachwinkel` sind im Makro Formeln** (`=B2 == 2 ? B4 : B3`). Das Bauskript sollte sie direkt als Wert setzen; die Bedienhilfen `breite_eins/zwei`, `winkel_eins/zwei` entfallen im Bauskript.
2. **Das Makro prüft `B3`/`B4` statt `lichte_breite`** (`ausfuehren()`, Zeile 183). Wird nur `lichte_breite` gesetzt, rechnen Prüfung und Sparrenanzahl mit dem alten Wert. Im Bauskript `lichte_breite` lesen.
3. **Ohne Oberfläche nicht lauffähig**: `Gui.activeDocument()`, `ViewObject`, `QFileDialog` und `QMessageBox` gibt es in `freecadcmd` nicht. Der PDF-Export über `QPrinter`/`QTextDocument` braucht eine Qt-Anwendung – früh mit `freecadcmd` testen (Risiko für B02). Ebenso den GLB-Export ohne Oberfläche (B03): geprüft mit FreeCAD 1.1.4 – `Import.export` schreibt ein GLB in Metern mit Y nach oben, aber nur, wenn jedes Bauteil vorher trianguliert wurde (`Shape.tessellate`); sonst entsteht still ein GLB ohne Geometrie.
4. **Speichern/Überschreiben**: Das Makro speichert die geöffnete Datei mit `doc.save()`. Im Bauskript immer `saveAs` nach `out_dir`, nie in die Vorlage.
5. Bauteilnamen in der Stückliste mit Umlauten (`Querträger`), Dateinamen ohne Variantenzusatz (`stueckliste.csv`), da jeder Entwurf einen eigenen Ordner hat.
6. **Entschieden (27.12.2026):** Der Kennwert `gesamthoehe_mm` (höchster Punkt aller Bauteile) gehört zum Vertrag; `cad/read_bom.py` liest ihn aus dem gebauten Modell (Abschnitt 2).

## 6. Offene Punkte

Nicht entschieden, wenn nicht anders vermerkt. Bis zur Entscheidung gelten die Beispiele wie oben.

1. **Pfosten quadratisch oder zwei Maße?** Die YAML fragt `post_section_width` und `post_section_depth`, das Modell kennt nur `pfosten`. Möglichkeiten: (a) ein Knoten `post_section` statt zwei, (b) Backend verlangt beide Werte gleich und meldet sonst einen Fehler, (c) CAD-Team führt `pfosten_breite`/`pfosten_tiefe` ein. Beide Knoten tragen vorläufig `cad_alias: pfosten`. **Bis zur Entscheidung** gilt: Sind beide Werte gleich, geht dieser Wert als `pfosten` in `job.json`. Sind sie verschieden, meldet das Backend die Warnung `cad_not_supported` an `post_section_depth` (allgemeine Regel für gemeinsame `cad_alias`, siehe Regeln der Prüfung); ein Bau wird dann abgelehnt.
2. **Bedeutung von „lichte Höhe“.** Das Modell misst bis Unterkante vorderer Querträger. Die Kopfbänder ragen an den Pfosten `kopfband_ausladung` = 550 mm darunter (Beispiel: 1950 mm), hinten liegt der Träger höher. Die Frage in der YAML fragt aber nach der „niedrigsten Stelle“. Entscheiden: Frage anpassen oder Modell anpassen (z. B. `lichte_hoehe` bis Unterkante Kopfband). Bis dahin meldet der Check `kopfband_unter_lichter_hoehe` den Unterschied.
3. **Rundungsregel für Längen.** Die Beispiele runden kaufmännisch auf ganze mm (777,8 → 778). Alternativen: immer aufrunden (Zuschnitt), auf 10 mm aufrunden (Bestellung). Volumen bleiben ungerundet aus `Shape.Volume` (6 Stellen).
4. **Stellplätze ≠ 1/2, Flachdach als 0°-Pultdach?** `cad_supported_values: [1, 2]` und `cad_supported: false` sind neue Felder (Vorschlag). Geometrisch baut das Makro auch 0° – ob ein Flachdach als Pultdach mit 0° gebaut werden darf, ist fachlich offen.
5. **Zeitlimit und synchroner Bau.** Vorschlag 120 s, Bau synchron. Falls ein Bau länger dauert, später Job mit Statusabfrage.
6. **Vorgaben für nicht gefragte Werte.** `safety.defaults_policy: propose_only` sagt, Vorgaben sind nur Vorschläge. Die neuen Knoten mit `asked: false` übernehmen `default` ohne Rückfrage. Ist das so gewollt, oder sollen diese Werte für den Zimmerer sichtbar und änderbar sein? **Entschieden (28.12.2026):** Der Fragebogen fragt sie weiterhin nicht ab. Auf ausdrücklichen Wunsch darf die KI sie ändern (`POST …/changes`). Abweichungen vom Standard stehen unter dem Formular. Das CAD-Team soll das noch bestätigen.
7. **Wo ist „vorne“?** Im Modell liegt vorne bei y = 0 (niedrige Seite). Der Hilfetext von `roof_fall_direction` nennt vorne seit draft.7 „die niedrige Seite des Carports“. Offen bleibt: Ist vorne die Einfahrt?
8. **Grenzen (`bounds`).** Bleiben `representation_only`, bis das CAD-Team in Woche 3 misst. Das Makro selbst verlangt bereits Breite und Tiefe > 2 × Pfosten.
9. **Kennwerte für Grenzen – entschieden (27.12.2026).** Das Backend prüft `outer_max_width/depth/height` **nach** dem Bau gegen `dachbreite_mm`, `dachtiefe_nenn_mm` und `gesamthoehe_mm`. Überschreitungen sind ein Hinweis in `checks`, kein Abbruch (Abschnitt 2).

## 7. Freies Modell mit KI

```
Frontend ──Text──▶ Backend ──Verlauf, Bauteile──▶ KI ──Bauteilliste (JSON)──▶ Backend (prüft)
                   Backend ──job.json mit parts──▶ freecadcmd (run_parts_job.py) ──result.json──▶ Backend
```

### Bauteil
Dasselbe Format in der Antwort der KI (`teile`) und in `job.json` (`parts`). `cad/build_parts.py`, `part_problems()`, prüft es an beiden Stellen.

| Feld | Typ | Bedeutung |
|---|---|---|
| `name` | str | Eindeutig, 1 bis 40 Zeichen, keine Steuerzeichen |
| `bauteil`, `material` | str | Wie `name`, aber nicht eindeutig. Danach wird die Stückliste zusammengefasst. |
| `breite_mm`, `hoehe_mm` | int | Querschnitt, 1 bis 30000. Liegend und schräg: Breite waagerecht, Höhe hoch. Senkrecht: Breite entlang X, Höhe entlang Y. |
| `start`, `ende` | {x, y, z} | Punkte auf der Mittelachse in mm (int), −30.000 bis 30.000, nicht gleich. X rechts, Y hinten, Z oben, Boden bei Z = 0. |
| `drehung_grad` | int | Drehung um die Mittelachse, −180 bis 180 |

Alle Felder sind Pflicht, weitere sind nicht erlaubt. Höchstens 200 Teile. Das sind technische Grenzen, keine Bauregeln.

### job.json mit `parts`
```json
{ "job_version": 1, "design_id": 4, "parts": [ { "name": "Sparren 1", "…": "…" } ],
  "outputs": ["fcstd", "csv", "pdf", "glb"], "out_dir": "/srv/timbertalk/backend/data/designs/ki-4/12" }
```
`design_id` ist hier die Nummer des freien Modells. Der Adapter startet dafür `run_parts_job.py`. Eine leere oder falsche Liste ergibt `job_invalid`.

`result.json` hat dieselbe Form wie in Abschnitt 2, mit diesen Unterschieden:
- `files`: `modell.FCStd`, `modell.glb`, `stueckliste.csv`, `stueckliste.pdf`.
- `kennwerte`: `laenge_x_mm`, `tiefe_y_mm`, `hoehe_z_mm`, `anzahl_bauteile` (int), `volumen_gesamt_m3` (Text). Kein `volumen_holz_m3`.
- `checks`: immer fünf Einträge in dieser Reihenfolge. Alle sind Hinweise, keiner bricht den Bau ab.
  - `bauteile_verbunden` (höchstens 1 mm Abstand) und `keine_durchdringung` (gemeinsames Volumen über 10 % des kleineren Teils). Reichen 40 Sekunden nicht für alle Paare, steht das in der Meldung (`ok: false`).
  - `auf_dem_boden`: Der tiefste Punkt liegt bei Z = 0 (± 2 mm).
  - `auflager`: Jedes Bauteil ist gehalten. Liegende und schräge Teile brauchen zwei getrennte Auflager oder eines über mindestens die halbe Länge, die Mitte liegt dazwischen. Stehende Teile (ab 60°) brauchen eines; ein Kopfband, das mit dem unteren Ende am Pfosten sitzt, zählt dafür nicht. Endet ein Pfosten bis zu 150 mm unter einem anderen Teil, wird das auch gemeldet.
  - `auflageflaeche`: Teile, die nur deshalb nicht gehalten sind, weil die Auflage kleiner als 20 mm ist (bei dünnen Teilen kleiner als die halbe dünnste Seite).
  - Die Grenzen stehen oben in `cad/supports.py`. Es sind technische Grenzen, keine Bauregeln. Geprüft wird die Lage, nicht die Tragfähigkeit. Scheitert die Rechnung, steht „konnte nicht geprüft werden“ in der Meldung (`ok: false`).
- `befunde`: jeder Fehler aus `checks` einzeln und ohne Obergrenze, `[{pruefung, teile, meldung}]`. `teile` sind die Namen aus der Bauteilliste, bei `keine_durchdringung` zwei, bei `auf_dem_boden` keiner. „Konnte nicht geprüft werden“ ist kein Befund. Ältere Bauten haben das Feld nicht.
- Bei schrägen Teilen ist `laenge_mm` die Länge entlang der Achse, nicht das Zuschnittmaß.
- CSV: Beginnt ein Text mit `=`, `+`, `-` oder `@`, steht ein Apostroph davor, damit Excel ihn nicht als Formel ausführt.

Das Backend ergänzt in seiner gespeicherten `result.json`:
- `built_at` und `version_created_at` (zu welcher Version der Bau gehört).
- `offen`: Meldungen der Fehler, die seit dem letzten Wunsch neu sind. `[]` = keine, `null` = nicht bestimmbar oder die Version stammt nicht von einer KI. Verglichen wird mit der letzten Fassung vor dem Wunsch, nach `pruefung` und `teile`. Fehlt deren Bau, holt `POST …/build` ihn nach und dauert dann bis zu doppelt so lange. Scheitert der Bau selbst, zählen nur `build_failed` und `bom_mismatch`.

### Endpunkte
| Endpunkt | Antwort |
|---|---|
| `GET /ai/models` | `[{id, label, available}]`, `available: false` = Schlüssel fehlt |
| `POST /ai/designs` | `201`, leeres Modell (Form wie GET) |
| `GET /ai/designs/{id}` | Verlauf, Tokensumme, Bau der neuesten Version |
| `POST /ai/designs/{id}/messages` | `{text, model, teil}` → fragt die KI und speichert, Antwort wie GET. Baut nicht. Dauert bis zu 240 s. |
| `POST /ai/designs/{id}/corrections` | `{model}` → eine Runde der automatischen Korrektur, Antwort wie GET. Baut nicht. Dauert bis zu 240 s. Bei `take_back` ohne KI. |
| `POST /ai/designs/{id}/edits` | Direkte Änderung ohne KI: `{teil, umfang, breite_mm, hoehe_mm, material, loeschen}` → neue Version mit 0 Token, Antwort wie GET. Baut nicht. |
| `POST /ai/designs/{id}/build` | Baut die neueste Version, Antwort wie `POST /designs/{id}/build`. Ist sie schon fertig gebaut, kommt der vorhandene Bau zurück. |
| `GET /ai/designs/{id}/bom` | `{design_id, rows, volumen_gesamt_m3}` |
| `GET /ai/designs/{id}/files/{art}` | `modell_<id>.FCStd`, `modell_<id>.glb`, `stueckliste_modell_<id>.csv`, `stueckliste_modell_<id>.pdf` |

```json
GET /ai/designs/4 → 200
{ "id": 4, "title": "Terrassendach 4 × 3 m", "created_at": "…", "source_design_id": null, "project_code": "K7M2Q4XD",
  "messages": [ { "id": 11, "role": "user", "text": "Terrassendach …", "model_id": null, "model_label": null, "part_count": null, "difference": null, "correction": 0 },
                { "id": 12, "role": "assistant", "text": "Terrassendach mit …", "model_id": "claude-sonnet",
                  "model_label": "Claude Sonnet 5.6", "part_count": 16, "difference": null, "correction": 0 } ],
  "input_tokens": 5184, "output_tokens": 3907, "build": null, "correction": null }
```
`part_count` ist `null` bei Nutzernachrichten und Rückfragen, sonst ist die Nachricht eine Version des Modells. `build` hat die Form aus Abschnitt 3 und ist `null`, solange die neueste Version nicht gebaut ist.

- `project_code`: wie bei `GET /designs/{id}`. Ein übernommenes Modell hat den Code seines Carports.
- `source_design_id`: Nummer des Carport-Entwurfs, aus dem das Modell übernommen wurde, sonst `null`.
- `correction` der Nachricht: Runde der automatischen Korrektur (1 oder 2), 0 = normale Nachricht. Spalte `correction` in `cad_ai_message`, Frage und Antwort einer Runde tragen dieselbe Zahl.
- `correction` des Modells: die anstehende Korrektur, sonst `null`: `{"round": 1, "max": 2, "points": ["Pfosten 4 liegt nicht richtig auf: …"], "take_back": false}`. `take_back: true` heißt: Die letzte Korrektur war schlechter, `…/corrections` holt die Fassung davor zurück. Lesen löst nie eine Korrektur aus, das tut nur die Oberfläche nach einer Nachricht an die KI.
- `difference`: was sich zur vorigen Version geändert hat, vom Code verglichen („Geändert: Sparren 3“), höchstens 10 Namen je Gruppe. `null` bei der ersten Version und ohne Bauteile.
- `model_label` ist bei Übernahme und direkter Änderung `null`, die Oberfläche schreibt „TimberTalk“.
- `teil` in `messages` ist ein Bauteilname oder `null`. Im Gespräch steht dann „Zu Sparren 3: …“.
- `edits`: `umfang` ist `teil` oder `bauteilart`. Fehlende Felder bleiben gleich. Ändert sich die Höhe eines liegenden oder schrägen Teils, bleibt seine Unterkante liegen.

### Fehlercodes
| Code | HTTP | Wann |
|---|---|---|
| `text_invalid` | 422 | Text leer, über 4000 Zeichen oder nicht speicherbar |
| `ai_unknown_model` | 422 | KI steht nicht in `ki_modelle.yaml` |
| `ai_key_missing` | 409 | Kein Schlüssel hinterlegt |
| `ai_key_rejected` | 502 | Anbieter meldet 401 oder 403, oder der Schlüssel enthält unzulässige Zeichen |
| `ai_limit` | 503 | Anbieter meldet 429 oder 402 (Guthaben leer) |
| `ai_timeout` | 504 | Keine Antwort in der verfügbaren Zeit |
| `ai_unavailable` | 502 | Nicht erreichbar, 5xx oder unlesbare Antwort |
| `ai_request_rejected` | 502 | Übrige 4xx |
| `ai_refused` | 422 | Die KI lehnt die Anfrage ab |
| `ai_too_long` | 422 | Antwort abgeschnitten, Modell zu groß |
| `ai_answer_invalid` | 422 | Auch nach höchstens zwei Korrekturen keine gültige Bauteilliste |
| `part_unknown` | 422 | Bauteil gibt es in der neuesten Version nicht |
| `edit_invalid` | 422 | Direkte Änderung ist ungültig, ändert nichts oder löscht das letzte Bauteil |
| `conversation_changed` | 409 | Das Gespräch wurde währenddessen fortgesetzt, nichts gespeichert |
| `no_parts` | 409 | Bau ohne Bauteile |
| `nothing_to_correct` | 409 | Es steht keine automatische Korrektur an |

Dazu `not_found`, `not_built`, `unknown_file_type`, `db_missing` und die Fehler des Baus wie in Abschnitt 3. Scheitert eine Anfrage, wird weder die Nachricht noch eine Antwort gespeichert.

## 8. Token-Verbrauch

TimberTalk merkt sich jeden KI-Aufruf und meldet nur diese Zahlen an den Uni-Server. Was genau hinausgeht, legt der Vertrag fest: [`schnittstelle-server.md`](schnittstelle-server.md). Der Inhalt entsteht an einer einzigen Stelle, `build_report()` in `features/usage/sending.py`.

### Tabelle `cad_ai_usage`
Eine Zeile je KI-Aufruf, auch für Korrekturen und gescheiterte Anfragen. Sie ist zugleich die Warteschlange.

| Spalte | Bedeutung |
|---|---|
| `report_id` | UUID der Meldung, ändert sich nie. Kommt eine Meldung doppelt an, zählt der Server sie nur einmal. |
| `project_code` | 8 zufällige Zeichen je Projekt, auch in `cad_design` und `cad_ai_design`. Entsteht vor der ersten KI-Anfrage. Leer nur, wenn er sich nicht speichern ließ. |
| `model` | Modellname beim Anbieter |
| `input_tokens`, `output_tokens` | Token dieses Aufrufs |
| `day` | Kalendertag am Rechner des Betriebs (`JJJJ-MM-TT`) |
| `status` | `offen`, `gesendet` oder `abgelehnt` |
| `reject_code`, `sent_at` | Grund der Ablehnung, Zeitpunkt der Übertragung |

Nicht gespeichert werden Aufrufe ohne Token (Zeitablauf, keine Verbindung). Verbrauch von vor dieser Funktion wird nicht nachgetragen.

### Endpunkte
`GET /usage`
```json
200
{ "projects": [ { "code": "W3HP6ZNA", "label": "Carport-Entwurf #4", "detail": "mit freiem Modell #9",
                  "input_tokens": 8260, "output_tokens": 2940, "open": 2, "rejected": 0 } ],
  "transfer": { "state": "wartet", "message": "Der Server ist gerade nicht erreichbar, es wird automatisch erneut versucht.",
                "open": 2, "rejected": 0, "last_sent_at": "2026-12-28T16:42:00+00:00", "active": false },
  "preview": { "version": 1, "meldungen": [ { "…": "wie im Vertrag" } ] } }
```
- `projects`: eine Zeile je Code, größte Summe zuerst. `label` und `detail` (Titel oder übernommene Modelle) bleiben im Betrieb.
- `state`: `aus` (nicht oder falsch eingerichtet), `aktuell`, `wartet`, `angehalten` (bis zum Knopf oder Neustart). `active`: Es wird gerade übertragen, die Seite sieht gleich noch einmal nach.
- `preview`: höchstens 3 offene Meldungen, sonst die zuletzt übertragene, sonst `null`. Aus derselben Funktion wie die echte Anfrage.

`POST /usage/send` stößt die Übertragung an und antwortet sofort mit `202` und `transfer`. Ohne Einrichtung `409` `usage_not_configured`.

### Übertragung
Ein Hintergrund-Thread, höchstens einer zur Zeit. Auslöser sind jeder neue Verbrauch, der Start der App und der Knopf. Bei vorübergehenden Fehlern wartet er 1, 5, 15 und dann je 60 Minuten, bei 429 nach `Retry-After` (höchstens eine Stunde). Team A ruft `sending.start_at_startup()` in seinem eigenen Start auf, wenn es den Router einbindet.
