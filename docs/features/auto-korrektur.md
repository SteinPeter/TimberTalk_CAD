# Automatische Korrektur freier Modelle

Auftrag für Claude Code. Baut auf `selbstchecks.md` auf. Zielbilder: `bilder/korrektur-zielbild-laeuft.png`, `bilder/korrektur-zielbild-fertig.png` (Beispieldaten).

## Ziel

Findet die Prüfung nach dem Bau Fehler, sieht der Nutzer sofort, dass das Modell korrigiert wird. Die Fehler gehen ohne sein Zutun an die KI zurück, höchstens zweimal.

## Was der Zimmerer danach kann

- Direkt nach dem Bau lesen, was falsch ist und dass die Korrektur läuft.
- Am Ende ein korrigiertes Modell bekommen oder eine klare Liste, was offen bleibt.
- Im Gespräch nachlesen, was geprüft und geändert wurde.

## Entscheidungen

1. **Die Meldung kommt vor der Anfrage an die KI**, nicht erst mit dem Ergebnis. Die Korrektur kann Minuten dauern.
2. **Korrigiert werden nur neue Fehler.** Verglichen wird mit der Fassung vor dem Wunsch. Ein aus dem Carport übernommenes Modell hat von Anfang an Hinweise (äußere Sparren, Kopfbänder). Wer dort nur einen Sparren ändert, will nicht, dass die KI das halbe Dach umbaut.
3. **Höchstens zwei Runden je Nachricht.** Die Grenze prüft das Backend.
4. **Nur nach einer Nachricht an die KI.** Nie beim Laden der Seite, nach einer direkten Änderung ohne KI oder nach „Modell erneut bauen“. Neuladen darf keine Token kosten.
5. **Schlechter wird es nicht.** Hat eine Korrektur mehr offene Punkte als die Fassung davor, gilt wieder die Fassung davor.
6. **Gewolltes bleibt.** Die KI darf erklären, warum ein Punkt so sein soll, zum Beispiel bei einem Balken an der Hauswand. Dann endet die Korrektur.
7. **Die Oberfläche steuert die Schritte, das Backend entscheidet sie.** Bauen und Korrigieren sind einzelne Anfragen. So braucht es weder Hintergrund-Threads noch Streaming.
8. Keine Aussage zur Tragfähigkeit, auch nicht in den Erfolgsmeldungen.

## Ablauf (Git)

1. `git fetch`, Branch `feature/auto-korrektur` von `origin/main`. Diesen Steckbrief und die zwei Zielbilder als ersten Commit aufnehmen.
2. Ein Commit je Paket, vor jedem Commit alle Tests, möglichst mit FreeCAD (`TIMBERTALK_FREECADCMD`).
3. Nur diesen Branch pushen. Kein Merge, kein Pull Request, kein Force-Push.
4. `backend/.env` nicht öffnen, nicht ausgeben und nicht ändern. Keinen echten KI-Aufruf machen und nichts an einen echten Server übertragen.

## Paket 1: Einzelne Befunde (`cad/`)

`checks` nennt höchstens 10 Teile in einem Satz. Zum Vergleichen reicht das nicht. `result.json` freier Modelle bekommt zusätzlich `befunde`:

```json
{ "pruefung": "auflager", "teile": ["Pfosten 4"], "meldung": "Pfosten 4 liegt nicht richtig auf: endet 60 mm unter Pfette 2." }
```

- Ein Eintrag je Bauteil, bei `keine_durchdringung` je Paar, bei `auf_dem_boden` einer mit leerer Liste.
- `teile` enthält die Namen aus der Bauteilliste (`Bauteilname`), nicht das Label. FreeCAD ändert doppelte Labels.
- **„Konnte nicht geprüft werden“ ist kein Befund.** Dafür kann die KI nichts.
- `checks` bleibt unverändert, in Form und Text.
- Beide entstehen aus derselben Rechnung, nicht aus zwei Durchläufen.

## Paket 2: Entscheiden und korrigieren (`features/assistant/`)

### `migrations/0005_korrektur.sql`

`cad_ai_message` bekommt `correction INTEGER NOT NULL DEFAULT 0`: 0 = normale Nachricht, 1 oder 2 = Runde. Frage und Antwort einer Runde tragen dieselbe Zahl. `test_migrations_run_once_and_match_models` nennt die Migrationen einzeln und muss angepasst werden.

### Offene Punkte

`POST …/build` berechnet sie nach dem Bau und speichert sie als `offen` in der `result.json` des Entwurfs. `GET` rechnet nichts und baut nichts.

- **Vergleichsfassung:** die letzte Fassung vor dem Wunsch. Alle Korrekturen zählen zu dem Wunsch davor, sie sind nie selbst die Vergleichsfassung.
- Ein Befund ist alt, wenn die Vergleichsfassung einen mit gleicher `pruefung` und gleichen `teile` hat. Der Text zählt nicht, dort stehen Maße.
- Ist die Vergleichsfassung noch nicht gebaut (beim übernommenen Carport der Normalfall) oder hat sie noch keine `befunde`, jetzt bauen. Aber nur, wenn die neue Fassung überhaupt Befunde hat.
- Gelingt das nicht, ist `offen` unbekannt (`null`), und es wird nicht korrigiert.
- Gescheiterter Bau: Nur `build_failed` und `bom_mismatch` sind offene Punkte. Bei `freecad_failed`, `freecad_timeout` und `export_failed` hilft keine KI.
- Datenbanksitzung während beider Bauten nicht offen halten, wie bisher.

### Wann eine Korrektur ansteht

`GET /ai/designs/{id}` und die Antworten mit demselben Aufbau bekommen `correction`:

```json
{ "round": 1, "max": 2, "points": ["Pfosten 4 …"], "take_back": false }
```

`null`, wenn eines davon zutrifft: keine offenen Punkte, zwei Runden verbraucht, die letzte Antwort hat keine Bauteile, oder die neueste Fassung stammt nicht von einer KI. Ausnahme: `take_back` ist auch nach Runde 2 möglich. Jede Nachricht nennt zusätzlich ihr `correction`.

### `POST /ai/designs/{id}/corrections` mit `{ "model": "…" }`

- Nichts zu tun: 409 `nothing_to_correct`.
- **Normal:** eine Anfrage über `asking.ask()` mit Verlauf, den offenen Punkten (höchstens 20), dem aktuellen Stand und diesen Regeln:
  - Nur diese Punkte beheben. Der Wunsch des Nutzers gilt weiter.
  - Keine Bauteile entfernen, die der Nutzer wollte. Alle übrigen Teile unverändert lassen.
  - Ist ein Punkt gewollt oder nicht zu beheben: `teile` leer lassen und es in `nachricht` kurz erklären.
- Die alten Hinweise des Modells in dieser Anfrage nicht mitschicken, sonst behebt die KI sie doch.
- Gleiche Bauteilliste wie vorher: als Antwort ohne Bauteile speichern. Sonst folgt noch eine nutzlose Runde.
- Der Titel des Modells ändert sich nicht.
- **`take_back`:** keine KI-Anfrage. Neue Fassung mit den Bauteilen der Fassung davor, ohne `model_id`, mit 0 Token. Damit endet die Korrektur auch.
- Gespeichert wird wie bei `send_message`, mit derselben Prüfung auf `conversation_changed`.
- Token über `recording.recorder(…)` erfassen. Korrekturen kosten Geld und gehören zum Projekt.
- `asking.ask()` und der Carport-Fragebogen bleiben, wie sie sind.

## Paket 3: Oberfläche (`ki.js`)

Nach einer Nachricht an die KI (`send`, `changeModel`, `takeOver`): bauen, dann solange `correction` nicht `null` ist, korrigieren und wieder bauen.

| Zeitpunkt | Meldung |
|---|---|
| Direkt nach dem Bau, vor der Anfrage | „Die Prüfung hat Fehler gefunden. Das Modell wird korrigiert … (Versuch 1 von 2)“, darunter bis zu 3 Punkte, dann „und n weitere“ |
| Korrigierte Fassung wird gebaut | „Die korrigierte Fassung wird gebaut und geprüft …“ |
| `take_back` | „Die Korrektur hat es nicht besser gemacht. Die Fassung davor wird wiederhergestellt …“ |
| Fertig, alle Prüfungen in Ordnung | „Das Modell wurde automatisch korrigiert. Die Prüfung findet keine Fehler mehr.“ |
| Fertig, noch etwas offen | „Die automatische Korrektur ist beendet. Offene Punkte stehen unter ‚Gebautes Modell‘.“ |
| Anfrage scheitert | „Die Korrektur ist gescheitert: … Das Modell mit den offenen Punkten bleibt.“ Nicht von selbst wiederholen. |

- Die Meldung erscheint dort, wo die Anfrage ausgelöst wurde (`notice()`): im Gespräch oder unter der 3D-Ansicht. Beide sind schon `aria-live`.
- **Die fehlerhafte Fassung bleibt in der 3D-Ansicht**, mit dem Schild „Wird korrigiert“. Scheiterte der Bau, steht dort „Das Modell wird korrigiert …“.
- **Stückliste und Downloads erst nach der letzten Runde.** Niemand soll mit der falschen Liste einkaufen.
- Unter der Antwort im Gespräch steht solange „Wird korrigiert · 13 Bauteile“ statt „Modell gebaut“.
- Die Prüfnachricht heißt im Gespräch „TimberTalk · Prüfung“ statt „Sie“ und trägt links den Akzentstreifen.
- Nach jeder Korrektur `loadUsage()`, auch nach einer gescheiterten.
- Bricht die Verbindung ab, zählt der neu geladene Stand, wie bei `ask()`. Keine zweite Anfrage von selbst.
- Unter der 3D-Ansicht zeigt `showOutcome()` am Ende die letzte Antwort.

## Paket 4: Doku

`docs/schnittstellen.md` (`befunde`, `offen`, `correction`, neuer Endpunkt, Spalte), `README.md` (kurzer Absatz: was automatisch korrigiert wird, höchstens zwei Runden, kostet Token) und dieser Steckbrief mit „Umgesetzt“ und Abweichungen.

## Tests

Mit Test-KI und nachgebautem Bau, die markierten (F) auch mit echtem FreeCAD:

| Fall | Erwartet |
|---|---|
| Fehlerfreies Modell | 1 KI-Aufruf, keine Korrektur |
| Pfosten 30 mm zu kurz, dann richtig (F) | 1 Runde, nichts offen |
| Erst die zweite Runde hilft (F) | 2 Runden, nichts offen |
| Keine Runde hilft (F) | Schluss nach 2 Runden, Punkte bleiben sichtbar |
| Korrektur macht es schlechter (F) | Fassung davor gilt wieder, kein weiterer KI-Aufruf |
| KI antwortet ohne Bauteile oder mit derselben Liste | Schluss nach 1 Runde |
| Alter Fehler, neuer Wunsch ohne neuen Fehler (F) | Keine Korrektur |
| Übernommener Carport, ein Sparren breiter (F) | Keine Korrektur, alte Hinweise bleiben |
| Übernommener Carport, ein Pfosten fehlt (F) | Korrigiert wird nur der neue Fehler |
| Direkte Änderung ohne KI, die einen Fehler erzeugt | Keine Korrektur, Hinweis sichtbar |
| Prüfung selbst scheitert, FreeCAD fehlt, Zeitlimit | Keine Korrektur |
| Gespräch wurde während der Korrektur fortgesetzt | 409, nichts gespeichert, Token trotzdem erfasst |
| KI nicht erreichbar | Fehlermeldung, Modell und Hinweise bleiben |
| Alter Bau ohne `befunde` | Seite lädt, keine Korrektur |

Dazu prüfen: Die Anfrage enthält die neuen Punkte, aber nicht die alten. `checks` ist unverändert. Alle übrigen Tests bleiben grün.

## Ergebnis der Probe

Ein Prototyp lief in einer Kopie des Projekts, mit Test-KI und echtem FreeCAD. Alle mit (F) markierten Fälle verhielten sich wie in der Tabelle. Im Browser erschien die Meldung direkt nach Bau und Prüfung, noch vor der Antwort der KI. Neuladen löste keine KI-Anfrage aus. Bei 375 px Breite gab es kein seitliches Scrollen. Von den vorhandenen Tests scheiterte nur der Migrationstest.

## Abnahme

- [x] Alle Fälle der Tabelle verhalten sich wie beschrieben.
- [x] Die Meldung „wird korrigiert“ steht da, bevor die KI antwortet (Test-KI mit einigen Sekunden Verzögerung).
- [x] Währenddessen sind Stückliste und Downloads nicht sichtbar, danach gehören sie zur letzten Fassung.
- [x] Dasselbe unter der 3D-Ansicht (Bauteil anklicken und ändern) und beim übernommenen Carport.
- [x] Neuladen während und nach der Korrektur kostet keine Token.
- [x] Hell, dunkel und 375 px breit.
- [x] Alle Tests grün, mit und ohne FreeCAD.

Haken gesetzt am 29.12.2026 (Linux, Firefox ohne Fenster, FreeCAD 1.1.4 als Snap, 792 Tests, KI nur als lokaler Testserver). Die Meldung stand 65 ms vor der Anfrage an die KI da. Nicht geprüft: echte KI, andere Browser, echtes Handy, Bildschirmleser.

## Nicht dabei

- Laufende Korrektur abbrechen, Zahl der Runden einstellen.
- Meldung bei einer formal ungültigen KI-Antwort. Die korrigiert `asking.ask()` schon heute innerhalb derselben Anfrage. Der Nutzer sieht solange „Die KI entwirft …“.
- Querschnitte, Spannweiten, Lasten, Normen.
- Carport-Fragebogen und Carport-Vorlage.

## Was nur Menschen erledigen

- Mit echter KI einige Modelle bauen: Hilft die Korrektur, und was kostet sie? Eine Runde schickt Verlauf und Modell noch einmal.

## Umgesetzt

Alle vier Pakete sind gebaut. Einstiege: `cad/read_parts.py` (`befunde`), `features/assistant/correcting.py` (was neu ist, ob eine Runde ansteht, Text an die KI), `service.py` (`open_points()` beim Bau, `correct_design()` für eine Runde), `frontend/ki.js` (`buildAndCorrect()`).

### Abweichungen und Ergänzungen

1. **Was „schlechter“ heißt, wenn der Bau scheitert.** Eine Fassung, die sich nicht bauen lässt, gilt immer als schlechter als eine gebaute. Reines Zählen hätte ein unbaubares Modell (ein Punkt) einem gebauten mit zwei Hinweisen vorgezogen.
2. **`offen` nur für Fassungen einer KI.** Bei übernommenen, direkt geänderten und zurückgeholten Fassungen steht `null`. Korrigiert würden sie nie, der Bau der Vergleichsfassung wäre nur Wartezeit.
3. **Vergleichsfassung nicht prüfbar:** Konnte dort eine Prüfung nicht laufen, gelten ihre Befunde nicht als neu. Sonst würden vielleicht alte Fehler korrigiert.
4. **Gescheiterter Vergleichsbau** wird nicht gespeichert, damit ein vorhandener alter Bau erhalten bleibt.
5. **`result_missing`** (FreeCAD abgestürzt) zählt wie `freecad_failed`: keine Korrektur.
6. **Zurückgeholte Fassung im Gespräch:** Die Prüfnachricht heißt „Automatische Prüfung nach Korrektur 1 von 2“, die Antwort kommt von „TimberTalk“.
7. **Bleibt das Modell am Ende unbaubar**, steht der Grund des Baufehlers in der Meldung. „Gebautes Modell“ gibt es dann nicht.
8. **Zielbilder und Tabelle widersprechen sich an zwei Stellen**, gebaut ist die Tabelle: „Die Prüfung findet keine Fehler mehr.“ statt „Alle Prüfungen sind in Ordnung.“ und „Wird korrigiert · 13 Bauteile“ statt „Modell gebaut · 13 Bauteile“.

### Bekannte Grenze

Wer während einer Korrektur neu lädt, sieht den Stand von diesem Moment, mit Stückliste und Hinweisen. Dass im Backend noch eine Anfrage läuft, zeigt die Seite dann nicht. Ist sie fertig, erscheint die neue Fassung beim nächsten Laden als „Noch nicht gebaut“.
