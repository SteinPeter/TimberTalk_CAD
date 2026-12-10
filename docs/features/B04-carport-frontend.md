# B03 – Carport-Frontend

## Ziel

Carport-Entwürfe im Browser von Hand erfassen, durch das Backend prüfen und in 3D ansehen.

## Was der Zimmerer danach kann

- Einen Entwurf beginnen und die Fragen der aktuellen Vorlage bearbeiten.
- Einen der beiden Demo-Fälle laden und Backend-Meldungen an der zugehörigen Frage lesen.
- Die 3D-Vorschau drehen und zoomen.

## Abnahme

- Beide Demo-Fälle ergeben mit der Carport-Vorlage Draft 6 einen vollständigen Entwurf.
- Ein ungültiger Wert für die lichte Innenbreite löst eine Meldung am Feld aus.
- Bei `404 not_built` lädt der Viewer das gekennzeichnete Demo-Modell.
- Review durch Peter steht aus.

## Umfang

Der Viewer nutzt ein GLB aus der Entwurfs-API, sobald die Datei verfügbar ist. Das Frontend stößt selbst keinen CAD-Bau an.

## Technische Einbindung

FastAPI liefert Oberfläche und API unter derselben Adresse aus. Das Formular verwendet die vom Backend ermittelten sichtbaren Knoten. Jedes Speichern ersetzt sämtliche Antworten und Bestätigungen. Der 3D-Viewer wird über eine fest versionierte CDN-Adresse geladen.
