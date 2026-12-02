# B02 – Stückliste aus dem CAD-Modell

## Ziel
Aus einer `job.json` entstehen ohne Oberfläche ein FreeCAD-Modell, die Stückliste aus seinen Bauteilen, CSV und PDF.

## Was der Zimmerer danach kann
- Einen vollständig beantworteten Entwurf bauen lassen und die Stückliste im Browser sehen.
- FCStd, CSV und PDF herunterladen.

## Abnahme
- [ ] Aus einem vollständigen Entwurf (B01) entsteht eine `job.json`, die den Beispieldateien entspricht (alle Aliase, nicht gefragte Werte aus `fixed_values`). *(aus B01 hierher verschoben)*
- [ ] `freecadcmd` mit `cad/`-Einstieg und `docs/schnittstellen/beispiele/job_1_stellplatz_5grad.json` schreibt `carport.FCStd`, `stueckliste.csv`, `stueckliste.pdf` und `result.json` in `out_dir`, ohne Oberfläche.
- [ ] Die `bom` in `result.json` für 1 Stellplatz / 5° stimmt mit `result_ok_1_stellplatz.json` überein (Bauteile, Querschnitte, Längen, Anzahlen; Volumen auf 6 Stellen).
- [ ] Für 2 Stellplätze / 25°: 6 Pfosten, 8 Kopfbänder, 12 Sparren, hinterer Pfosten 4897 mm.
- [ ] Die Vorlage bleibt unverändert: Prüfsumme der Vorlagendatei vor und nach dem Bau gleich.
- [ ] `lichte_breite` von 3200 auf 4200 mm ändern ändert Querträgerlänge (3480 → 4480 mm) und Sparrenanzahl in der Stückliste.
- [ ] Ungültige Werte (z. B. `lichte_breite` 260 bei `pfosten` 140) ergeben `ok: false` und eine deutsche Meldung wie in `result_fehler.json`; im Backend als `422` mit `{node, code, meldung}`.
- [ ] Überschreitet FreeCAD das Zeitlimit, wird der Prozess beendet und `504 freecad_timeout` gemeldet.
- [ ] `POST /api/cad/designs/{id}/build`, `GET …/bom` und `GET …/files/{fcstd|csv|pdf}` arbeiten wie in `docs/schnittstellen.md`.
- [ ] Tests mit FreeCAD tragen `@pytest.mark.freecad`; ohne FreeCAD bleibt `pytest` grün (Adapter-Tests mit Platzhalter-`result.json`).

## Vorarbeiten (chore/teamstart-woche1)
- `GET …/designs/{id}/bom` und `GET …/designs/{id}/files/{art}` gibt es als **Platzhalter** in `features/designs/api.py` (`not_found`, `unknown_file_type`, sonst immer `not_built`). B02 ersetzt sie durch die echte Logik; `service.is_built()` ist die Stelle dafür. `POST /build` kommt erst mit B02.
- `settings.py` kennt `freecadcmd` (`TIMBERTALK_FREECADCMD`, leer = auf dem PATH suchen) und `designs_dir` (`TIMBERTALK_DESIGNS_DIR`, Standard `data/designs`); `find_freecadcmd()` liefert den Pfad oder `None`. Die Ordner legt B02 an.
- Tests mit `@pytest.mark.freecad` werden ohne FreeCAD automatisch übersprungen (`conftest.py`).
- Verschiedene Werte für einen gemeinsamen `cad_alias` (Pfosten, offener Punkt 1) ergeben schon die Warnung `cad_not_supported`; der Bau muss sie ablehnen wie jede `cad_not_supported`.

## Nicht dabei
- KI
- GLB-Export und 3D-Ansicht (B03)
- Preise und Bestellmengen mit Verschnitt
- Statik, Holzbauregeln, Zuschnitt mit Gehrungen
- Anbindung an Team A

## Neues Konzept fürs Team
- **Prozessgrenze statt Import**: Das Backend startet `freecadcmd` als eigenen Prozess mit Zeitlimit und spricht nur über `job.json`/`result.json` mit ihm. So stürzt der Webserver nie mit FreeCAD ab, und beide Seiten lassen sich getrennt testen.
- **Stückliste aus der Geometrie**: Längen und Volumen werden aus den Bauteilen des gebauten Modells gelesen (`Shape.Volume`), nicht parallel berechnet. Modell und Liste können so nicht auseinanderlaufen.
