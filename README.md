# TimberTalk CAD

Modul B von TimberTalk: Eine KI beantwortet einen Entscheidungsbaum, und daraus entstehen ein parametrisches Modell, eine CAD-Datei und die Stückliste.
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

Antworten der API und Fehlercodes: `docs/schnittstellen.md`, Abschnitt 3. `GET /api/cad/designs/{id}/bom` und `…/files/{art}` antworten bis B02 immer mit `404 not_built`.

### Demo-Modell
Solange noch nichts gebaut wird, zeigt das Frontend `frontend/demo/carport_demo.glb` (grober Carport „1 Stellplatz, 5°“, ohne Kopfbänder, nicht maßhaltig). Bei laufendem Server: http://127.0.0.1:8000/demo/carport_demo.glb (`model/gltf-binary`). Ansehen z. B. mit `<model-viewer>`, three.js oder https://gltf-viewer.donmccurdy.com/ (Datei hineinziehen).
- Meter, Y nach oben, steht auf dem Boden, um den Ursprung zentriert. Vorne (niedrige Seite) zeigt nach +Z.
- Jedes Bauteil ist ein eigener Knoten mit Namen („Pfosten vorne links“, „Querträger hinten“, „Sparren 1“ … „Sparren 7“, „Dachplatte“) unter dem Knoten „Carport (Demo)“.

Neu erzeugen (im Ordner `backend/`, nur Standardbibliothek):
```
uv run python scripts/make_demo_glb.py
```
Ein Test prüft, dass die eingecheckte Datei zum Skript passt; nach einer Änderung am Skript die GLB mit einchecken.

## FreeCAD
FreeCAD läuft nie im Webserver, sondern als eigener Prozess `freecadcmd` (siehe `CLAUDE.md`). Das Backend sucht es so:
- `TIMBERTALK_FREECADCMD` gesetzt (in `.env` oder als Umgebungsvariable) → genau dieses Programm, z. B. `TIMBERTALK_FREECADCMD=C:\Program Files\FreeCAD 1.1\bin\FreeCADCmd.exe` oder `/usr/bin/freecadcmd`.
- leer → auf dem PATH nach `freecadcmd`, `FreeCADCmd` (`FreeCADCmd.exe`) und `freecad.cmd` (Snap-Paket unter Ubuntu).

Tests, die FreeCAD brauchen, tragen `@pytest.mark.freecad`. Ohne FreeCAD werden sie übersprungen (mit Grund in `pytest -rs`), `pytest` bleibt grün.
```
uv run pytest -m freecad -rs        # nur die FreeCAD-Tests
uv run pytest -m "not freecad"      # alle ohne FreeCAD
```

## Glossar
- **Vorlage** – ein Bauteiltyp, den man entwerfen kann (z. B. Carport), mit seinem Entscheidungsbaum.
- **Entscheidungsbaum** – die Fragen zu einer Vorlage und wie sie aufeinander folgen; steht in der Datenbank.
- **Knoten** – eine einzelne Frage im Entscheidungsbaum mit ihren erlaubten Antworten.
- **Entwurf** – ein konkretes Projekt: die gegebenen Antworten und die daraus berechneten Parameter.
- **Bauteilliste** – alle Bauteile des gebauten CAD-Modells eines Entwurfs mit Maßen in mm, gelesen aus dem FreeCAD-Modell.
- **Stückliste** – die Bauteilliste zusammengefasst nach Bauteil, Querschnitt und Länge (Material, Menge, Volumen; später Preis). Quelle ist immer das CAD-Modell.
