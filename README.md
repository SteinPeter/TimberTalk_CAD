# TimberTalk CAD

Modul B von TimberTalk: Eine KI beantwortet einen Entscheidungsbaum, und daraus entstehen ein parametrisches Modell, eine CAD-Datei und die Stückliste.
Das Repo läuft später als Addon und liest die SQLite-Datenbank von Modul A (Team A).

## Starten und testen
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

## Glossar
- **Vorlage** – ein Bauteiltyp, den man entwerfen kann (z. B. Carport), mit seinem Entscheidungsbaum.
- **Entscheidungsbaum** – die Fragen zu einer Vorlage und wie sie aufeinander folgen; steht in der Datenbank.
- **Knoten** – eine einzelne Frage im Entscheidungsbaum mit ihren erlaubten Antworten.
- **Entwurf** – ein konkretes Projekt: die gegebenen Antworten und die daraus berechneten Parameter.
- **Bauteilliste** – alle Bauteile des gebauten CAD-Modells eines Entwurfs mit Maßen in mm, gelesen aus dem FreeCAD-Modell.
- **Stückliste** – die Bauteilliste zusammengefasst nach Bauteil, Querschnitt und Länge (Material, Menge, Volumen; später Preis). Quelle ist immer das CAD-Modell.
