# TimberTalk CAD – Modul B

Modul B (LLM-CAD) lässt eine KI die Fragen eines Entscheidungsbaums aus der Datenbank beantworten und baut daraus Modell, CAD-Datei und Stückliste.

## Regeln
- Die API ruft nur den Service auf. Logik steht in `service.py` als normale Funktionen.
- Geld und Mengen sind `Decimal`, nie `float`.
- Kein Feature ohne Test und Steckbrief (`docs/features/`).
- Die KI wählt, der Code baut: Die KI liefert nur Antworten auf Knoten aus der Datenbank. Geometrie und Stückliste entstehen nur im FreeCAD-Bauskript unter `cad/`. Die Stückliste wird aus den Bauteilen des gebauten Modells gelesen, nie separat berechnet.
- FreeCAD wird nie in den Webserver importiert. Es läuft als eigener Prozess (`freecadcmd`) mit Zeitlimit; Austausch nur über `job.json`/`result.json` (`docs/schnittstellen.md`).
- Die CAD-Vorlage wird nie überschrieben. Jeder Entwurf bekommt einen eigenen Ordner `data/designs/<id>/`.
- Tests, die FreeCAD brauchen, tragen `@pytest.mark.freecad`.
- Was gefragt wird, steht in der Datenbank – nie fest im Code oder Prompt.
- Maße in Millimeter als ganze Zahl (`int`).
- Eigene Tabellen von Team B tragen die Vorsilbe `cad_`. Tabellen von Team A werden nur gelesen.
- Bezeichner auf Englisch, Kommentare und Doku auf Deutsch.
- Das Aussehen der Oberfläche folgt Team A (`docs/features/oberflaeche-wie-team-a.md`). Farben stehen nur als Variablen oben in `frontend/styles.css`.
- Funktionen statt Klassen, wo es geht. Keine versteckte Magie (keine Events, keine eigenen Dekoratoren).

## Ziel-Ordnerstruktur (Ordner erst mit ihrem Feature anlegen)
```
backend/timbertalk_cad/
├── features/
│   ├── templates/   # je models.py, service.py, api.py, test_*.py
│   ├── designs/
│   ├── assistant/
│   └── bom/
├── cad/
│   ├── build_carport.py  # Bauskript: Parameter → FreeCAD-Modell
│   ├── read_bom.py       # Stückliste aus den Bauteilen des Modells
│   ├── run_job.py        # Einstieg für freecadcmd: job.json → result.json
│   ├── export_bom.py     # CSV/PDF aus der ausgelesenen Stückliste
│   ├── export_glb.py     # 3D-Modell (GLB) aus den Bauteilen des Modells
│   └── adapter.py        # vom Backend aufgerufen: startet freecadcmd
├── bridge.py        # einzige Stelle, die Team A kennt
├── seeds/           # Entscheidungsbäume als YAML
└── migrations/
```

## Befehle (im Ordner `backend/`)
```
uv venv -p 3.12 && uv pip install -e ".[dev]"   # installieren
uv run uvicorn timbertalk_cad.main:app --reload  # starten → http://127.0.0.1:8000
uv run pytest                                     # testen
```

Baue nur, was im Steckbrief steht. Keine Vorarbeit für spätere Features.
