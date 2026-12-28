# Freies Modell mit KI

Auftrag für Claude Code. Zielbilder: `bilder/ki-zielbild-hell.png`, `ki-zielbild-dunkel.png`, `ki-zielbild-handy.png`.

## Ziel

Neben dem Carport-Fragebogen gibt es einen zweiten Bereich: Man beschreibt in eigenen Worten, was gebaut werden soll, wählt eine KI (Claude, DeepSeek, …) und bekommt ein CAD-Modell mit 3D-Vorschau, Stückliste und Downloads wie beim Carport.

## Was der Zimmerer danach kann

- Zwischen „Carport-Fragebogen“ und „Freies Modell mit KI“ umschalten.
- Die KI auswählen. KIs ohne Schlüssel sind sichtbar, aber gesperrt („Schlüssel fehlt“).
- Ein Bauwerk beschreiben, Rückfragen der KI beantworten und das Modell in weiteren Nachrichten ändern („Mach das Dach 50 cm tiefer“).
- Modell drehen, Stückliste ansehen, PDF, CSV, FreeCAD-Datei und GLB herunterladen.
- Sehen, wie viele Token das Modell verbraucht hat.

## Entscheidungen

1. **Die KI schreibt keinen Code.** Sie liefert eine Bauteilliste als JSON. Unser Code prüft sie und baut daraus in FreeCAD. Nichts aus der KI-Antwort wird ausgeführt, als Pfad oder als Dateiname benutzt.
2. **Die Stückliste wird aus dem gebauten Modell gelesen**, wie beim Carport. Auch Material und Bauteilart stehen im FreeCAD-Modell.
3. **Jedes Bauteil ist ein gerader Quader** mit Querschnitt, Startpunkt und Endpunkt. So muss die KI keine Winkel rechnen, und schräge Sparren gehen trotzdem.
4. **JSON-Antwort statt Werkzeugaufruf (Tool Use).** Das funktioniert bei allen vorgesehenen Anbietern über einen einfachen Aufruf. Neuere OpenAI-Modelle erlauben Tool-Aufrufe nur noch über eine andere Schnittstelle.
5. **Zwei Anbindungen reichen:** `anthropic` für Claude und `openai` für alle Anbieter mit OpenAI-kompatibler Schnittstelle (OpenAI, DeepSeek, Qwen, Ollama auf dem Uni-Rechner).
6. **Schlüssel stehen nur in `backend/.env`.** Sie gehen nie an den Browser, in Protokolle, Fehlermeldungen, die Datenbank oder ins Repo. Das Repo ist öffentlich.
7. **Neue Abhängigkeiten:** `anthropic` und `openai` (offizielle Pakete). Sonst keine. `backend/uv.lock` ist im Repo und wird mit `uv lock` aktualisiert.
8. **Der Carport-Fragebogen bleibt unverändert** und funktioniert ohne KI und ohne Schlüssel.

### Geänderte Projektregel

In `CLAUDE.md` die Regel „Die KI wählt, der Code baut“ ersetzen durch:

> Die KI liefert Daten, der Code baut: Beim Fragebogen liefert die KI nur Antworten auf Knoten aus der Datenbank, beim freien Modell nur eine Bauteilliste. Von der KI geschriebener Code wird nie ausgeführt. Geometrie und Stückliste entstehen nur in den FreeCAD-Bauskripten unter `cad/`. Die Stückliste wird aus den Bauteilen des gebauten Modells gelesen, nie separat berechnet.

In der Ordnerstruktur dort `assistant/` und die neuen Dateien unter `cad/` ergänzen. Der übrige Text bleibt.

## Ablauf (Git)

1. `git fetch`. Ist `origin/feature/design-team-a` (`575ee9b`) schon in `origin/main` enthalten, startet der Branch von `origin/main`, sonst von `origin/feature/design-team-a`. Das neue Feld braucht dieses Design.
2. Branch `feature/ki-modell` anlegen. Diesen Steckbrief und die drei Zielbilder als ersten Commit aufnehmen.
3. Ein Commit je Paket. Vor jedem Commit laufen alle Tests, möglichst mit FreeCAD (`TIMBERTALK_FREECADCMD`).
4. Nur diesen Branch pushen. Kein Merge, kein Pull Request, kein Force-Push.
5. `backend/.env` nicht öffnen, nicht ausgeben und nicht ändern. Keinen echten KI-Aufruf machen.

## Paket 1: Bauteilliste bauen (`cad/`)

Alles hier läuft im Python von FreeCAD (3.11), nur mit der Standardbibliothek.

### `build_parts.py` (neu)

Lage eines Bauteils (geprüft mit FreeCAD 1.1.3):

```python
def part_axes(start, end, roll_deg=0):
    """Länge, Richtung, Breitenachse und Höhenachse eines Bauteils (mm)."""
    delta = [e - s for s, e in zip(start, end)]
    length = math.sqrt(sum(d * d for d in delta))
    ex = [d / length for d in delta]
    if math.hypot(ex[0], ex[1]) < 1e-9:  # senkrecht: Breite entlang X
        ey = [1.0, 0.0, 0.0]
    else:  # sonst liegt die Breite waagerecht, quer zur Richtung
        norm = math.hypot(ex[0], ex[1])
        ey = [-ex[1] / norm, ex[0] / norm, 0.0]
    ez = [ex[1] * ey[2] - ex[2] * ey[1], ex[2] * ey[0] - ex[0] * ey[2], ex[0] * ey[1] - ex[1] * ey[0]]
    c, s = math.cos(math.radians(roll_deg)), math.sin(math.radians(roll_deg))
    ey, ez = [c * a + s * b for a, b in zip(ey, ez)], [c * b - s * a for a, b in zip(ey, ez)]
    return length, ex, ey, ez
```

Je Bauteil eine `Part::Box` mit internem Namen `Bauteil001`, … (nie aus KI-Text gebildet):

- `Length` = Länge, `Width` = `breite_mm`, `Height` = `hoehe_mm`.
- Ecke = Startpunkt − Breite/2 · Breitenachse − Höhe/2 · Höhenachse. Start und Ende liegen also auf der Mittelachse.
- `Placement = App.Placement(ecke, App.Rotation(ex, ey, ez, "XYZ"))`, alle als `App.Vector`.
- `Label` = Name. Material als `App::PropertyString` `Material` an der Box.
- Je Bauteilart eine `App::DocumentObjectGroup` (`Gruppe01`, …) mit der Bauteilart als `Label`.

### `read_parts.py` (neu)

Liest alles aus dem FreeCAD-Dokument und nutzt aus `read_bom.py` `round_mm`, `to_m3_text` und `volume_mismatches` weiter.

- **Stückliste:** gleiche Zeilenform wie beim Carport. Zusammengefasst wird nach Bauteilart, Material, Querschnitt und Länge.
- **Kennwerte:** `laenge_x_mm`, `tiefe_y_mm`, `hoehe_z_mm` (aus `Shape.optimalBoundingBox()`), `anzahl_bauteile`, `volumen_gesamt_m3`.
- **Hinweise** in `checks`. Sie brechen den Bau nie ab:
  - `bauteile_verbunden`: Bauteile mit höchstens 1 mm Abstand gelten als verbunden. Alles außerhalb der größten zusammenhängenden Gruppe wird namentlich gemeldet.
  - `keine_durchdringung`: Meldet Paare, deren gemeinsames Volumen über 10 % des kleineren Bauteils liegt.
  - Vor `distToShape` und `common` erst die `BoundBox` vergleichen. In den Meldungen höchstens 10 Namen oder Paare nennen, danach „und n weitere“.

### Einstieg und Adapter

- `run_parts_job.py` (neu) nutzt aus `run_job.py` die Hilfen zum Lesen, für Fehler und für `result.json`. Dafür bekommt `run_job.main` einen Parameter `run` mit der bisherigen Funktion als Standard.
- `freecadcmd` setzt `__name__` auf den Dateinamen, die Prüfung am Ende lautet also `if __name__ == "run_parts_job":`.
- Auftrag: `{"job_version": 1, "design_id": …, "parts": […], "outputs": […], "out_dir": …}`. Die Form wird auch hier geprüft (`job_invalid`), nicht nur im Backend.
- `adapter.run_job` bekommt `script: str = "run_job.py"`. Der Rest bleibt gleich.

### Exporte

Mit Standardwerten erweitern, damit der Carport gleich bleibt:

- `export_glb`: Bauteile als optionaler Parameter. Bisher liest die Funktion fest die Carport-Gruppen.
- Dateinamen als Parameter. Freie Modelle heißen `modell.FCStd` und `modell.glb`.
- `export_bom`: Titel als Parameter, hier „TimberTalk - Stückliste freies Modell“.
- **PDF-Zeichen:** `_pdf_string` stürzt bei Zeichen außerhalb von cp1252 ab. `errors="replace"` verwenden.
- **PDF-Spalten:** Lange Bauteil- und Materialnamen laufen sonst in die nächste Spalte. Auf Spaltenbreite kürzen und mit „…“ enden lassen. CSV und Webseite zeigen den vollen Namen.

## Paket 2: KI-Anbindung (`features/assistant/`)

### Auswahl der KIs: `ki_modelle.yaml`

**Nicht in `seeds/` ablegen.** Dort lädt das Backend jede YAML als Entscheidungsbaum und würde beim Start abbrechen. In `pyproject.toml` die Paketdaten um `features/assistant/*.yaml` und `features/assistant/*.md` ergänzen.

```yaml
# Neue KI: Eintrag ergänzen, Schlüssel in backend/.env eintragen, Server neu starten.
- id: claude-sonnet
  label: Claude Sonnet 5.6
  provider: anthropic
  model: claude-sonnet-5-6
  key_env: TIMBERTALK_ANTHROPIC_API_KEY
- id: claude-opus
  label: Claude Opus 5.6
  provider: anthropic
  model: claude-opus-5-6
  key_env: TIMBERTALK_ANTHROPIC_API_KEY
- id: claude-haiku
  label: Claude Haiku 5.5
  provider: anthropic
  model: claude-haiku-5-5
  key_env: TIMBERTALK_ANTHROPIC_API_KEY
- id: deepseek
  label: DeepSeek Flash
  provider: openai
  base_url: https://api.deepseek.com
  model: deepseek-flash
  key_env: TIMBERTALK_DEEPSEEK_API_KEY
  json_format: json_object
  limit_param: max_tokens
- id: qwen
  label: Qwen Plus
  provider: openai
  base_url: https://dashscope-intl.aliyuncs.com/compatible-mode/v1  # in der Alibaba-Konsole prüfen
  model: qwen-plus
  key_env: TIMBERTALK_QWEN_API_KEY
  json_format: json_object
  limit_param: max_tokens
- id: openai
  label: OpenAI GPT-6 Astra
  provider: openai
  base_url: https://api.openai.com/v1
  model: gpt-6-astra
  key_env: TIMBERTALK_OPENAI_API_KEY
  json_format: json_schema
  limit_param: max_completion_tokens
# Beispiel für den Uni-Rechner (Ollama), ohne Schlüssel:
# - id: uni
#   label: Uni-Rechner
#   provider: openai
#   base_url: http://127.0.0.1:11434/v1
#   model: <Name des Modells>
#   key_env: null
#   json_format: json_object
#   limit_param: max_tokens
```

Adressen kommen nur aus dieser Datei, nie aus dem Browser. Sonst ließe sich ein Schlüssel an eine fremde Adresse schicken.

### Schlüssel

- `settings.py`: Heute bricht der Start ab, sobald in `.env` eine unbekannte Variable steht (nachgestellt: „Extra inputs are not permitted“). `extra="ignore"` setzen.
- Hilfsfunktion, die einen Schlüssel nach Namen liest: erst Umgebungsvariable (auch eine leere zählt), dann `.env` über `dotenv_values`. Bei jedem Aufruf neu lesen.
- `.env.example`: die vier Namen mit leerem Wert und je einer Zeile Erklärung.
- Die Namen haben bewusst die Vorsilbe `TIMBERTALK_`. Ein allgemeines `ANTHROPIC_API_KEY` in der Umgebung würde auch Claude Code benutzen und darüber abrechnen.

### Aufruf

Eine Funktion je Anbindung mit gleicher Form: rein gehen KI-Eintrag, Systemtext, Nachrichten und Restzeit, raus kommen Text, gesendete und erhaltene Token. Geprüft mit `anthropic` 2.25.0 und `openai` 3.76.1 gegen einen lokalen Testserver:

```python
client = anthropic.Anthropic(api_key=key, base_url="https://api.anthropic.com", timeout=rest_s, max_retries=0)
response = client.messages.create(
    model=entry["model"], max_tokens=32000, system=system, messages=messages,
    output_config={"format": {"type": "json_schema", "schema": SCHEMA}},
)
# Nur bei stop_reason == "end_turn" auswerten. Die Antwort beginnt oft mit einem
# thinking-Block: den Block mit type == "text" nehmen, nicht content[0].

client = openai.OpenAI(api_key=key or "ohne", base_url=entry["base_url"], timeout=rest_s, max_retries=0)
response = client.chat.completions.create(
    model=entry["model"], messages=[{"role": "system", "content": system}, *messages],
    response_format=response_format, **{entry["limit_param"]: 32000},
)
# json_object:  {"type": "json_object"}
# json_schema:  {"type": "json_schema", "json_schema": {"name": "antwort", "strict": True, "schema": SCHEMA}}
```

- `temperature`, `thinking` und erzwungene Werkzeuge nicht setzen. Aktuelle Claude-Modelle lehnen das teils mit Fehler 400 ab.
- `timeout` immer angeben. Ohne lehnt das Anthropic-Paket 32.000 Token ohne Streaming ab.
- `base_url` auch bei Claude fest setzen, damit keine Umgebungsvariable die Adresse ändert. Für Tests ersetzbar halten.
- Leere Antworten kommen bei DeepSeek vor und zählen als ungültige Antwort.

| Ursache | Code | HTTP | Meldung (sinngemäß) |
|---|---|---|---|
| KI unbekannt | `ai_unknown_model` | 422 | Diese KI gibt es nicht. |
| Schlüssel fehlt | `ai_key_missing` | 409 | Für … ist kein Schlüssel hinterlegt (`backend/.env`, Name der Variable). |
| 401, 403 | `ai_key_rejected` | 502 | Der Anbieter hat den Schlüssel abgelehnt. |
| 429 | `ai_limit` | 503 | Limit oder Guthaben beim Anbieter erschöpft. |
| Zeit abgelaufen | `ai_timeout` | 504 | Die KI hat nicht rechtzeitig geantwortet. |
| Nicht erreichbar, 5xx, 529 | `ai_unavailable` | 502 | Der Anbieter ist gerade nicht erreichbar. |
| Übrige 4xx, z. B. 400, 404 | `ai_request_rejected` | 502 | Der Anbieter hat die Anfrage abgelehnt. Name und Einstellungen der KI prüfen. |
| `stop_reason` `refusal`, `finish_reason` `content_filter` | `ai_refused` | 422 | Die KI hat die Anfrage abgelehnt. Bitte anders formulieren. |
| `max_tokens` bzw. `length` | `ai_too_long` | 422 | Das Modell ist zu groß. Bitte in Teilen beschreiben. |
| Auch nach Korrektur ungültig | `ai_answer_invalid` | 422 | Die KI hat keine brauchbare Bauteilliste geliefert. |

`APITimeoutError` ist eine Unterklasse von `APIConnectionError` und muss zuerst abgefangen werden. `schema_enforcement_failed` (Claude) zählt als ungültige Antwort: verwerfen und erneut fragen. Im Protokoll stehen Fehlerart und Status, nie Schlüssel oder Nachrichtentext.

### Antwortformat

```json
{
  "titel": "Terrassendach 4 × 3 m",
  "nachricht": "Kurzer Text an den Nutzer oder eine Rückfrage",
  "teile": [
    {"name": "Sparren 1", "bauteil": "Sparren", "material": "KVH Fichte",
     "breite_mm": 80, "hoehe_mm": 160,
     "start": {"x": 40, "y": -300, "z": 2419}, "ende": {"x": 40, "y": 3300, "z": 3044},
     "drehung_grad": 0}
  ]
}
```

- `teile` leer = Rückfrage oder reine Auskunft, das bisherige Modell bleibt.
- Schema: alle Felder in `required`, überall `additionalProperties: false`, Maße als `integer`. Keine Grenzen wie `minimum` oder `maxItems` ins Schema schreiben, Claude lehnt sie mit Fehler 400 ab.

Unser Code prüft jede Antwort, auch bei Anbietern mit Schema:

- höchstens 200 Teile, Namen eindeutig und nicht leer
- `name`, `bauteil`, `material` höchstens 40 Zeichen, keine Steuerzeichen
- Querschnitt 1 bis 2000 mm, Koordinaten −30.000 bis 30.000 mm, Drehung −180 bis 180, Start ungleich Ende
- echte ganze Zahlen (kein `true`, kein `80.5`)

Das sind technische Grenzen und keine Bauregeln. Bei Verstößen gehen die Fehlertexte zurück an die KI, höchstens zwei Korrekturen. Alle Versuche zusammen dauern höchstens 240 Sekunden. Bleiben unter 20 Sekunden, gibt es keinen weiteren Versuch.

### Systemtext: `systemtext.md`

Als eigene Datei, damit das Team ihn ohne Python ändern kann. Inhalt:

- Rolle: Du entwirfst einfache Holzkonstruktionen für einen Zimmerer und antwortest auf Deutsch, kurz und sachlich.
- Antworte nur als JSON in der gezeigten Form (das Wort „JSON“ und das Beispiel sind für DeepSeek und Qwen Pflicht).
- Koordinaten in ganzen mm: X nach rechts, Y nach hinten, Z nach oben, Boden bei Z = 0.
- `start` und `ende` liegen auf der Mittelachse. Bei liegenden und schrägen Teilen ist `breite_mm` waagerecht und `hoehe_mm` steht hoch. Bei senkrechten Teilen liegt `breite_mm` entlang X und `hoehe_mm` entlang Y.
- Teile sollen sich berühren und nicht ineinanderstecken. Mit einem Rechenbeispiel: Pfosten 120 × 120 bis Z = 2200, darauf Pfette mit Höhe 200 → Mittelachse bei Z = 2300.
- Gleiche Teile gleich benennen (`bauteil`), `name` mit laufender Nummer.
- Immer das vollständige Modell liefern, auch bei kleinen Änderungen.
- Fehlt ein wichtiges Maß, höchstens zwei Rückfragen stellen. Sonst sinnvoll annehmen und die Annahme nennen.
- Keine Aussage zur Tragfähigkeit.
- Was mit geraden Quadern nicht geht (Rundholz, Schrägschnitte, Verbindungen), offen sagen und vereinfachen.

### Verlauf an die KI

Aus der Datenbank bauen, nur als Text, ohne `thinking`-Blöcke. So kann man die KI mitten im Gespräch wechseln. Frühere Antworten nur mit ihrer `nachricht`, höchstens die letzten 20 Nachrichten. Die neue Nachricht enthält dazu den aktuellen Stand der Bauteile als JSON und die offenen Hinweise aus dem letzten Bau.

## Paket 3: Datenbank und API

Migration `0002_ki_modell.sql`:

- `cad_ai_design`: `id`, `title`, `created_at`
- `cad_ai_message`: `id`, `design_pk` (Fremdschlüssel, `ON DELETE CASCADE`), `role` (`user`/`assistant`), `text`, `parts_json` (leer bei Rückfragen), `model_id`, `input_tokens`, `output_tokens`, `created_at`

Eine KI-Antwort mit Bauteilen ist eine Version. Jede Version bekommt einen eigenen Ordner `data/designs/ki-<id>/<nachricht-id>/`, der nie überschrieben wird.

| Endpunkt | Zweck |
|---|---|
| `GET /ai/models` | `id`, `label`, `available`. Keine Schlüssel, keine Adressen. |
| `POST /ai/designs` | Leeres Modell anlegen |
| `GET /ai/designs/{id}` | Verlauf, Tokensumme, `build` zur neuesten Version (Form wie bei `/designs/{id}`) |
| `POST /ai/designs/{id}/messages` | `{text, model}` → KI fragen, prüfen, speichern. Baut nicht. |
| `POST /ai/designs/{id}/build` | Neueste Version bauen (409 `no_parts`, wenn es keine gibt) |
| `GET /ai/designs/{id}/bom` | Stückliste |
| `GET /ai/designs/{id}/files/{art}` | `modell_<id>.FCStd`, `.glb`, `stueckliste_modell_<id>.csv`, `.pdf` |

- Fragen und Bauen sind getrennt. So bleibt jeder Aufruf unter der Wartezeit des Browsers, und ein gescheiterter Bau kostet keine neuen Token.
- Nutzernachricht und Antwort werden zusammen erst nach Erfolg gespeichert. Die Token aller Versuche zählen mit. Token gescheiterter Anfragen nur ins Protokoll.
- Text 1 bis 4000 Zeichen.
- Vor dem KI-Aufruf `session.rollback()`, wie in `build_design`, damit die Datenbank nicht minutenlang gesperrt ist.
- Hat sich der Verlauf währenddessen geändert (zweiter Tab), mit 409 `conversation_changed` ablehnen.
- Das Lesen eines Baus (`load_build`, `build_summary`, `built_file`) gemeinsam nutzen statt kopieren. `load_build` verlangt heute `volumen_holz_m3`, das es bei freien Modellen nicht gibt.
- Fehlerformat wie überall: `{"errors": [{node, code, meldung}]}`.

## Paket 4: Oberfläche

Aussehen nach den Zielbildern, nur mit den vorhandenen Farben und Klassen. Keine Seitenleiste und kein Aufbau von Team A.

- Umschalter mit zwei Knöpfen (`aria-pressed`) über dem Arbeitsbereich. Überschrift und Einleitung wechseln mit. Start ist der Carport-Fragebogen.
- Links wechselt der Bereich, die 3D-Ansicht und „Gebautes Modell“ werden gemeinsam genutzt. Jeder Bereich behält seinen Stand beim Umschalten. Eine späte Antwort darf nicht im falschen Bereich landen.
- Neuer Code in `ki.js`. Was beide brauchen (Anfragen, 3D-Ansicht, Stückliste, Downloads), aus `app.js` in eine gemeinsame Datei ziehen. Kein Build-Schritt, kein Framework.
- Ablauf nach „Senden“: „Die KI entwirft …“, bei neuen Bauteilen automatisch „Modell wird gebaut …“. Senden ist währenddessen gesperrt. Bei einem Fehler bleibt der Text im Feld. Scheitert der Bau, erscheint „Modell erneut bauen“.
- Bricht die Verbindung ab, den Stand neu vom Backend laden.
- Adresse `?modell=<id>` merken, wie `?entwurf=<id>` beim Carport. Es steht immer nur eines von beiden in der Adresse.
- KI-Texte nur über `textContent` einsetzen, nie als HTML.
- Hinweis an der Auswahl: „Ihr Text wird an den Anbieter der gewählten KI gesendet. Bitte keine Kundendaten eingeben.“ Hat keine KI einen Schlüssel, steht dort, was zu tun ist.
- Die Stückliste bekommt in beiden Bereichen die Spalte „Material“. Die Handy-Ansicht in `styles.css` beschriftet Spalten nach Position (`nth-child`) und muss mit angepasst werden.
- 3D-Ansicht im KI-Bereich: Außenmaße und Zahl der Bauteile statt „Entwurf“ und „Validierung“. Vor dem ersten Bau kein Carport-Demomodell zeigen, sondern einen kurzen Hinweis.

## Paket 5: Doku

- `docs/schnittstellen.md`: neuer Auftrag mit `parts`, neue Endpunkte und Fehlercodes.
- `README.md`: Abschnitt „KI einrichten“ (Schlüssel eintragen, neue KI ergänzen, Kosten, Datenschutz).
- `CLAUDE.md` wie oben.
- Diesen Steckbrief am Ende um „Umgesetzt“ und Abweichungen ergänzen.

## Tests

**Kein Test darf eine echte KI erreichen.** Eine automatisch geltende Fixture in `conftest.py` setzt alle Schlüsselnamen leer, damit ein echter Schlüssel in `backend/.env` in Tests nicht zählt.

- Lage: senkrecht, waagerecht, schräg, gedreht. Länge und Außenmaße stimmen.
- Prüfung der Bauteilliste: jede Grenze einmal, dazu `true`, Kommazahl, doppelter Name, kaputtes JSON.
- Beide Anbindungen gegen einen kleinen lokalen Server (`http.server`): Aufbau der Anfrage, `thinking`-Block vor dem Text, jede Zeile der Fehlertabelle.
- Korrekturschleife: erst ungültig, dann gültig; dreimal ungültig; Zeit abgelaufen.
- Schlüssel taucht in keiner Antwort, keinem Protokoll und keiner Datei auf.
- `.env` mit KI-Schlüsseln lässt den Server starten.
- API: Rückfrage ohne Bau, Änderung ergibt neue Version, alte Dateien bleiben.
- Mit FreeCAD (`@pytest.mark.freecad`): Terrassendach mit schrägen Sparren bis zu allen vier Dateien; ein schwebendes Teil ergibt einen Hinweis; Name mit Zeichen außerhalb von cp1252; 200 Teile.
- Die vorhandenen 343 Tests bleiben grün. Angepasst werden darf nur, was sich hier bewusst ändert (Material-Spalte, Aufteilung der Skripte).

## Abnahme

- [x] Ohne Schlüssel startet alles, der Carport läuft wie vorher, der KI-Bereich erklärt, was fehlt.
- [x] Mit einer Test-KI (lokaler Server): beschreiben, Rückfrage, Modell, Änderung, vier Downloads.
- [x] Hell, dunkel und 375 px breit wie in den Zielbildern, ohne seitliches Scrollen.
- [x] Neuladen behält Verlauf und Modell.
- [x] `git grep -nE "sk-[A-Za-z0-9_-]{12,}"` findet nichts.
- [x] Alle Tests grün, auch in CI (dort ohne FreeCAD).

Haken gesetzt am 28.12.2026 (Linux, Firefox ohne Fenster, FreeCAD als Snap, 486 Tests). Den CI-Lauf haben wir mit einer frischen Installation ohne FreeCAD nachgestellt; der echte läuft nach dem Push. Nicht geprüft: echte KI, Chrome, Safari, echtes Handy, Bildschirmleser.

## Nicht dabei

- Statik, Verbindungsmittel, Schrägschnitte, Rundholz, Platten mit Ausschnitten. Die Stückliste nennt bei schrägen Teilen die Länge entlang der Achse, nicht das Zuschnittmaß.
- Kosten in Euro und Monatslimit. Die Token werden nur gezählt.
- Den Carport-Fragebogen per KI ausfüllen (B4).
- Zu früheren Versionen zurückspringen, Bilder hochladen, Antworten live mitlesen.
- Anmeldung. Verbindung zu Team A. Dessen KI-Anbindung kann später die Aufruf-Funktionen aus Paket 2 ersetzen.

## Was nur Menschen erledigen

- Schlüssel in `backend/.env` eintragen, beim Anbieter ein Ausgabenlimit setzen.
- Mit echtem Schlüssel prüfen: Terrassendach, Gartenbank, Holzunterstand, je einmal ändern. Danach den Systemtext nachschärfen.
- Die geänderte Projektregel mit dem Team abstimmen.
- Den Server mit Schlüssel nicht mit `--host 0.0.0.0` starten: Es gibt keine Anmeldung, jeder im Netz könnte auf eure Kosten fragen.

## Neues Konzept fürs Team

Eine KI-Antwort ist eine Eingabe wie jede andere: Sie kann falsch sein und wird geprüft, bevor etwas damit passiert. Das feste Format zwischen KI und CAD sorgt dafür, dass man die KI wechseln kann, ohne am CAD etwas zu ändern.

## Umgesetzt

Alle fünf Pakete sind gebaut. Einstiege: `cad/build_parts.py` (Format, Prüfung, Lage), `cad/read_parts.py` (Stückliste, Hinweise), `features/assistant/` (`providers.py` Aufruf, `answer.py` Prüfung, `asking.py` Korrekturschleife, `service.py` Gespräch und Bau), `features/builds.py` (Bauten lesen, gemeinsam mit dem Carport), `frontend/ki.js` und `frontend/gemeinsam.js`.

### Abweichungen und Ergänzungen

1. **Async-Clients mit Gesamtlimit.** Der `timeout` der Pakete gilt nur je Leseschritt. Schickt ein Anbieter beim Warten Leerzeilen, liefe er nie ab. Deshalb `AsyncAnthropic`/`AsyncOpenAI` und `asyncio.wait_for`, sonst wie im Auftrag.
2. **Bauteilart als Eigenschaft.** FreeCAD ändert doppelte Labels (Bauteil „Sparren“ in der Gruppe „Sparren“ → „Sparren001“). Die Stückliste liest die Bauteilart deshalb aus der Eigenschaft `Bauteilart` der Gruppe, das Label ist nur Anzeige.
3. **Zeitbudget für die Hinweise.** 200 Teile ergeben 19.900 Paare, das könnte das Zeitlimit des Baus sprengen. Nach 40 Sekunden hören die Hinweise auf und sagen das in der Meldung.
4. **HTTP 402 zählt als `ai_limit`**, nicht als `ai_request_rejected`: So meldet DeepSeek ein leeres Guthaben.
5. **`OPENAI_ORG_ID` und `OPENAI_PROJECT_ID`** aus der Umgebung werden nicht mitgeschickt, sie gingen sonst auch an fremde Anbieter. Die Protokolle der beiden Pakete sind auf INFO begrenzt, auf DEBUG stünde dort der Nachrichtentext.
6. **CSV-Schutz.** Texte, die Excel als Formel ausführen würde, bekommen einen Apostroph vorangestellt. Das ist die einzige Stelle, an der die CSV vom vollen Namen abweicht.
7. **Fertige Versionen werden nicht neu gebaut.** `POST …/build` gibt dann den vorhandenen Bau zurück.
8. **`version_created_at` in `result.json`.** Wird die Datenbank neu angelegt, beginnen die Nummern wieder bei 1, alte Ordner bleiben aber liegen. Der Zeitstempel verhindert, dass ein fremder Bau erscheint.
9. **Zusätzlicher Fehlercode `text_invalid`** für Texte außerhalb von 1 bis 4000 Zeichen.
10. **Gespräch rollt in sich** (höchstens 30rem hoch), wie im Zielbild für das Handy angedeutet, und springt zur neuesten Nachricht.
11. **`frontend/app.js` ist jetzt ein ES-Modul**, damit die gemeinsame Datei ohne Build-Schritt eingebunden werden kann.
12. **Angepasste Tests:** `test_frontend.py` (Aufteilung der Skripte, Material-Spalte) und `test_seed.py` (zweite Migration). Alle übrigen sind unverändert.
