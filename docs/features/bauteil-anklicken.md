# Bauteil anklicken und ändern

Auftrag für Claude Code. Zielbilder: `bilder/klick-zielbild-hell.png`, `klick-zielbild-dunkel.png`, `klick-zielbild-handy.png`. Sie zeigen den Carport. Der KI-Text darin ist ein Beispiel.

## Ziel

Man klickt in der 3D-Ansicht auf ein Bauteil und sagt in eigenen Worten, was sich ändern soll. Beim Carport entscheidet die KI, ob der Fragebogen den Wunsch abdeckt oder ob daraus ein neues freies Modell wird.

## Was der Zimmerer danach kann

- Ein Bauteil anklicken, antippen oder aus einer Liste wählen. Es wird farbig, und Name, Querschnitt, Länge und Material erscheinen.
- Verdeckende Teile ausblenden, zum Beispiel die Dachplatte über den Sparren.
- **Carport:** einen Wunsch schreiben. „Mach den Winkel steiler“ am Sparren ändert die Dachneigung und damit alle Sparren und die Dachplatte.
- **Carport, spezieller Wunsch:** „Nur dieser Sparren soll 50 cm länger sein“ legt ein neues freies Modell an, das mit dem Carport beginnt und die Änderung enthält. Der Carport bleibt, wie er ist.
- **Freies Modell:** Änderungen schreiben oder Querschnitt, Material und Löschen direkt eintragen, ohne KI.
- Sehen, was sich geändert hat. Beim Carport mit „Rückgängig“.

## Entscheidungen

1. **Das GLB ist nur die Anzeige.** Der Klick bestimmt, welches Bauteil gemeint ist. Geändert werden Antworten oder Bauteilliste, danach baut FreeCAD neu.
2. **Beim Carport entscheidet die KI, wie die Änderung passt.** Der Nutzer wählt nicht zwischen „nur dieses“ und „alle“. Unser Code prüft jede Entscheidung mit den vorhandenen Regeln, bevor etwas gespeichert wird.
3. **Die KI darf auch die nicht gefragten Werte ändern** (Sparren, Sparrenabstand, Kopfbänder, Dachplatte). Diese sieben Werte stehen in der Vorlage mit `asked: false`. Sonst würde schon „alle Sparren 100 × 200“ ein freies Modell erzwingen. Der Fragebogen fragt sie weiterhin nicht ab. Das beantwortet Punkt 6 der offenen Punkte in `docs/schnittstellen.md`.
4. **Den Carport rechnet unser Code in eine Bauteilliste um, nicht die KI.** Er liest sie aus dem gebauten Modell.
5. **Der Weg geht nur in eine Richtung.** Aus einem freien Modell wird kein Carport-Fragebogen.
6. Keine neuen Abhängigkeiten.

## Ablauf (Git)

1. `git fetch`, Branch `feature/bauteil-anklicken` von `origin/main`. Diesen Steckbrief und die drei Zielbilder als ersten Commit aufnehmen.
2. Ein Commit je Paket, vor jedem Commit alle Tests, möglichst mit FreeCAD (`TIMBERTALK_FREECADCMD`).
3. Nur diesen Branch pushen. Kein Merge, kein Pull Request, kein Force-Push.
4. `backend/.env` nicht öffnen, nicht ausgeben und nicht ändern. Keinen echten KI-Aufruf machen.

## Paket 1: Bauteile unterscheidbar machen (`cad/`)

### Material je Bauteil im GLB

Heute teilen sich alle Bauteile ein Standardmaterial. `materialFromPoint` liefert dann für jeden Treffer dasselbe Ergebnis (geprüft). Nach dem Export ergänzt `export_glb.py` deshalb im JSON-Teil der Datei je Bauteil ein eigenes Material:

- Ein Material je Mesh-Knoten, in derselben Reihenfolge wie die exportierten Bauteile. Alle Primitive des Meshs verweisen darauf. **Der Index des Materials ist der Index des Bauteils.** Namen sind dafür zu unsicher, FreeCAD ändert doppelte Beschriftungen.
- `pbrMetallicRoughness`: Holzfarbe `[0.42, 0.24, 0.11, 1]`, `metallicFactor` 0, `roughnessFactor` 0.85. Das ersetzt das Grau.
- JSON-Teil mit Leerzeichen auf ein Vielfaches von 4 Byte auffüllen, beide Längen im Kopf anpassen. `_validate_glb` läuft danach und prüft zusätzlich die Zahl der Materialien.

### Bauteilliste in `result.json`

Beide Bauskripte schreiben ein neues Feld `parts` in `result.json`: die Bauteile des gebauten Modells im Format der freien Modelle, in derselben Reihenfolge wie im GLB. Dazu je Teil `laenge_mm`.

- **Freies Modell:** Die Reihenfolge im GLB folgt den Gruppen, nicht der Bauteilliste. Den Namen aus der Bauteilliste als eigene Eigenschaft an der Box speichern und von dort lesen, nicht aus `Label`.
- **Carport:** aus Lage und Kanten der Box umrechnen. Geprüft mit FreeCAD 1.1.3 an vier Carports (1 und 2 Stellplätze, 0°, 5°, 25°, 60°): Das nachgebaute Modell weicht höchstens 0,5 mm ab.

```python
def box_as_part(obj, kind, material):
    q1, q2, run = EDGES[kind]                      # aus read_bom.py
    turn = obj.Placement.Rotation
    axis = {e: tuple(turn.multVec(App.Vector(*v))) for e, v in EDGE_AXES.items()}  # Length=X, Width=Y, Height=Z
    size = {e: _value(getattr(obj, e)) for e in EDGE_AXES}
    centre = obj.Placement.multVec(App.Vector(size["Length"] / 2, size["Width"] / 2, size["Height"] / 2))
    ex = axis[run]                                 # Richtung der Länge; umdrehen, wenn sie nach unten,
                                                   # bei waagerechten Teilen nach links oder vorne zeigt
    start = [round_mm(c - size[run] / 2 * e) for c, e in zip(centre, ex)]
    ende = [round_mm(c + size[run] / 2 * e) for c, e in zip(centre, ex)]
    _, _, ey, _ = build_parts.part_axes(start, ende)
    # Breite ist die Querschnittskante, die parallel zu ey liegt, Höhe die andere. drehung_grad = 0.
    # Ist keine der beiden parallel (Toleranz 0,001): Fehler, nicht raten.
```

- **Grenze anheben:** Die Dachplatte ist bis 6980 mm breit, `MAX_SECTION_MM` erlaubt nur 2000. Auf 30000 setzen, auch in `systemtext.md` und in der Doku.
- `parts` ist beim Lesen alter Bauten optional. Fehlt es, bleibt das Modell sichtbar, und statt der Auswahl steht dort „Bitte bauen Sie das Modell einmal neu, um Bauteile auszuwählen.“ Bei freien Modellen gilt ein Bau ohne `parts` in `build_design` als nicht fertig, sonst gäbe `POST …/build` weiter die alten Dateien zurück.

## Paket 2: Änderungen am Carport (`features/designs/`)

### Ablauf von `POST /designs/{id}/changes`

Eingabe `{text, model, teil}`. `teil` ist der Name eines Bauteils aus dem aktuellen Bau oder `null`. Voraussetzung ist ein vollständiger, erfolgreich gebauter Entwurf (409 `not_built`). Unbekanntes Bauteil: 422 `part_unknown`. Text 1 bis 4000 Zeichen wie beim freien Modell.

1. KI fragen (Paket 3).
2. Entscheidung prüfen und ausführen:

| `entscheidung` | Was der Code tut |
|---|---|
| `fragebogen` | Werte prüfen, speichern, alte und neue Werte zurückgeben. Gebaut wird danach über das vorhandene `POST …/build`. |
| `freies_modell` | Neues freies Modell anlegen: `parts` des Carports als erste Version, Verweis auf den Entwurf. Antwort enthält die Nummer. Der Carport bleibt unverändert. |
| `rueckfrage` | Nur den Text zurückgeben. |

3. Den Vorgang speichern.

### Werte prüfen

Alle neuen Werte zusammen mit den übrigen Antworten erst probeweise durch `evaluate()` schicken, dann speichern.

- **Nicht gefragte Werte einzeln mit `check_value()` prüfen.** `evaluate()` meldet dort keine Fehler und nimmt bei `-5` still den Standardwert (geprüft).
- Danach zusätzlich `build_carport.check_values()` mit den fertigen Parametern, damit unmögliche Maße vor dem Speichern auffallen.
- Fehler und `cad_not_supported` gehen als Text zurück an die KI, höchstens zwei Korrekturen. So wählt sie bei einem Satteldach das freie Modell. Auch die beiden Pfostenmaße muss sie gemeinsam ändern, das meldet dieselbe Prüfung.
- Ausnahme `confirmation_required`: speichern, aber nie selbst bestätigen. Bestehende Bestätigungen geänderter Werte verfallen. Die Oberfläche zeigt dann das vorhandene Kästchen am Feld und baut erst danach.
- Ändert sich nichts, zählt das als ungültige Antwort.
- Hat sich der Entwurf während des KI-Aufrufs geändert (`updated_at`): 409 `design_changed`, nichts speichern.

### Speichern

- Quelle `SOURCE_AI = "ai"`, im Modell schon angekündigt.
- **`put_answers` anpassen:** Es kennt heute nur Zeilen mit Quelle `user`. Eine gefragte Antwort mit Quelle `ai` würde beim nächsten Speichern ein zweites Mal eingefügt und an der Eindeutigkeit scheitern. Entscheidend muss `asked` sein, nicht die Quelle. Dasselbe gilt für die Aufteilung in `answers` und `fixed_values` in `design_response`.
- Speichert der Nutzer das Formular, bleiben geänderte nicht gefragte Werte erhalten. Die Meldung `not_asked` nennt den geltenden Wert, nicht den Standardwert.

### Rückgängig

`POST /designs/{id}/changes/undo` stellt die Werte vor der letzten Änderung wieder her. Das geht nur, wenn der Entwurf seitdem gleich geblieben ist, sonst 409 `design_changed`. Bestätigungen kommen mit zurück. `GET /designs/{id}` nennt die letzte Änderung und ob sie rückgängig gemacht werden kann.

### Datenbank: `0003_aenderungen.sql`

- `cad_design_change`: `id`, `design_pk` (`ON DELETE CASCADE`), `text`, `part_name`, `decision`, `message`, `before_json`, `after_json` (nur geänderte Knoten mit Wert, Quelle, Bestätigung), `ai_design_pk`, `model_id`, `input_tokens`, `output_tokens`, `created_at`, `undone_at`
- `cad_ai_design` bekommt `source_design_pk` (Verweis auf `cad_design`, darf leer sein)

## Paket 3: Entscheidung der KI (`features/assistant/`)

`asking.ask()` und die beiden Aufrufe in `providers.py` für ein zweites Paar aus Systemtext, Schema und Prüfung öffnen. Fehlercodes, Zeitlimit und Korrekturschleife bleiben gemeinsam. Keine zweite Anbindung bauen.

### Antwortformat

```json
{
  "entscheidung": "fragebogen",
  "nachricht": "Der Winkel gilt für alle Sparren und die Dachplatte. Die Dachneigung ist jetzt 10°.",
  "werte": [{"knoten": "roof_pitch", "wert": "10"}]
}
```

- `wert` ist immer Text und wird mit `coerce_value` umgewandelt. `werte` ist nur bei `fragebogen` gefüllt.
- Gleiche Schema-Regeln wie bisher: alle Felder Pflicht, `additionalProperties: false`, keine Grenzen im Schema. `entscheidung` als `enum`.

### Was die KI bekommt

- Wunsch und angeklicktes Bauteil mit Art, Querschnitt, Länge und Material.
- Stückliste und Kennwerte des aktuellen Baus.
- Alle Knoten **aus der Datenbank**: `id`, Begriff, Frage, Einheit, Auswahl mit `cad_supported`, aktueller Wert, sichtbar ja/nein. Knoten-Namen und Fragen nie in den Systemtext schreiben.
- Die letzten 10 Änderungen dieses Entwurfs als Verlauf, als Paare aus Nutzer und Antwort.

### Systemtext `systemtext_carport.md`

- Zuerst prüfen, ob ein Wert des Fragebogens den Wunsch erfüllt. Ein Wert wirkt immer auf den ganzen Carport.
- Das angeklickte Bauteil zeigt, worum es geht. Es bedeutet nicht, dass nur dieses Teil gemeint ist. Winkel, Querschnitt und Abstand eines Sparrens gelten für alle Sparren.
- `freies_modell` nur, wenn kein Wert den Wunsch erfüllt: ausdrücklich nur ein Teil oder einige Teile einer Art, Teile hinzufügen oder entfernen, Formen, die das CAD-Modell nicht baut, verschiedene Maße innerhalb einer Art.
- Ist beides möglich, den Fragebogen nehmen und in `nachricht` sagen, was sich mitändert.
- Fehlt ein Wert („etwas steiler“), sinnvoll annehmen und nennen. Nur bei echter Unklarheit `rueckfrage`, zum Beispiel bei „Sparren länger“: Das geht über Dachüberstand oder Tiefe.
- Keine Aussage zur Tragfähigkeit.

Beispiele im Systemtext mit erfundenen Knoten beschriften, damit sie nicht mit der Datenbank auseinanderlaufen.

## Paket 4: Änderungen am freien Modell

- `POST /ai/designs/{id}/messages` nimmt zusätzlich `teil` an. Name und Daten des Bauteils stehen dann in der Nachricht an die KI, im Gespräch steht „Zu Sparren 3: …“. Unbekanntes Bauteil: 422 `part_unknown`.
- `systemtext.md` ergänzen: Winkel, Querschnitt und Material gelten für alle Teile derselben Bauteilart, außer der Nutzer meint ausdrücklich nur eines. Alle anderen Teile unverändert zurückgeben.
- **Direkt ändern ohne KI:** `POST /ai/designs/{id}/edits` mit `{teil, umfang: "teil"|"bauteilart", breite_mm, hoehe_mm, material, loeschen}`, nicht genannte Felder bleiben. Das ergibt eine neue Version mit 0 Token.
  - Ändert sich die Höhe eines liegenden oder schrägen Teils, bleibt die Unterkante liegen: `start` und `ende` um die halbe Differenz entlang der Höhenachse aus `part_axes()` verschieben. Senkrechte Teile bleiben mittig.
  - Danach `part_problems()`. Das letzte Bauteil lässt sich nicht löschen.
- **Immer Paare speichern:** Übernahme aus dem Carport und direkte Änderungen legen je eine Nutzer- und eine Antwortzeile an („Carport-Entwurf #4 als freies Modell übernommen.“). Sonst beginnt der Verlauf für die KI mit einer Antwort, und das lehnen Anbieter ab.
- **Vergleich:** Je Version meldet der Code, was sich zur vorigen geändert hat (nach `name`): geänderte, neue und entfernte Teile, höchstens 10 Namen, danach „und n weitere“. Die KI-Nachricht allein genügt dafür nicht.
- Die Übernahme zählt nicht als KI-Antwort. `model_id` bleibt leer, die Oberfläche schreibt „TimberTalk“ statt eines KI-Namens.

## Paket 5: Oberfläche

### Auswählen

- `disable-tap` an `<model-viewer>` setzen. Sonst verschiebt ein Klick die Kamera, und der nächste Klick trifft daneben (nachgestellt).
- Klick über `pointerdown` und `click`: Bei mehr als 5 Pixel Bewegung war es Drehen, dann nichts auswählen. `materialFromPoint(clientX, clientY)` liefert das Material, dessen Index das Bauteil. Klick ins Leere hebt die Auswahl auf.
- Auswahl färben: `setBaseColorFactor([0.9, 0.2, 0.02, 1])` und `setEmissiveFactor([0.25, 0.05, 0])`, vorher das alte Teil zurücksetzen. Der Name steht immer auch als Text da.
- Liste „Bauteil“ mit allen Teilen. Sie ist der Weg für Tastatur und Bildschirmleser und bleibt mit der 3D-Ansicht gleich.
- Beim Demo-Modell gibt es keine Auswahl.

### Ausblenden

Die Dachplatte verdeckt die Sparren fast ganz, von oben sind sie kaum zu treffen. Durchsichtig machen hilft nicht, die Platte fängt den Klick weiter ab (geprüft). Was funktioniert: im Browser das GLB ohne diese Knoten neu zusammensetzen (nur der JSON-Teil ändert sich: Index aus `children` und `nodes` entfernen, Längen anpassen) und als neue Blob-Adresse laden. Die Materialien und ihre Indizes bleiben dabei gleich. Blickwinkel vor dem Laden merken und danach wieder setzen.

Knopf „Sparren ausblenden“ blendet die Bauteilart der Auswahl aus, „Alles einblenden“ setzt zurück. Daneben steht, was ausgeblendet ist. Stückliste und Downloads bleiben vollständig.

### Ändern

- Ein gemeinsames Feld unter der 3D-Ansicht für beide Bereiche, wie in den Zielbildern. Beim freien Modell zusätzlich die Felder für Breite, Höhe, Material, der Umfang „nur dieses Teil“ oder „alle …“ und „Löschen“.
- Die Wahl der KI gilt für beide Bereiche. Ohne Schlüssel ist „Ändern“ gesperrt mit Hinweis. Auswählen, Ausblenden und direkte Änderungen gehen trotzdem.
- Der Datenschutz-Hinweis steht auch hier.
- **Fragebogen geändert:** neue Werte ins Formular übernehmen, automatisch bauen, „Geändert: Dachneigung 5° → 10°“ mit „Rückgängig“ zeigen. Geänderte nicht gefragte Werte stehen unter dem Formular („Sparrenhöhe 200 mm, Standard 160 mm“).
- **Freies Modell nötig:** in den Bereich „Freies Modell mit KI“ wechseln, Hinweis „Aus Carport-Entwurf #4 übernommen. Der Carport ist unverändert.“, dann denselben Text mit demselben Bauteil an `/ai/designs/{neu}/messages` schicken und bauen. Scheitert dieser Aufruf, bleiben das übernommene Modell und der Text im Feld erhalten. Stellt die KI nur eine Rückfrage, wird das übernommene Modell trotzdem gebaut.
- Ungespeicherte Eingaben im Fragebogen: „Ändern“ sperren mit „Bitte erst speichern und bauen“. Sonst gehen Eingaben verloren.
- Nach einem neuen Bau bleibt die Auswahl, wenn es das Bauteil noch gibt.
- Texte der KI und Bauteilnamen nur über `textContent`.

## Paket 6: Doku

`docs/schnittstellen.md` (Feld `parts`, Materialien im GLB, neue Endpunkte und Fehlercodes, offener Punkt 6), `README.md`, `CLAUDE.md` (Regel zum Fragebogen: Die KI darf auf ausdrücklichen Wunsch auch nicht gefragte Knoten ändern) und dieser Steckbrief mit „Umgesetzt“ und Abweichungen.

## Tests

Kein Test erreicht eine echte KI. Vorhandene Fixtures und den lokalen Testserver weiterverwenden.

- GLB: ein Material je Bauteil, richtige Reihenfolge, gültige Längen, bei beiden Modellarten.
- Mit FreeCAD: Carport mit 1 und 2 Stellplätzen in Bauteilliste umrechnen und nachbauen. Außenmaße höchstens 1 mm daneben, gleiche Zahl je Bauteilart.
- Carport: Winkel ändert `roof_pitch`; „alle Sparren 100 × 200“ ändert zwei nicht gefragte Werte und kommt im Bau an; danach das Formular speichern geht ohne Fehler und behält beide Werte.
- Ungültige KI-Werte: unbekannter Knoten, `-5` bei einem nicht gefragten Wert, nur ein Pfostenmaß, Satteldach, unveränderter Wert. Jeweils Korrektur, am Ende nichts gespeichert, wenn es ungültig bleibt.
- 2 Stellplätze: neue Innenbreite verlangt die Bestätigung.
- Freies Modell aus Carport: Carport unverändert, erste Version gleich den Bauteilen, Verlauf beginnt mit einer Nutzernachricht.
- Rückgängig, zweimal rückgängig, rückgängig nach weiterer Änderung.
- Direkte Änderung: ein Teil, alle einer Art, Unterkante bleibt bei schrägen Sparren, Löschen, letztes Teil.
- Alte Bauten ohne `parts` lassen sich weiter anzeigen.
- Die vorhandenen 486 Tests bleiben grün. Angepasst werden darf nur, was sich hier bewusst ändert.

## Abnahme

- [x] Jedes Bauteil beider Demo-Fälle lässt sich wählen, die Sparren nach Ausblenden der Dachplatte auch per Klick.
- [x] Drehen und Zoomen wählt nichts aus und ändert keine Auswahl.
- [x] Mit Test-KI: Winkel am Sparren ändert den ganzen Carport, „nur dieser Sparren“ erzeugt ein freies Modell, der Carport bleibt.
- [x] „Rückgängig“ stellt den vorigen Stand her.
- [x] Freies Modell: direkte Änderung ohne Schlüssel möglich.
- [x] Alles auch nur mit der Tastatur bedienbar.
- [x] Hell, dunkel und 375 px breit wie in den Zielbildern, ohne seitliches Scrollen.
- [x] Alle Tests grün, auch ohne FreeCAD.

Haken gesetzt am 28.12.2026 (Linux, Firefox ohne Fenster, FreeCAD als Snap, 573 Tests, KI nur als lokaler Testserver). Nicht geprüft: echte KI, Chrome, Safari, echtes Handy, Bildschirmleser.

## Nicht dabei

- Bauteile mit der Maus verschieben oder ziehen, mehrere gleichzeitig wählen.
- Rückgängig beim freien Modell. Frühere Versionen bleiben gespeichert.
- Neue Fragen im Fragebogen, Satteldach im Carport-Modell, Statik.
- Verbindung zu Team A und Spracheingabe.

## Was nur Menschen erledigen

- Mit echtem Schlüssel prüfen, ob die KI richtig entscheidet: Winkel, Querschnitt, „nur dieser“, Teil entfernen, „Sparren länger“, Satteldach. Danach `systemtext_carport.md` nachschärfen.
- Klicken auf einem echten Handy testen.
- Mit dem CAD-Team klären, ob die sieben nicht gefragten Werte per KI änderbar sein sollen.

## Neues Konzept fürs Team

Die KI entscheidet über den Weg, aber nicht darüber, was gilt. Sie sagt „Dachneigung 10°“ oder „das passt nicht in den Fragebogen“. Ob der Wert erlaubt ist, prüfen dieselben Regeln wie beim Ausfüllen von Hand.

## Umgesetzt

Alle sechs Pakete sind gebaut. Einstiege: `cad/export_glb.py` (`add_materials`), `cad/read_bom.py` und `cad/read_parts.py` (`list_parts`), `features/designs/changes.py` (Werte prüfen, speichern, zurücknehmen) und `deciding.py` (Ablauf von `POST …/changes`), `features/assistant/decision.py` (Antwortformat), `systemtext_carport.md` und `editing.py` (direkte Änderung, Vergleich), `frontend/bauteile.js` und `frontend/glb.js`.

### Abweichungen und Ergänzungen

1. **Zusätzlicher Fehlercode** `edit_invalid` (direkte Änderung). Lässt sich `parts` nicht aus dem Modell lesen, ist das `export_failed`.
2. **Zusätzliche Felder der API**: `changed_fixed_values`, `last_change`, `source_design_id`, `difference`. Die Oberfläche braucht sie für die beschriebenen Texte.
3. **Alter Carport-Bau ohne `parts`**: Eine Änderung antwortet mit `409 not_built` und bittet um einen neuen Bau.
4. **„Rückgängig“ geht eine Stufe zurück.** Danach ist es weg. Bestätigt oder speichert der Nutzer nach einer Änderung andere Werte, geht es ebenfalls nicht mehr.
5. **Sehr große Carports** (über 200 Bauteile oder außerhalb der Grenzen des freien Modells) können kein freies Modell werden. Die KI bekommt das als Korrektur, am Ende steht `ai_answer_invalid`.
6. **Direkte Höhenänderung**: Auf die Seite gedrehte Teile bleiben mittig, wie senkrechte.
7. **Die KI bekommt zusätzlich** je Knoten, ob er gefragt wird und welche Werte das CAD-Modell nur baut. Zurückgenommene Änderungen sind im Verlauf gekennzeichnet.
8. **Die 3D-Karte scrollt am Desktop in sich**, wenn sie höher als das Fenster ist. Sie bleibt beim Scrollen stehen, „Ändern“ wäre sonst erst am Seitenende erreichbar.
9. **Das Textfeld ist nach einer gelungenen Änderung leer.** Im Zielbild steht der Text noch da. Bei Fehlern und nach dem Wechsel ins freie Modell bleibt er bis zum Erfolg stehen.
10. **Die letzte sichtbare Bauteilart lässt sich nicht ausblenden**, die Ansicht wäre sonst leer.
11. **Nach `confirmation_required`** muss der Nutzer bestätigen, speichern und dann bauen: „Modell bauen“ ist wie bisher erst nach dem Speichern frei.
12. **Gleichzeitige Schreiber:** Änderungen warten jetzt auf einen anderen Schreiber. Beim Anlegen und Speichern von Entwürfen (`POST /designs`, `PUT …/answers`) kann SQLite dagegen weiter sofort „database is locked“ melden (500). Das war vorher schon so und ist hier nicht geändert.
13. **Angepasste Tests:** Grenze für Querschnitte (30001 statt 2001), GLB-Prüfung mit Materialien, Feld `parts` im Vertrag und in nachgestellten Bauten, `test_seed.py` (dritte Migration), `test_frontend.py` (neue Skripte).
