# B03 – 3D aufs Handy

## Ziel
Das gebaute Carport-Modell lässt sich als GLB im Browser und am Handy in 3D ansehen und zusammen mit den anderen Dateien herunterladen.

## Was der Zimmerer danach kann
- Den Carport am Handy drehen und zoomen, um ihn mit dem Kunden durchzusprechen.
- FCStd, CSV, PDF und GLB vom Handy aus herunterladen.

## Abnahme
- [x] Mit `"glb"` in `outputs` schreibt der FreeCAD-Lauf ohne Oberfläche `carport.glb`; `result.json` führt ihn unter `files.glb`.
- [x] Das GLB enthält alle Bauteile der Stückliste (Anzahl Objekte = Summe `anzahl`), Maßstab in Metern bzw. korrekt skaliert (Dachbreite im Viewer gemessen = `dachbreite_mm`).
- [x] `GET /api/cad/designs/{id}/files/glb` liefert `model/gltf-binary`.
- [ ] Die Entwurfsseite zeigt das Modell in 3D (drehen, zoomen) in aktuellem Chrome/Firefox am Rechner und in Safari (iOS) und Chrome (Android). *(Geprüft nur in Firefox unter Linux. Chrome am Rechner, Safari auf iOS und Chrome auf Android sind offen.)*
- [ ] Am Handy (Breite 375 px) ist die Seite ohne waagerechtes Scrollen bedienbar; alle vier Downloads sind erreichbar. *(In Firefox bei 375 px Breite geprüft, auf einem echten Handy noch offen.)*
- [x] Ohne gebautes Modell zeigt die Seite einen Hinweis statt eines leeren Viewers.

Haken gesetzt am 27.12.2026 (`feature/catchup`, Linux, FreeCAD 1.1.4 als Snap).

## Stand CAD-Teil (AP-2.8, `feature/b03-cad-glb`)
- Machbarkeit geprüft (FreeCAD 1.1.4, `freecadcmd`): erst jedes Bauteil mit `Shape.tessellate` triangulieren, dann `Import.export`. Ergebnis: ein Knoten mit Mesh je Bauteil, Meter, Y nach oben, ohne Materialien. Ohne Triangulation entsteht still ein GLB ohne Geometrie.
- `cad/export_glb.py` (Ahmad) trianguliert die Bauteile der Stückliste, exportiert sie und prüft, dass das GLB genau so viele Mesh-Knoten enthält.
- `cad/run_job.py` ruft für `glb` `export_glb.export_glb(doc, out_dir)` auf; jede Ausnahme wird `export_failed`. Bei `bom_mismatch` wird wie bei CSV/PDF kein GLB geschrieben.
- Tests mit FreeCAD (`cad/test_run_job_freecad.py`): Mesh-Knoten im GLB = Summe `anzahl` (1 und 2 Stellplätze), Breite in X × 1000 = `dachbreite_mm`.
- Der API-Bau (`BUILD_OUTPUTS`) fordert `glb` mit an; `GET /api/cad/designs/{id}/files/glb` liefert `model/gltf-binary` (`features/designs/test_build.py`).

## Nicht dabei
- KI
- Bearbeiten des Modells im Browser
- AR-Ansicht
- Texturen, Maßketten oder Beschriftungen im 3D-Modell
- Anbindung an Team A

## Neues Konzept fürs Team
- **GLB (binäres glTF)**: Ein Austauschformat für 3D im Browser. FreeCAD exportiert es, ein Viewer (z. B. `<model-viewer>` oder three.js) zeigt es ohne Plugin an.
