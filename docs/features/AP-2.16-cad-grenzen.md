# AP-2.16 – CAD-Grenzen und Betrieb ohne Oberfläche

## Ziel

Bei abgelehnten Eingaben erklärt die Meldung, welches Maß zu ändern ist. Bei Betriebsfehlern zeigt sie, ob ein erneuter Versuch sinnvoll ist oder jemand die Installation prüfen muss.

## Abnahme

- Bei zu kleiner lichter Breite oder Tiefe erscheinen der eingegebene Wert, das zur Pfostenbreite passende Mindestmaß und mögliche Korrekturen.
- Die Codes in `errors[].code` bleiben für API und Tests verwendbar. Technische Details zu Start- und Ergebnisfehlern stehen im Serverprotokoll.
- Die [Messreihe](../messungen/AP-2.16-grenzen.md) dokumentiert geometrische Befunde. Die Messwerte stammen aus zwei Beispielkonfigurationen. Freigaben für weitere Grenzregeln und statische Vorgaben erfolgen separat.

## FreeCAD ohne Oberfläche betreiben

1. FreeCAD 1.1.4 installieren. Den Pfad zur Kommandozeilenversion im Terminal mit `--version` prüfen. Bei Bedarf `TIMBERTALK_FREECADCMD` auf die ausführbare Datei setzen. Windows verwendet `FreeCADCmd.exe`, macOS die Datei `Contents/Resources/bin/freecadcmd` im App-Bundle. Bei Linux/Snap den Launcher `freecad.cmd` verwenden. Plattformbeispiele stehen in der [README](../../README.md).
2. Den Server aus `backend/` starten. Der Dienst braucht Schreibrechte im Ausgabe- und Temp-Ordner. Unter Windows muss der Pfad für die temporären FreeCAD-Konfigurationsdateien ASCII-Zeichen verwenden. Bei Umlauten im Temp-Pfad probiert der Adapter den Ausgabeordner und danach den öffentlichen Benutzerordner. Falls nötig `TEMP` auf einen beschreibbaren Pfad ohne Umlaute setzen.
3. Der Adapter startet FreeCAD separat, mit eigener Konfiguration und einem eigenen Laufordner pro Auftrag. Bei einem Fehler den aktuellen Laufordner prüfen. Maßgeblich sind `ok`, `files` und `errors` in dessen `result.json`. Zum Prüfen unter `backend/` die FreeCAD-Tests mit `uv run pytest -m freecad -rs` ausführen.

| Fehlercode | Prüfung |
| --- | --- |
| `freecad_failed` | Programmdatei, Aufruf und Schreibrechte prüfen. Bei einem Startfehler enthält das Serverprotokoll technische Details. |
| `freecad_timeout` | Der Prozess hat das Standardlimit von 120 Sekunden überschritten. Erneut bauen und bei Wiederholung Prozess und Eingaben prüfen. |
| `result_missing` | Protokoll und Laufordner auf fehlende oder ungültige `result.json` und fehlende Ausgabedateien prüfen. |
| `params_invalid` | Die Meldung in `result.json` lesen und den genannten Wert korrigieren. |
| `export_failed` | Die im Ergebnis genannte Ausgabe und die Schreibrechte des Laufordners prüfen. |

## Meldungsvorschläge zu den Messbefunden

Diese Texte sind für die Abstimmung mit Peter vorgesehen. Die Prüfungen R1 bis R3 sind Vorschläge aus der Messreihe.

| Befund | Meldungsvorschlag |
| --- | --- |
| Kopfband reicht bis auf den Boden (R1) | Die schräge Strebe zwischen Pfosten und Träger reicht bis zum Boden. Erhöhen Sie die lichte Höhe oder lassen Sie die Länge der Strebe prüfen. |
| Kopfbänder stoßen zusammen (R2) | Die schrägen Streben zwischen den Pfosten stoßen zusammen. Erhöhen Sie die lichte Breite oder lassen Sie die Länge der Streben prüfen. |
| Sparren liegen ineinander (R3) | Die Dachsparren liegen zu dicht beieinander. Lassen Sie Sparrenbreite und Sparrenabstand prüfen. |
