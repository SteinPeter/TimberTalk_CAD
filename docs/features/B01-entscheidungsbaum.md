# B01 – Entscheidungsbaum

## Ziel
Der Carport-Entscheidungsbaum wird aus der YAML in die Datenbank geladen, als Fragebogen ausgeliefert, und Antworten werden gegen Grenzen und Bedingungen geprüft.

## Was der Zimmerer danach kann
- Einen Entwurf anlegen und die Carport-Fragen beantworten.
- Sofort sehen, welche Fragen noch fehlen, welche Antwort ungültig ist und welche Wünsche das CAD-Modell noch nicht bauen kann.

## Abnahme
- [ ] Beim Start wird `seeds/carport.yaml` in die `cad_`-Tabellen geladen. Ein zweiter Start legt nichts doppelt an; eine neue `template_revision` wird zusätzlich gespeichert, die alte bleibt.
- [ ] `GET /api/cad/templates/carport` liefert nur gefragte Knoten (ohne `asked: false`), ohne Bedingungen und ohne `cad_alias`, und entspricht `docs/schnittstellen/beispiele/template_carport.json`.
- [ ] `POST /api/cad/designs` legt einen Entwurf mit der aktuellen `template_revision` an; `GET /api/cad/designs/{id}` liefert ihn, unbekannte ID → `404 not_found`.
- [ ] `PUT /api/cad/designs/{id}/answers` speichert die Antworten und liefert `visible_nodes`, `errors`, `warnings`, `complete` im Format aus `docs/schnittstellen.md`.
- [ ] `visible_if`, `required_if` und `confirm_if` werden im Backend ausgewertet (Test je Bedingung: z. B. `outer_max_width` nur sichtbar und Pflicht bei `width_limit_status = limited`; `inner_width` braucht Bestätigung ab 2 Stellplätzen).
- [ ] Werte außerhalb von `bounds`, falscher Typ, unbekannter Knoten und unbekannte Option ergeben je einen Fehler mit `node`, `code`, `meldung` auf Deutsch.
- [ ] Optionen mit `cad_supported: false` und Werte außerhalb `cad_supported_values` ergeben eine Warnung `cad_not_supported`, keinen Fehler.
- [ ] Beide Demo-Fälle (1 Stellplatz / 5°, 2 Stellplätze / 25°, Pultdach nach vorne) lassen sich vollständig beantworten: `complete: true`.
- [ ] Aus einem vollständigen Entwurf entsteht eine `job.json`, die den Beispieldateien entspricht (alle Aliase, nicht gefragte Werte aus `default`).

## Nicht dabei
- KI / Assistent (Antworten kommen per API oder Formular)
- FreeCAD-Aufruf und Stückliste (B02)
- Fachliche Grenzen (`bounds` bleiben `representation_only` bis Woche 3)
- Anbindung an Team A (`bridge.py`)
- Bearbeiten des Entscheidungsbaums über die Oberfläche

## Neues Konzept fürs Team
- **Seed-Daten**: Der Baum steht versioniert als YAML im Repo und wird beim Start in die Datenbank geladen. Was gefragt wird, ändert man in der YAML, nicht im Code.
- **Bedingungen als Daten**: `visible_if`, `required_if`, `confirm_if` sind kleine Ausdrücke (`all`, `node`, `operator`, `value`), die eine einzige Funktion im Backend auswertet. Das Frontend wertet sie nie aus.
