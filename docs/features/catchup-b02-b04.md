# Catch-up B02–B04 – Lücken aus dem Review schließen

Steckbrief und Arbeitsauftrag in einem. Grundlage: Review vom 27.12.2026 von `main` (`0e7530c`) gegen die Aufgaben-PDFs von CAD- und Frontend-Team (02.12.2026).

## Ziel
Was nach B02, B03 und B04 noch fehlt, ist nachgeholt: sichere Zahleneingabe, Prüfung der Außenmaße, Bauen und Herunterladen im Browser, richtige Doku.

## Was der Zimmerer danach kann
- Sich bei `3.000` nicht mehr unbemerkt einen 3 mm hohen Carport einhandeln.
- Sehen, wenn der gebaute Carport breiter, tiefer oder höher ist als erlaubt.
- Das Modell per Knopf bauen, die Stückliste ansehen und alle vier Dateien herunterladen.
- Die Seite neu laden, ohne den Entwurf zu verlieren.

## Entscheidungen
- `gesamthoehe_mm` kommt in den Vertrag (Vertrag Abschnitt 5 Nr. 6 und offener Punkt 9). `job_version` bleibt `1`, weil es ein neuer optionaler Kennwert ist.
- Überschrittene Außenmaße sind ein **Hinweis** (`checks` mit `ok: false`). Sie brechen den Bau nicht ab. Geprüft wird nach dem Bau.
- Ganze Zahlen als Text dürfen weder Punkt noch Komma enthalten.

---

## Ablauf (Git)

1. Im Repo-Ordner `git status` prüfen. Erlaubt ist nur diese Datei als unversionierte Datei. Bei anderen Änderungen **anhalten und nachfragen**, nichts verwerfen oder stashen.
2. `git fetch origin`, `git switch main`, `git pull --ff-only`, `git switch -c feature/catchup`. Gibt es den Branch schon, anhalten und nachfragen.
3. In `backend/`: `uv pip install -e ".[dev]"` und `uv run pytest -rs`. Erwartet auf `0e7530c`: 324 Tests, davon 19 mit FreeCAD (einzelne laufen je nach Betriebssystem nicht). Ist der Ausgangsstand rot, anhalten und nachfragen.
4. Diese Datei als ersten Commit aufnehmen, dann **ein Commit je Paket**, in der Reihenfolge unten. Nach jedem Paket muss `uv run pytest` grün sein.
5. Am Ende `git push -u origin feature/catchup`. **Nicht** nach `main` mergen, kein Force-Push, keinen PR anlegen. Stattdessen einen fertigen PR-Text ausgeben (Änderungen, Vertragsänderungen, Testergebnis, was offen bleibt).

Es gelten die Regeln aus `CLAUDE.md`. Keine neuen Abhängigkeiten, kein Umbau nebenbei. Zeilennummern unten beziehen sich auf `0e7530c`.

---

## Paket 1 – Zahleneingabe: `3.000` ist nicht 3

**Fehler:** `coerce_value()` in `backend/timbertalk_cad/features/templates/validation.py` (ab Zeile 30) macht aus dem Text `"3.000"` die ganze Zahl `3`. Der Entwurf gilt als vollständig, im Feld steht weiter `3.000`. Bei der lichten Höhe läuft der Bau durch, mit Kopfbändern 547 mm unter dem Boden. `"3.200"` wird dagegen abgelehnt.

**Änderung**
- Bei `node_type == "integer"` und Text nur noch `[+-]?[0-9]+` annehmen (nach `strip()`), sonst `ValueError`.
- JSON-Zahlen bleiben wie bisher: `3200` und `3200.0` sind gültig, `3200.5` nicht. `number` (Dachneigung, `"5,5"`) bleibt unverändert.
- Meldung in `features/designs/rules.py` (Zeile 58): „Bitte eine ganze Zahl ohne Punkt und Komma eingeben“. Die Endung „(in Millimeter)“ bleibt.
- `docs/schnittstellen.md`, Abschnitt 3, Punkt „Typen“: klarstellen, dass `3200.0` nur als JSON-Zahl gilt und Text mit Punkt oder Komma `wrong_type` ergibt.

**Tests** in `features/designs/test_rules.py`:
- abgelehnt mit `wrong_type`: `"3.000"`, `"3,000"`, `"3200.0"`, `"3e3"`, `"3_000"`
- weiter gültig: `3200`, `3200.0`, `"3200"`, `" 3200 "`

## Paket 2 – `gesamthoehe_mm` und Prüfung der Außenmaße

**Lücke:** Die CAD-PDF verlangt den Wert (Aufgabe 4). Er wurde in `fddc6d7` nach Review-Punkt 9 in PR #5 entfernt, weil er nicht im Vertrag stand. Folge: Bei erlaubten 3000 mm Höhe wird ohne Hinweis 5506 mm hoch gebaut, bei erlaubten 6300 mm Breite 6980 mm breit.

**2a – Kennwert** (`backend/timbertalk_cad/cad/read_bom.py`)
- `read_parts()`: neben `z_min` auch `z_max` aus `shape.BoundBox.ZMax` lesen, Docstring anpassen.
- `read_kennwerte()`: `gesamthoehe_mm` = höchster Punkt aller Bauteile mit `round_mm`; ohne Bauteile `None`. Eine fehlende Dachgruppe darf keinen Absturz auslösen (Review-Punkt 3 in PR #5).
- Sollwerte, mit FreeCAD 1.1.3 gemessen: **3428** (1 Stellplatz, 5°) und **5506** (2 Stellplätze, 25°).
- `result_ok_1_stellplatz.json`: `"gesamthoehe_mm": 3428` ergänzen.
- `cad/test_read_bom.py`: Das nachgebaute Modell kennt nur `ZMin`. `shape()` und `box()` um `z_max` erweitern und der Dachplatte `3428.0` geben. Ohne das fallen 23 Tests in dieser Datei um.
- `cad/test_run_job_freecad.py`: beide Sollwerte prüfen.

**2b – Vergleich mit den Grenzen** (`backend/timbertalk_cad/features/designs/service.py`)
- Das CAD-Skript kennt die Grenzen nicht. Der Vergleich gehört deshalb ins Backend, in `build_design()` nach einem erfolgreichen `adapter.run_job()` und **vor** `write_result`, damit er gespeichert wird.
- Eine kleine Funktion hängt an `result["checks"]` je begrenztem Maß einen Eintrag `{id, ok, meldung}` an:

| Antwort | Kennwert | `id` |
|---|---|---|
| `outer_max_width` | `dachbreite_mm` | `aussenbreite_im_rahmen` |
| `outer_max_depth` | `dachtiefe_nenn_mm` | `aussentiefe_im_rahmen` |
| `outer_max_height` | `gesamthoehe_mm` | `gesamthoehe_im_rahmen` |

- Nur sichtbare Antworten zählen (das `answers`-dict in `build_design()` enthält genau diese). Ohne Grenze kein Eintrag. Genau gleich groß ist erlaubt.
- Meldung für den Zimmerer, z. B.: „Der Carport ist 5506 mm hoch, erlaubt sind höchstens 3000 mm.“
- `build_summary()`: bei Erfolg zusätzlich `kennwerte` und `checks` ausgeben, damit die Hinweise auch nach dem Neuladen da sind (für Paket 3). Alte `result.json` ohne `gesamthoehe_mm` müssen weiter lesbar sein.

**Tests** in `features/designs/test_build.py`, ohne FreeCAD mit ersetztem `adapter.run_job`: Grenze eingehalten, genau erreicht, überschritten; unbegrenzt; Grenze gespeichert, aber die Frage wieder unsichtbar. Dazu ein FreeCAD-Test: `DEMO_TWO` mit `height_limit_status: limited` und `outer_max_height: 3000` baut mit `200` und liefert `gesamthoehe_im_rahmen` mit `ok: false`.

**Vertrag** `docs/schnittstellen.md`: `gesamthoehe_mm` und die drei Prüfungen aufnehmen, `build` in `GET /designs/{id}` ergänzen, Abschnitt 5 Nr. 6 und offenen Punkt 9 als entschieden kennzeichnen.

## Paket 3 – Bauen, Stückliste und Downloads im Browser

**Lücke:** Die Abnahme von B03 verlangt vier erreichbare Downloads am Handy, B02 die Stückliste im Browser. Die API kann beides, die Oberfläche hat dafür keine Bedienung. Das echte Modell sieht bisher nur, wer den Bau über `/docs` startet.

**Änderung** in `frontend/` (reines HTML, CSS und JS wie bisher)
- Knopf **„Modell bauen“**. Nur aktiv, wenn ein Entwurf da ist, `complete` gilt und keine Warnung `cad_not_supported` vorliegt. Sonst steht der Grund daneben.
- Klick: erst `saveAnswers()`, weil der Bau den **gespeicherten** Stand nimmt. Ist der Entwurf danach nicht baubar, nicht bauen. Sonst `POST /designs/{id}/build`.
- Der Bau läuft synchron bis zu 120 s: Text „Modell wird gebaut …“ zeigen, alle Knöpfe sperren. Dafür den neuen Knopf in `busy()` aufnehmen.
- Danach das echte GLB laden, die `checks` mit `ok: false` als Hinweise zeigen und die Stückliste aus `GET /designs/{id}/bom` als Tabelle (Bauteil, Querschnitt, Länge, Anzahl, Volumen mit Dezimalkomma).
- Vier Download-Links zu `/files/{pdf|csv|fcstd|glb}`, nur bei vorhandenem Bau. Verständlich beschriftet, z. B. „Stückliste (PDF)“ und „CAD-Datei (FreeCAD)“.
- Nach geänderten und gespeicherten Antworten verschwinden Stückliste, Hinweise und Downloads, denn der Bau gehört zum alten Stand.
- Fehler `409`, `422` und `504` mit der Meldung des Backends zeigen, nicht mit einem eigenen Text.
- **Neu laden:** Entwurfsnummer als `?entwurf=<id>` in die Adresse schreiben (`history.replaceState`) und beim Start über `GET /designs/{id}` samt Antworten, Bestätigungen und Bau wiederherstellen. Gibt es den Entwurf nicht oder stammt er aus einer anderen `template_revision`, eine Meldung zeigen und normal ohne Entwurf starten.
- Texte aus der API nur über `textContent` einsetzen, wie im übrigen Code.

**Prüfen im Browser** mit laufendem Backend und FreeCAD, am Rechner und bei 375 px Breite ohne waagerechtes Scrollen:
- beide Demo-Fälle bauen, alle vier Dateien laden, Modell drehen und zoomen, Seite neu laden
- Antwort ändern und speichern: Ergebnis verschwindet, Demo-Modell erscheint wieder
- maximale Höhe 3000 mm bei zwei Stellplätzen: Hinweis erscheint

Steht kein Browser zur Verfügung, das im Abschlussbericht offen sagen und nicht als geprüft melden.

## Paket 4 – Hilfetexte für Laien

**Lücke:** In der Oberfläche stehen interne Begriffe wie „AP-2.2 v2“, „Y-Achse des v2-Modells“ und „noch mit Peter festzulegende Modellansicht“. Quelle ist `backend/timbertalk_cad/seeds/carport.yaml`.

`help_de` ersetzen (Fragen, Optionen, Grenzen und Aliase bleiben):

| Knoten | Neuer Text |
|---|---|
| `parking_spaces` | Ein Stellplatz ergibt vier Pfosten, zwei Stellplätze ergeben sechs. Mehr als zwei Stellplätze halten wir als Wunsch fest, können sie aber noch nicht bauen. |
| `inner_width` | Innen zwischen den äußeren Pfosten gemessen. Bei zwei Stellplätzen ist die gesamte Breite gemeint; der Mittelpfosten teilt sie in zwei Öffnungen. Ab zwei Stellplätzen müssen Sie die Breite ausdrücklich bestätigen. |
| `inner_clear_height` | Vom Boden bis zur Unterkante des vorderen Querträgers gemessen. Achtung: Die schrägen Kopfbänder an den Pfosten reichen tiefer herab. |
| `roof_form` | Bauen können wir bisher nur ein Pultdach. Andere Dachformen halten wir als Wunsch fest. |
| `roof_pitch` | Bitte geben Sie die Neigung immer selbst an, auch bei einem Flachdach. Wir nehmen keinen Wert an. |
| `roof_fall_direction` | Vorne ist die niedrige Seite des Carports. Bauen können wir bisher nur ein Dach, das nach vorne abfällt. |
| `post_section_depth` (neu) | Bauen können wir bisher nur quadratische Pfosten. Bitte tragen Sie dafür denselben Wert ein wie bei der ersten Abmessung. |
| `beam_section_width` | Dicke des Querträgers, von vorne nach hinten gemessen. |
| `beam_section_height` | Höhe des Querträgers, von unten nach oben gemessen. |
| `roof_overhang` | So weit ragt das Dach an allen vier Seiten waagerecht über die Außenkante der Pfosten hinaus. |

Eine geänderte YAML braucht eine neue Revision, sonst startet die App nicht. Also `template_revision` auf `0.1.0-draft.7` setzen und mitziehen:
- `docs/schnittstellen.md` (6 Stellen)
- `beispiele/job_1_…json`, `beispiele/job_2_…json`
- `beispiele/template_carport.json` aus der echten Antwort von `GET /api/cad/templates/carport` neu erzeugen
- `features/designs/test_api.py` Zeile 19 und `features/templates/test_seed.py` Zeile 27: auf `draft.7`
- **Achtung** `features/templates/test_seed.py` um Zeile 75–97: Der Test erfindet `draft.7` bereits als „neue“ Revision und kollidiert damit. Dort wird `draft.7` zur alten und `draft.8` zur neuen Revision.

## Paket 5 – Doku auf den echten Stand bringen

- **`README.md`, FreeCAD:** Die Aussagen, GLB ergebe `export_failed` und der API-Bau fordere nur drei Dateien an, sind seit B03 falsch (Zeilen 77–80). Alle vier Formate werden gebaut.
- **`README.md`, Installation:** je ein kurzer Abschnitt für Linux, Windows und macOS: installieren, `freecadcmd` finden, `TIMBERTALK_FREECADCMD` setzen, mit `--version` und `uv run pytest -m freecad` prüfen. Für Linux ist dieser Weg geprüft (FreeCAD 1.1.3, ohne Bildschirm, alle Tests grün):
  ```
  micromamba create -n freecad -c conda-forge "freecad=1.1.*"
  micromamba run -n freecad which freecadcmd   # diesen Pfad in TIMBERTALK_FREECADCMD eintragen
  ```
  Ist auf diesem Rechner FreeCAD anders installiert und funktioniert, diesen Weg ebenfalls aufnehmen. Ungeprüfte Wege nicht als geprüft beschreiben.
- **`README.md`, Frontend:** Bauen, Downloads und `?entwurf=<id>` in zwei bis drei Sätzen. „Solange noch nichts gebaut wird“ beim Demo-Modell anpassen.
- **`CLAUDE.md`:** im Ordnerbaum `export_glb.py` ergänzen und „Dateinamen legt das CAD-Team fest, z. B.:“ durch die endgültige Liste ersetzen.
- **`docs/schnittstellen.md`, Kopf:** `bom` und `files` sind keine Platzhalter mehr, B02 und B03 sind gebaut.
- **B02-Steckbrief:** „Noch nicht abgenommen/WIP“ und die Platzhalter-Hinweise aktualisieren. Das Kriterium „Prüfsumme der Vorlage“ passt nicht mehr: Das Bauskript baut das Modell neu und öffnet keine Vorlage. So vermerken.
- **B04-Steckbrief:** Die Überschrift heißt noch „B03 – Carport-Frontend“, richtig ist B04. „Das Frontend stößt selbst keinen CAD-Bau an“ gilt nach Paket 3 nicht mehr.
- Abnahmehaken in B02, B03 und hier nur setzen, wenn der Punkt in diesem Lauf wirklich geprüft wurde. Safari auf iOS und Chrome auf Android bleiben offen.

---

## Abnahme
- [x] `"3.000"` als lichte Höhe ergibt eine Meldung am Feld und `complete: false`.
- [x] `result.json` enthält `gesamthoehe_mm`: 3428 (1 Stellplatz, 5°) und 5506 (2 Stellplätze, 25°).
- [x] Zwei Stellplätze mit höchstens 3000 mm Höhe: Bau gelingt, der Hinweis ist sichtbar, auch nach dem Neuladen.
- [x] Bauen, Stückliste und alle vier Downloads gehen im Browser, auch bei 375 px Breite.
- [x] Neu laden erhält den Entwurf.
- [x] In den Hilfetexten stehen keine internen Begriffe mehr.
- [x] README, `CLAUDE.md`, Vertrag und Steckbriefe widersprechen dem Code nicht.
- [x] `uv run pytest` ist ohne FreeCAD grün, die FreeCAD-Tests laufen mit FreeCAD durch.
- [ ] `feature/catchup` ist gepusht, `main` unverändert.

Geprüft am 27.12.2026 unter Linux mit Firefox und FreeCAD 1.1.4 (Snap). Der letzte Punkt gilt erst nach dem Push und bleibt deshalb hier offen.

## Nicht dabei
- Mindesthöhe wegen der Kopfbänder und die übrigen Regeln R1–R3 aus AP-2.16: fachliche Entscheidung, offen in PR #8. Wer `3` eintippt, bekommt also weiterhin einen Bau.
- Bedeutung der lichten Höhe (offener Punkt 2), rechteckige Pfosten (offener Punkt 1), Auflager der äußeren Sparren.
- `dachtiefe_nenn_mm` ist das Nennmaß. Die schräg liegende Dachplatte ragt bei steilen Dächern etwas weiter; das wird hier nicht gemessen.
- Aufräumen alter Laufordner, KI, Anbindung an Team A.

## Was nur Menschen erledigen können
- Eine zweite Person richtet FreeCAD und die App **nur nach dem README** ein und hält das Ergebnis im PR fest (Punkt aus der CAD-PDF).
- Peter trägt das Review zu PR #6 nach. Dort steht noch „Awaiting requested review“.
- Test auf einem echten iPhone und Android-Handy (Abnahme B03).

## Neues Konzept fürs Team
- **Prüfung nach dem Bau:** Ob der Carport in die erlaubten Außenmaße passt, zeigt erst das gebaute Modell. Das CAD-Skript misst, das Backend vergleicht mit den Wünschen, die Oberfläche zeigt den Hinweis.
