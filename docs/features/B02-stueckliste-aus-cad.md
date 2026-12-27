# B02 – Stückliste aus dem CAD-Modell

## Ziel
Aus einer `job.json` entstehen ohne Oberfläche ein FreeCAD-Modell, die Stückliste aus seinen Bauteilen, CSV und PDF.

## Was der Zimmerer danach kann
- Einen vollständig beantworteten Entwurf bauen lassen und die Stückliste im Browser sehen.
- FCStd, CSV und PDF herunterladen.

## Abnahme
- [x] Aus einem vollständigen Entwurf (B01) entsteht eine `job.json`, die den Beispieldateien entspricht (alle Aliase, nicht gefragte Werte aus `fixed_values`). *(aus B01 hierher verschoben)*
- [x] `freecadcmd` mit `cad/`-Einstieg und `docs/schnittstellen/beispiele/job_1_stellplatz_5grad.json` schreibt `carport.FCStd`, `stueckliste.csv`, `stueckliste.pdf` und `result.json` in `out_dir`, ohne Oberfläche.
- [x] Die `bom` in `result.json` für 1 Stellplatz / 5° stimmt mit `result_ok_1_stellplatz.json` überein (Bauteile, Querschnitte, Längen, Anzahlen; Volumen auf 6 Stellen).
- [x] Für 2 Stellplätze / 25°: 6 Pfosten, 8 Kopfbänder, 12 Sparren, hinterer Pfosten 4897 mm.
- [ ] Die Vorlage bleibt unverändert: Prüfsumme der Vorlagendatei vor und nach dem Bau gleich. *(Entfällt: Das Bauskript baut das Modell jedes Mal neu und öffnet keine Vorlage.)*
- [x] `lichte_breite` von 3200 auf 4200 mm ändern ändert Querträgerlänge (3480 → 4480 mm) und Sparrenanzahl in der Stückliste.
- [x] Ungültige Werte (z. B. `lichte_breite` 260 bei `pfosten` 140) ergeben `ok: false` und eine deutsche Meldung wie in `result_fehler.json`; im Backend als `422` mit `{node, code, meldung}`.
- [ ] Überschreitet FreeCAD das Zeitlimit, wird der Prozess beendet und `504 freecad_timeout` gemeldet. *(Offen: bisher nur mit nachgestelltem Zeitlimit getestet. Mit dem Snap-FreeCAD durfte der Adapter den Prozess nicht beenden, siehe README.)*
- [x] `POST /api/cad/designs/{id}/build`, `GET …/bom` und `GET …/files/{fcstd|csv|pdf}` arbeiten wie in `docs/schnittstellen.md`.
- [x] Tests mit FreeCAD tragen `@pytest.mark.freecad`; ohne FreeCAD bleibt `pytest` grün (Adapter-Tests mit Platzhalter-`result.json`).

Haken gesetzt am 27.12.2026 (`feature/catchup`, Linux, FreeCAD 1.1.4 als Snap).

## Vorarbeiten (chore/teamstart-woche1)
- `GET …/designs/{id}/bom` und `GET …/designs/{id}/files/{art}` gab es zuerst als Platzhalter. B02 hat sie durch die echte Logik ersetzt und `POST …/build` ergänzt.
- `settings.py` kennt `freecadcmd` (`TIMBERTALK_FREECADCMD`, leer = auf dem PATH suchen) und `designs_dir` (`TIMBERTALK_DESIGNS_DIR`, Standard `data/designs`); `find_freecadcmd()` liefert den Pfad oder `None`. Die Ordner legt der Bau an.
- Tests mit `@pytest.mark.freecad` werden ohne FreeCAD automatisch übersprungen (`conftest.py`).
- Verschiedene Werte für einen gemeinsamen `cad_alias` (Pfosten, offener Punkt 1) ergeben schon die Warnung `cad_not_supported`; der Bau muss sie ablehnen wie jede `cad_not_supported`.

## Stand CAD-Teil
Gebaut und in `main`; offene Punkte stehen unter „Abnahme“. Teile: `cad/run_job.py` (job.json lesen und prüfen, result.json immer schreiben), `cad/build_carport.py` (Teil A des Makros v2 ohne Oberfläche), `cad/read_bom.py` (Stückliste, Kennwerte und Prüfungen aus den Bauteilen des Modells). Für 1 Stellplatz / 5° ist `bom` gleich `result_ok_1_stellplatz.json`; 2/25° und 3200 → 4200 mm stimmen ebenfalls (`cad/test_run_job_freecad.py`).

### Stand der Integration

CSV und PDF entstehen im FreeCAD-Prozess aus der ausgelesenen Stückliste.
In B02 forderte der API-Bau FCStd, CSV und PDF an. Seit B03 fordert er auch GLB an;
der Runner ruft dafür `cad/export_glb.py` auf und meldet `export_failed`, wenn der
Export scheitert.

Die Korrektur der Kopfbänder ist seit Commit `7361c40` enthalten.
Beide Beispiel-Carports sind über `POST /build`, die Stückliste und die
Datei-Downloads unter macOS mit FreeCAD 1.1.4 geprüft. Der jeweils
gespeicherte Bau gehört zum aktuellen Antwortstand des Entwurfs.

### Hinweise für den Adapter (unter Windows mit freecadcmd 1.1.4 nachgestellt)
| Fall | Verhalten |
|---|---|
| `out_dir`, `TIMBERTALK_JOB` mit „ü“ oder 测试 | funktioniert (Test `test_non_ascii_out_dir`) |
| Pfad zu `run_job.py` mit „ö“ | Skript läuft **nicht** („[Unknown file]“), aber Exit 0, keine result.json |
| Pfad zu `run_job.py` mit 测试 | Absturz („Application unexpectedly terminated“), Exit 1 |
| `--user-cfg`/`--system-cfg` in einem Pfad mit „ü“ | freecadcmd startet nicht, Exit 101 |
| unbehandelte Ausnahme in einem Skript | Exit **0** |
| Ausgabe auf stdout/stderr | in der ANSI-Codepage (z. B. GBK), nicht UTF-8 |

Vorschläge:
- Erfolg nur an `result.json` erkennen, nicht am Exit-Code; fehlt sie: `result_missing` (wie im Vertrag).
- Skriptpfad und cfg-Dateien ASCII halten; sonst den Prozess mit `cwd` = Ordner von `run_job.py` und relativem Namen `run_job.py` starten oder den 8.3-Kurznamen nehmen (beides nachgestellt, läuft).
- stdout/stderr als Bytes lesen und mit `errors="replace"` dekodieren, nur fürs Log. `run_job.py` stellt seine eigene Ausgabe auf `errors="backslashreplace"` um, damit eine Meldung mit „ü“ nicht vor dem Schreiben von result.json abbricht.
- result.json wird über eine eindeutige Hilfsdatei `result.json.<zufall>.tmp` im selben Ordner + Umbenennen geschrieben; scheitert das, wird die Hilfsdatei gelöscht. Eine übrig gebliebene `result.json.*.tmp` bedeutet also einen harten Abbruch (z. B. Zeitlimit).
- Offen für die Integration: eigener Laufordner je Bau und Erkennen einer alten result.json aus einem früheren Lauf (z. B. vorher löschen) – regeln Adapter und CAD-Teil gemeinsam.

## Nicht dabei
- KI
- GLB-Export und 3D-Ansicht (B03)
- Preise und Bestellmengen mit Verschnitt
- Statik, Holzbauregeln, Zuschnitt mit Gehrungen
- Anbindung an Team A

## Neues Konzept fürs Team
- **Prozessgrenze statt Import**: Das Backend startet `freecadcmd` als eigenen Prozess mit Zeitlimit und spricht nur über `job.json`/`result.json` mit ihm. So stürzt der Webserver nie mit FreeCAD ab, und beide Seiten lassen sich getrennt testen.
- **Stückliste aus der Geometrie**: Längen und Volumen werden aus den Bauteilen des gebauten Modells gelesen (`Shape.Volume`), nicht parallel berechnet. Modell und Liste können so nicht auseinanderlaufen.

## Lokaler Integrationsstand des Adapters und Exports

`cad/adapter.py` liest FreeCAD-Ergebnisse ausschließlich aus einem neuen
Laufordner und begrenzt die Laufzeit. `cad/export_bom.py` schreibt CSV und
PDF ohne zusätzliche Abhängigkeiten im FreeCAD-Prozess. Pfade in der
Adapter-Antwort sind relativ zum Entwurfsordner, während die gespeicherte
result.json Pfade relativ zum Laufordner enthält. Die Signatur, Exportseite
und GLB-Fehlerbehandlung sind Vorschläge zur Abstimmung mit Peter.

Alte erfolgreiche Laufordner bleiben vorerst erhalten, damit Downloads,
die bereits einen Pfad geöffnet haben, beim Neubau weiter funktionieren.
Eine Aufbewahrungsregel mit sicherer Bereinigung ist ein Folgepunkt.
