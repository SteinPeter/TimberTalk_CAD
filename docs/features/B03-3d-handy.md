# B03 – 3D aufs Handy

## Ziel
Das gebaute Carport-Modell lässt sich als GLB im Browser und am Handy in 3D ansehen und zusammen mit den anderen Dateien herunterladen.

## Was der Zimmerer danach kann
- Den Carport am Handy drehen und zoomen, um ihn mit dem Kunden durchzusprechen.
- FCStd, CSV, PDF und GLB vom Handy aus herunterladen.

## Abnahme
- [ ] Mit `"glb"` in `outputs` schreibt der FreeCAD-Lauf ohne Oberfläche `carport.glb`; `result.json` führt ihn unter `files.glb`.
- [ ] Das GLB enthält alle Bauteile der Stückliste (Anzahl Objekte = Summe `anzahl`), Maßstab in Metern bzw. korrekt skaliert (Dachbreite im Viewer gemessen = `dachbreite_mm`).
- [ ] `GET /api/cad/designs/{id}/files/glb` liefert `model/gltf-binary`.
- [ ] Die Entwurfsseite zeigt das Modell in 3D (drehen, zoomen) in aktuellem Chrome/Firefox am Rechner und in Safari (iOS) und Chrome (Android).
- [ ] Am Handy (Breite 375 px) ist die Seite ohne waagerechtes Scrollen bedienbar; alle vier Downloads sind erreichbar.
- [ ] Ohne gebautes Modell zeigt die Seite einen Hinweis statt eines leeren Viewers.

## Nicht dabei
- KI
- Bearbeiten des Modells im Browser
- AR-Ansicht
- Texturen, Maßketten oder Beschriftungen im 3D-Modell
- Anbindung an Team A

## Neues Konzept fürs Team
- **GLB (binäres glTF)**: Ein Austauschformat für 3D im Browser. FreeCAD exportiert es, ein Viewer (z. B. `<model-viewer>` oder three.js) zeigt es ohne Plugin an.
