# TimberTalk CAD

Modul B von TimberTalk: Eine KI beantwortet einen Entscheidungsbaum, und daraus entstehen ein parametrisches Modell, eine CAD-Datei und die Stückliste.
Daneben gibt es ein freies Modell: Man beschreibt ein Bauwerk in eigenen Worten, die KI liefert eine Bauteilliste, und unser Code baut daraus Modell und Stückliste.
Das Repo läuft später als Addon und liest die SQLite-Datenbank von Modul A (Team A).

## Starten und testen
**Den Server immer im Ordner `backend/` starten.** Die Pfade in den Einstellungen (Datenbank, Entwürfe, `.env`) gelten relativ zum Startordner; wer woanders startet, bekommt `503 db_missing`.

Im Ordner `backend/`:
```
uv venv -p 3.12 && uv pip install -e ".[dev]"   # installieren
uv run uvicorn timbertalk_cad.main:app --reload  # starten → http://127.0.0.1:8000
uv run pytest                                     # testen
```
Der Datenbankpfad steht in `TIMBERTALK_DB_PATH` (siehe `.env.example`, Standard `data/timbertalk.db` relativ zu `backend/`).
Die App legt diese Datei nie an (sie gehört Team A). Für die Entwicklung ohne Team A einmal eine leere Datei anlegen:
```
mkdir -p data && touch data/timbertalk.db
```
Beim Start legt die App ihre `cad_`-Tabellen an und lädt die Entscheidungsbäume aus `timbertalk_cad/seeds/`. Ausprobieren: http://127.0.0.1:8000/docs

## Frontend
Das Backend liefert den Ordner `frontend/` selbst aus (http://127.0.0.1:8000/), die API liegt unter `/api/cad`. Deshalb ist **CORS bewusst nicht eingeschaltet**. Wer einen eigenen Dev-Server (z. B. Vite) auf einem anderen Port braucht, meldet sich bei Peter.

Antworten der API und Fehlercodes: `docs/schnittstellen.md`, Abschnitt 3. `GET /api/cad/designs/{id}/bom` und `…/files/{art}` antworten vor einem erfolgreichen Bau mit `404 not_built`.

Ist ein Entwurf vollständig und baubar, startet „Modell bauen“ den FreeCAD-Lauf (bis zu 120 s). Danach zeigt die Seite das echte 3D-Modell, Hinweise (z. B. überschrittene Außenmaße), die Stückliste und vier Downloads (PDF, CSV, FCStd, GLB). Die Entwurfsnummer steht als `?entwurf=<id>` in der Adresse, deshalb bleibt der Entwurf beim Neuladen erhalten.

Über den Umschalter oben kommt man zum zweiten Bereich „Freies Modell mit KI“ (`?modell=<id>`). Skripte: `app.js` (Fragebogen), `ki.js` (freies Modell), `bauteile.js` (Bauteil auswählen, ausblenden, ändern), `glb.js` (Bauteile aus der GLB-Datei weglassen), `verbrauch.js` (KI-Verbrauch), `gemeinsam.js` (Anfragen, 3D-Ansicht, Stückliste, Downloads). Es sind ES-Module ohne Build-Schritt.

### Bauteil anklicken und ändern
Im gebauten Modell ein Bauteil anklicken oder in der Liste „Bauteil“ wählen. Verdeckt die Dachplatte die Sparren, erst die Dachplatte wählen und „Dachplatte ausblenden“. Darunter schreibt man, was sich ändern soll:
- **Carport:** Die KI ändert Werte des Fragebogens (gilt für den ganzen Carport, mit „Rückgängig“) oder legt ein neues freies Modell an, wenn der Fragebogen den Wunsch nicht abdeckt. Der Carport bleibt dann, wie er ist.
- **Freies Modell:** in eigenen Worten mit KI, oder Querschnitt, Material und Löschen direkt und ohne Schlüssel.

Modelle, die vor dieser Funktion gebaut wurden, einmal neu bauen. Das GLB ist nur die Anzeige: Geändert werden Antworten oder Bauteilliste, danach baut FreeCAD neu.

### Was beim freien Modell geprüft wird
Nach jedem Bau prüft TimberTalk am fertigen Modell, ob alles verbunden ist, nichts ineinandersteckt, das Modell auf dem Boden steht und jedes Bauteil richtig aufliegt. Was auffällt, steht unter „Hinweise zum Modell“ und geht mit der nächsten Nachricht an die KI („Behebe die Hinweise“). Hinweise brechen den Bau nicht ab, manches ist gewollt, zum Beispiel ein Balken an einer Hauswand. **Das ist kein statischer Nachweis:** Querschnitte, Spannweiten und Lasten werden nicht geprüft.

### Automatische Korrektur
Findet die Prüfung nach einer Nachricht an die KI **neue** Fehler, schickt TimberTalk sie ohne Zutun an die KI zurück, höchstens zweimal. Solange steht „Das Modell wird korrigiert …“ da, Stückliste und Downloads kommen erst danach. Macht eine Korrektur es schlechter, gilt wieder die Fassung davor. Hinweise, die es schon vor dem Wunsch gab, bleiben, wie sie sind. Neuladen, direkte Änderungen ohne KI und „Modell erneut bauen“ lösen keine Korrektur aus. **Jede Runde kostet Token**, denn Verlauf und Modell gehen noch einmal an den Anbieter.

### Demo-Modell
Solange der aktuelle Antwortstand eines Entwurfs nicht gebaut ist, zeigt das Frontend `frontend/demo/carport_demo.glb` (grober Carport „1 Stellplatz, 5°“, ohne Kopfbänder, nicht maßhaltig). Bei laufendem Server: http://127.0.0.1:8000/demo/carport_demo.glb (`model/gltf-binary`). Ansehen z. B. mit `<model-viewer>`, three.js oder https://gltf-viewer.donmccurdy.com/ (Datei hineinziehen).
- Meter, Y nach oben, steht auf dem Boden, um den Ursprung zentriert. Vorne (niedrige Seite) zeigt nach +Z.
- Jedes Bauteil ist ein eigener Knoten mit Namen („Pfosten vorne links“, „Querträger hinten“, „Sparren 1“ … „Sparren 7“, „Dachplatte“) unter dem Knoten „Carport (Demo)“.

Neu erzeugen (im Ordner `backend/`, nur Standardbibliothek):
```
uv run python scripts/make_demo_glb.py
```
Ein Test prüft, dass die eingecheckte Datei zum Skript passt; nach einer Änderung am Skript die GLB mit einchecken.

## KI einrichten
Der Carport-Fragebogen läuft ohne KI. Für „Freies Modell mit KI“ und Änderungen in eigenen Worten braucht es mindestens einen Schlüssel.

**Schlüssel eintragen:** Beim Anbieter einen API-Schlüssel anlegen und **dort ein Ausgabenlimit setzen**. Den Schlüssel in `backend/.env` eintragen (Namen siehe `.env.example`), dann die Seite neu laden:
```
TIMBERTALK_ANTHROPIC_API_KEY=…
```
Schlüssel stehen nur in `backend/.env`, nie in `.env.example`, im Code oder in einem Issue: Das Repo ist öffentlich. Eine gesetzte Umgebungsvariable gleichen Namens geht vor, auch eine leere.

**Neue KI ergänzen:** Eintrag in `backend/timbertalk_cad/features/assistant/ki_modelle.yaml`, Schlüssel in `backend/.env`. `provider: anthropic` ist für Claude, `provider: openai` für alle Anbieter mit OpenAI-kompatibler Schnittstelle, auch Ollama auf dem Uni-Rechner (Beispiel in der Datei). Was die KI gesagt bekommt, steht in `systemtext.md` (freies Modell) und `systemtext_carport.md` (Änderung am Carport) daneben und lässt sich ohne Python ändern.

**Kosten:** Jede Nachricht kostet beim Anbieter Geld. Die Seite zeigt die Token je Modell, Korrekturversuche eingerechnet. Diese Zeile zählt nur beantwortete Nachrichten. Alle Aufrufe, auch gescheiterte, stehen je Projekt im Abschnitt „KI-Verbrauch“. Ein Limit in Euro gibt es bei uns nicht, nur beim Anbieter.

**Datenschutz:** Text, Verlauf und Bauteilliste, bei Änderungen am Carport auch Antworten und Stückliste, gehen an den Anbieter der gewählten KI. Keine Kundendaten eingeben.

**Nicht ins Netz stellen:** Den Server mit Schlüssel nicht mit `--host 0.0.0.0` starten. Es gibt keine Anmeldung, jeder im Netz könnte auf eure Kosten fragen.

**Tests** erreichen nie eine echte KI: `conftest.py` leert alle Schlüssel, geprüft wird gegen einen lokalen Testserver.

## Verbrauch melden
TimberTalk zählt die Token jedes KI-Aufrufs und zeigt sie je Projekt unter „KI-Verbrauch“. Auf Wunsch meldet es die Zahlen an den Uni-Server. Ohne Einrichtung wird nichts übertragen, alles andere läuft gleich.

**Einrichten:** Adresse und Zugang eures Betriebs in `backend/.env` eintragen und den Server neu starten:
```
TIMBERTALK_USAGE_URL=https://…
TIMBERTALK_USAGE_TOKEN=…
```
Die Adresse beginnt mit `https://` und hat keinen Pfad. `http://` geht nur auf dem eigenen Rechner (`127.0.0.1`, `localhost`, `[::1]`). Der Zugang gehört wie ein KI-Schlüssel nur in `backend/.env`. Was schon gezählt ist, geht nach dem Einrichten mit hinaus.

**Was übertragen wird:** je KI-Aufruf eine zufällige Nummer, der Projektcode, `cad`, der Name der KI, gesendete und erhaltene Token und der Tag. Nie Titel, Nachrichten, Maße, Entwurfsnummern oder Schlüssel. „Das wird übertragen“ auf der Seite zeigt den genauen Inhalt, der Vertrag steht in `docs/schnittstelle-server.md`.

**Projektcode:** Er ist zufällig und entsteht mit der ersten KI-Anfrage. Nur im Betrieb ist sichtbar, welches Projekt dahintersteht. Ein freies Modell aus einem Carport hat denselben Code wie der Carport.

**Was nicht mitgezählt wird:** Aufrufe ohne Antwort (Zeitablauf, keine Verbindung). Bei einem Zeitablauf kann der Anbieter trotzdem abrechnen, das erfahren wir nicht. Verbrauch von vor dieser Funktion fehlt ebenfalls.

**Server nicht erreichbar:** Die KI antwortet weiter. Die Meldungen warten in der Datenbank und gehen später hinaus.

## FreeCAD
FreeCAD läuft nie im Webserver, sondern als eigener Prozess `freecadcmd` (siehe `CLAUDE.md`). Das Backend sucht es so:
- `TIMBERTALK_FREECADCMD` gesetzt (in `.env` oder als Umgebungsvariable) → genau dieses Programm, z. B. `TIMBERTALK_FREECADCMD=C:\Program Files\FreeCAD 1.1\bin\FreeCADCmd.exe` oder `/usr/bin/freecadcmd`.
- leer → auf dem PATH nach `freecadcmd`, `FreeCADCmd` (`FreeCADCmd.exe`) und `freecad.cmd` (Snap-Paket unter Ubuntu).

Tests, die FreeCAD brauchen, tragen `@pytest.mark.freecad`. Ohne FreeCAD werden sie übersprungen (mit Grund in `pytest -rs`), `pytest` bleibt grün.
```
uv run pytest -m freecad -rs        # nur die FreeCAD-Tests
uv run pytest -m "not freecad"      # alle ohne FreeCAD
```

### FreeCAD installieren
FreeCAD 1.1 wird gebraucht. In jedem Fall: installieren, den Pfad zu `freecadcmd` finden, in `backend/.env` als `TIMBERTALK_FREECADCMD=<Pfad>` eintragen (oder als Umgebungsvariable setzen) und im Ordner `backend/` prüfen:
```
<Pfad zu freecadcmd> --version
uv run pytest -m freecad -rs
```

**Linux, micromamba** – geprüft mit FreeCAD 1.1.3, ohne Bildschirm, alle Tests grün:
```
micromamba create -n freecad -c conda-forge "freecad=1.1.*"
micromamba run -n freecad which freecadcmd   # diesen Pfad in TIMBERTALK_FREECADCMD eintragen
```

**Linux, Snap** – geprüft unter Ubuntu mit FreeCAD 1.1.4, alle Tests grün:
```
sudo snap install freecad
command -v freecad.cmd                       # /snap/bin/freecad.cmd, wird auch ohne TIMBERTALK_FREECADCMD gefunden
uv run pytest --basetemp=data/pytest-tmp     # im Ordner backend/
```
Das Snap hat ein eigenes `/tmp` und sieht das echte nicht. Ohne `--basetemp` scheitern die FreeCAD-Tests deshalb mit `result_missing`. Aus demselben Grund darf `TIMBERTALK_DESIGNS_DIR` nicht unter `/tmp` liegen; der Standard `data/designs` geht, wenn das Repo im Home-Ordner liegt.
Bekannte Einschränkung: Auf dem geprüften Rechner durfte der Adapter das Snap-FreeCAD beim Zeitlimit nicht beenden („Permission denied“). Statt `freecad_timeout` kam `freecad_failed`, und ein hängender Bau kann weiterlaufen. Für einen Server ist deshalb micromamba die bessere Wahl.

**Windows** – FreeCAD von https://www.freecad.org/downloads.php installieren. Der Pfad ist meist `C:\Program Files\FreeCAD 1.1\bin\FreeCADCmd.exe`; liegt er auf dem PATH, zeigt ihn `Get-Command FreeCADCmd.exe`. In der PowerShell:
```
$env:TIMBERTALK_FREECADCMD = "C:\Program Files\FreeCAD 1.1\bin\FreeCADCmd.exe"
& $env:TIMBERTALK_FREECADCMD --version
uv run pytest -m freecad -rs
```
Diese Anleitung ist noch nicht von Anfang bis Ende geprüft. Der Adapter braucht für die FreeCAD-Konfiguration einen ASCII-Pfad. Bei einem Unicode-Temp-Pfad versucht er den Ausgabeordner oder den öffentlichen Benutzerordner. Falls keiner geeignet ist, `TEMP` auf einen beschreibbaren ASCII-Ordner setzen.

**macOS** – FreeCAD von derselben Seite in den Ordner „Programme“ legen. `freecadcmd` liegt im App-Bundle:
```
export TIMBERTALK_FREECADCMD=/Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd
"$TIMBERTALK_FREECADCMD" --version
uv run pytest -m freecad -rs
```
Diese Anleitung ist noch nicht von Anfang bis Ende geprüft. Der Bau selbst lief in B02 unter macOS mit FreeCAD 1.1.4.

### Was ein Bau erzeugt
`POST /api/cad/designs/{id}/build` fordert alle vier Formate an: FCStd, CSV, PDF und GLB. Scheitert eines davon, gilt der ganze Bau als gescheitert (`export_failed`).

Der Adapter nimmt einen Auftrag mit `out_dir` entgegen und legt je Aufruf einen eigenen Laufordner darin an. Die Dateien in der Adapter-Antwort sind relativ zu `out_dir`. Die `result.json` im Laufordner referenziert ihre Dateien relativ zum Laufordner. Die FreeCAD-Ausgabe auf stdout ist kein Erfolgsnachweis.

Die CSV-Datei verwendet Semikolon und Dezimalkomma für deutsches Excel. Die JSON-Stückliste behält den Dezimalpunkt gemäß Schnittstellenvertrag.

## Glossar
- **Vorlage** – ein Bauteiltyp, den man entwerfen kann (z. B. Carport), mit seinem Entscheidungsbaum.
- **Entscheidungsbaum** – die Fragen zu einer Vorlage und wie sie aufeinander folgen; steht in der Datenbank.
- **Knoten** – eine einzelne Frage im Entscheidungsbaum mit ihren erlaubten Antworten.
- **Entwurf** – ein konkretes Projekt: die gegebenen Antworten und die daraus berechneten Parameter.
- **Bauteilliste** – alle Bauteile des gebauten CAD-Modells eines Entwurfs mit Maßen in mm, gelesen aus dem FreeCAD-Modell.
- **Freies Modell** – ein mit der KI beschriebenes Bauwerk samt Gespräch. Jede Antwort mit Bauteilen ist eine eigene Version mit eigenem Ordner `data/designs/ki-<id>/<nachricht-id>/`.
- **Projektcode** – 8 zufällige Zeichen (angezeigt als `K7M2-Q4XD`), unter denen der Uni-Server den Verbrauch eines Projekts sieht.
- **Stückliste** – die Bauteilliste zusammengefasst nach Bauteil, Querschnitt und Länge (Material, Menge, Volumen; später Preis). Quelle ist immer das CAD-Modell.
