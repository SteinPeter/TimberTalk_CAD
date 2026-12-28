# B04 – Carport-Frontend

## Ziel

Carport-Entwürfe im Browser von Hand erfassen, durch das Backend prüfen und in 3D ansehen.

## Was der Zimmerer danach kann

- Einen Entwurf beginnen und die Fragen der aktuellen Vorlage bearbeiten.
- Einen der beiden Demo-Fälle laden und Backend-Meldungen an der zugehörigen Frage lesen.
- Die 3D-Vorschau drehen und zoomen.
- Seit dem Catch-up: das Modell bauen, Hinweise und Stückliste ansehen, vier Dateien herunterladen.

## Abnahme

- Beide Demo-Fälle ergeben mit der aktuellen Carport-Vorlage (`0.1.0-draft.7`) einen vollständigen Entwurf.
- Ein ungültiger Wert für die lichte Innenbreite löst eine Meldung am Feld aus.
- Bei `404 not_built` lädt der Viewer das gekennzeichnete Demo-Modell.
- Review durch Peter steht aus.

## Umfang

Der Viewer nutzt ein GLB aus der Entwurfs-API, sobald die Datei verfügbar ist. Seit dem Catch-up startet der Knopf „Modell bauen“ den Bau über `POST /api/cad/designs/{id}/build` (siehe `catchup-b02-b04.md`).

## Technische Einbindung

FastAPI liefert Oberfläche und API unter derselben Adresse aus. Das Formular verwendet die vom Backend ermittelten sichtbaren Knoten. Jedes Speichern ersetzt sämtliche Antworten und Bestätigungen. Der 3D-Viewer wird über eine fest versionierte CDN-Adresse geladen.

Das Aussehen folgt seit `feature/design-team-a` dem Design von Team A, siehe [Oberfläche im Design von Team A](oberflaeche-wie-team-a.md).
