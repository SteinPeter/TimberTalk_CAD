# Token-Verbrauch erfassen und melden

Auftrag für Claude Code. Zielbilder: `bilder/verbrauch-zielbild-hell.png`, `verbrauch-zielbild-handy.png` (Beispieldaten). Vertrag mit dem Uni-Server: `docs/schnittstelle-server.md`.

## Ziel

TimberTalk merkt sich bei jedem KI-Aufruf, wie viele Token er gekostet hat, zeigt die Summe je Projekt und meldet nur diese Zahlen an den Uni-Server.

## Was der Zimmerer danach kann

- Sehen, welches Projekt wie viele Token verbraucht hat.
- Den Projektcode ablesen, unter dem die Uni das Projekt sieht.
- Genau nachsehen, was übertragen wird, und es sofort übertragen.
- Ohne Uni-Server alles wie bisher benutzen.

## Entscheidungen

1. **Übertragen werden nur die Felder aus `docs/schnittstelle-server.md`.** Nie Titel, Nachrichten, Maße, Entwurfsnummern oder Schlüssel. Ein Test vergleicht die gesendeten Felder mit dieser Liste.
2. **Gezählt wird jeder einzelne KI-Aufruf**, auch Korrekturen und gescheiterte Anfragen. Diese Token stehen bisher nur im Protokoll, kosten aber Geld.
3. **Ein Projekt ist vorerst ein Entwurf.** Ein freies Modell, das aus einem Carport entstanden ist, übernimmt dessen Code: Es ist dasselbe Bauvorhaben. Mit der Fusion kommt der Code vom Projekt aus Team A.
4. **Die KI hat Vorrang.** Scheitert das Merken oder Übertragen, bekommt der Nutzer trotzdem seine Antwort.
5. **Ohne Adresse und Zugang wird nichts übertragen.** Erfasst und angezeigt wird trotzdem. Alles Offene geht hinaus, sobald beides eingetragen ist.
6. **Neue Abhängigkeit:** `httpx2`. Sie ist über `anthropic` und `openai` schon installiert und kommt jetzt ausdrücklich in `pyproject.toml`, dazu `uv lock`.

## Ablauf (Git)

1. `git fetch`, Branch `feature/token-verbrauch` von `origin/main`. Diesen Steckbrief, `docs/schnittstelle-server.md` und die zwei Zielbilder als ersten Commit aufnehmen.
2. Ein Commit je Paket, vor jedem Commit alle Tests, möglichst mit FreeCAD (`TIMBERTALK_FREECADCMD`).
3. Nur diesen Branch pushen. Kein Merge, kein Pull Request, kein Force-Push.
4. `backend/.env` nicht öffnen, nicht ausgeben und nicht ändern. Keinen echten KI-Aufruf machen und nichts an einen echten Server übertragen.
5. Den Nachbarordner `TimberTalk_Server` nicht ändern.

## Paket 1: Erfassen (`features/usage/`)

### `migrations/0004_verbrauch.sql`

- `cad_ai_usage`: `id`, `report_id` (UUID als Text, eindeutig), `project_code`, `model`, `input_tokens`, `output_tokens`, `day` (`JJJJ-MM-TT`), `created_at`, `status` (`offen`, `gesendet`, `abgelehnt`), `reject_code`, `sent_at`, Index über `status`
- `cad_design` und `cad_ai_design` bekommen je eine Spalte `project_code` (darf leer sein)

`test_migrations_run_once_and_match_models` nennt die Migrationen einzeln und muss angepasst werden.

### Projektcode

- 8 zufällige Zeichen mit `secrets.choice` aus dem Alphabet im Vertrag. Nie aus Titel oder Nummer berechnen.
- Er entsteht kurz vor der ersten KI-Anfrage eines Entwurfs. `GET`-Anfragen legen keinen an.
- Mit `UPDATE … WHERE id = … AND project_code IS NULL` setzen und danach lesen. Dann bekommen zwei gleichzeitige Anfragen denselben Code.
- **`updated_at` des Carports nicht verändern.** Sonst gilt der Entwurf als geändert, und die Änderung endet mit `design_changed`.
- `adopt_carport` übernimmt den Code des Carports.

### Jeden Aufruf merken

`asking.ask()` bekommt einen optionalen Parameter `on_usage`. Es ruft ihn direkt nach jeder Antwort von `providers.call_model` mit Modellname und Token auf, vor der Auswertung. `send_message` und `change_design` übergeben ihn.

- **In einer eigenen, kurzen Sitzung speichern, nicht in der Sitzung der Anfrage.** Endet die Anfrage mit einem Fehler oder mit `conversation_changed`, wird diese zurückgerollt, und die Zahlen wären weg. In einer Probe zählten so drei ungültige Antworten und eine 409-Antwort korrekt mit.
- `model` ist der Modellname beim Anbieter (`entry["model"]`), nicht unsere ID.
- `day` ist der Kalendertag am Rechner des Betriebs.
- Aufrufe ohne Token (Zeitablauf, keine Verbindung) nicht speichern. Bei einem Zeitablauf kann der Anbieter trotzdem abrechnen, das kennen wir nicht. In der Doku nennen.
- Fehler beim Speichern abfangen und ohne Nachrichtentext protokollieren.
- Alter Verbrauch aus `cad_ai_message` und `cad_design_change` wird nicht nachgetragen.

## Paket 2: Übertragen

### Einstellungen

- `TIMBERTALK_USAGE_URL`: Adresse des Uni-Servers ohne Pfad, zum Beispiel `https://…`
- `TIMBERTALK_USAGE_TOKEN`: Zugang des Betriebs, wie die KI-Schlüssel über `read_key` gelesen

Beide leer in `.env.example` mit einer Zeile Erklärung. Nur `https://` annehmen, `http://` nur für `127.0.0.1`, `localhost` und `[::1]`. Der Zugang ginge sonst unverschlüsselt durchs Netz. Eine ungültige Adresse verhindert nicht den Start, sondern steht als Hinweis auf der Seite. Der Zugang erscheint nie in Antworten, Protokoll oder Datenbank.

### Ablauf

- Auslöser: nach jeder KI-Anfrage mit neuem Verbrauch (auch einer gescheiterten), beim Start der App und der Knopf „Jetzt übertragen“.
- Ein Hintergrund-Thread (`daemon=True`), höchstens einer zur Zeit. Er überträgt alles Offene, älteste zuerst, höchstens 500 je Anfrage, und endet, wenn nichts mehr offen ist. Die KI-Antwort wartet nie darauf.
- Der Start gehört in eine eigene Funktion, die `lifespan` aufruft, damit Team A sie später auch aufrufen kann.
- Bei vorübergehenden Fehlern wartet er 1, 5, 15 und dann je 60 Minuten. Bei 429 gilt `Retry-After`, höchstens eine Stunde.
- Während der Anfrage keine Transaktion offen halten. Zeitlimit 15 Sekunden.
- Weiterleitungen nicht folgen (`follow_redirects=False`), sonst wandert der Zugang an eine andere Adresse.

| Antwort | Was passiert |
|---|---|
| 200 | `angenommen` und `bekannt` auf `gesendet`, `abgelehnt` mit Code speichern. Nur Nummern beachten, die in diesem Paket waren. Der Rest bleibt offen. |
| 200 ohne brauchbaren Inhalt oder ohne Fortschritt | Wie „nicht erreichbar“, keine Endlosschleife |
| 401 | Anhalten bis zum Neustart oder Knopf: „Der Zugang wurde abgelehnt.“ |
| 400, 3xx, übrige 4xx | Anhalten: „Der Server versteht die Meldung nicht. Bitte Adresse prüfen.“ |
| 413 | Paket halbieren. Ein einzelnes zu großes: `abgelehnt`. |
| 429 | Nach `Retry-After` |
| 5xx, Zeitablauf, keine Verbindung | Später erneut |

Eine Meldung kann doppelt ankommen, wenn die Antwort verloren geht. Das ist gewollt: Dieselbe `report_id` zählt beim Server nur einmal. Sie ändert sich deshalb nie.

## Paket 3: API

| Endpunkt | Inhalt |
|---|---|
| `GET /usage` | Projekte mit Bezeichnung, Code, Token und Zahl offener Meldungen; Zustand der Übertragung; Vorschau |
| `POST /usage/send` | Übertragung anstoßen, sofort antworten (202). Ohne Einrichtung 409 `usage_not_configured`. |

- Eine Zeile je Projektcode, größte Summe zuerst. Bezeichnung: „Carport-Entwurf #4“ oder „Freies Modell #7“ mit Titel, dazu übernommene freie Modelle.
- Zustand: `aus`, `aktuell`, `wartet`, `angehalten`, dazu Zahl offener und abgelehnter Meldungen, letzte Übertragung und eine Meldung auf Deutsch.
- Die Vorschau kommt aus **derselben Funktion**, die auch die echte Anfrage baut. Sie zeigt höchstens 3 offene Meldungen, sonst die letzte übertragene.
- `GET /designs/{id}` und `GET /ai/designs/{id}` nennen `project_code`.

## Paket 4: Oberfläche

- Neuer Abschnitt „KI-Verbrauch“ unter „Gebautes Modell“, nach den Zielbildern. Ohne Verbrauch ausgeblendet. Code in einer eigenen Datei `verbrauch.js`.
- Nach jeder KI-Anfrage neu laden, auch nach einer gescheiterten.
- Codes als `K7M2-Q4XD` anzeigen. Bei den Token im freien Modell den Code dazuschreiben.
- Nicht eingerichtet: „Es wird nichts übertragen“ mit Verweis auf die README, kein Knopf.
- „Das wird übertragen“ ist zugeklappt und zeigt die Vorschau als Text.
- Handy: Zeilen als Blöcke wie im Zielbild, kein seitliches Scrollen der Seite bei 375 px.
- Titel nur über `textContent`.

## Paket 5: Doku

`docs/schnittstellen.md` (Tabelle, Endpunkte, Verweis auf den Vertrag), `README.md` (Abschnitt „Verbrauch melden“: einrichten, was übertragen wird, was nicht mitgezählt wird), `CLAUDE.md` (Ordner `usage/` und die Regel „An den Uni-Server gehen nur die Felder aus `docs/schnittstelle-server.md`“) und dieser Steckbrief mit „Umgesetzt“ und Abweichungen.

## Tests

Kein Test erreicht eine echte KI oder einen echten Server. Die vorhandene Fixture `no_real_ai` leert auch die zwei neuen Einstellungen. Der Uni-Server ist ein kleiner lokaler `http.server`, der den Vertrag streng prüft.

- Erfassen: gültige Antwort, zwei Korrekturen, dreimal ungültig, abgelehnt, zu lang, `conversation_changed`, `design_changed`, Carport und freies Modell, Zeitablauf ohne Eintrag. Speichern scheitert: Der Nutzer bekommt trotzdem die Antwort.
- Projektcode: Format, bleibt gleich, zwei gleichzeitige erste Anfragen, Übernahme vom Carport, `updated_at` unverändert.
- **Nichts Vertrauliches:** Titel, Nachricht, Bauteilname und Zugang mit auffälligen Texten belegen. Keiner davon steht im gesendeten Inhalt oder im Protokoll. Die Felder sind genau die sieben aus dem Vertrag.
- Übertragen: jede Zeile der Tabelle, 501 Meldungen, verlorene Antwort mit gleicher `report_id`, Weiterleitung, fremde Nummern in der Antwort, zwei Auslöser gleichzeitig, App-Neustart mit offenen Meldungen.
- Wartezeiten in Tests ersetzen, nicht abwarten. Am Ende eines Tests läuft kein Thread weiter.
- Adresse: `http://` im Netz abgelehnt, `http://127.0.0.1` erlaubt.
- Die vorhandenen 573 Tests bleiben grün (davon 31 nur mit FreeCAD). Angepasst werden darf nur, was sich hier bewusst ändert.

## Abnahme

- [ ] Ohne Einrichtung läuft alles wie vorher, der Verbrauch ist sichtbar, nichts wird übertragen.
- [ ] Mit Test-KI und Testserver: Nachricht schicken, Summe steigt, Meldung kommt an, Status „Übertragen“.
- [ ] Testserver aus: Die KI antwortet weiter, Meldungen warten und gehen später genau einmal hinaus.
- [ ] Die Vorschau stimmt mit dem überein, was der Testserver empfängt.
- [ ] Hell, dunkel und 375 px breit, alles mit der Tastatur bedienbar.
- [ ] Alle Tests grün, auch ohne FreeCAD.

## Nicht dabei

- Kosten in Euro oder Dollar, Limits, Diagramme. Die Kosten rechnet der Uni-Server.
- Der Uni-Server selbst, die Meldungen von Team A, Projekte von Team A.
- Verbrauch löschen oder nachträglich ändern.

## Was nur Menschen erledigen

- Sobald der Uni-Server läuft: Adresse und Zugang in `backend/.env` eintragen und eine Meldung prüfen.
- Mit Adam und dem Datenschutz klären, ob die Zahlen je Projekt gemeldet werden dürfen.
- Team A denselben Vertrag geben (`modul: "app"`).

## Neues Konzept fürs Team

Eine Warteschlange in der Datenbank: Erst merken, dann senden. So geht nichts verloren, wenn das Netz fehlt, und niemand muss auf den Server warten.
