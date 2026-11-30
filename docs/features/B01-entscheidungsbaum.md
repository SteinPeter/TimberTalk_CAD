# B01 – Entscheidungsbaum

## Ziel
Der Carport-Entscheidungsbaum wird aus der YAML in die Datenbank geladen, als Fragebogen ausgeliefert, und Antworten werden gegen Grenzen und Bedingungen geprüft.

## Was der Zimmerer danach kann
- Einen Entwurf anlegen und die Carport-Fragen beantworten.
- Sofort sehen, welche Fragen noch fehlen, welche Antwort ungültig ist und welche Wünsche das CAD-Modell noch nicht bauen kann.

## Abnahme
- [x] Beim Start wird `seeds/carport.yaml` in die `cad_`-Tabellen geladen. Ein zweiter Start legt nichts doppelt an; eine neue `template_revision` wird zusätzlich gespeichert, die alte bleibt.
- [x] Eine fehlerhafte YAML bricht den Start mit einer Meldung ab, die Datei, Knoten und Fehler nennt.
- [x] `GET /api/cad/templates/carport` liefert nur gefragte Knoten (ohne `asked: false`), ohne Bedingungen und ohne `cad_alias`, und entspricht `docs/schnittstellen/beispiele/template_carport.json`.
- [x] `POST /api/cad/designs` legt einen Entwurf mit der aktuellen `template_revision` an; `GET /api/cad/designs/{id}` liefert ihn, unbekannte ID → `404 not_found`.
- [x] `PUT /api/cad/designs/{id}/answers` speichert die Antworten und liefert `visible_nodes`, `errors`, `warnings`, `complete` im Format aus `docs/schnittstellen.md`.
- [x] `visible_if`, `required_if` und `confirm_if` werden im Backend ausgewertet (Test je Bedingung: z. B. `outer_max_width` nur sichtbar und Pflicht bei `width_limit_status = limited`; `inner_width` braucht Bestätigung ab 2 Stellplätzen).
- [x] Werte außerhalb von `bounds`, falscher Typ, unbekannter Knoten und unbekannte Option ergeben je einen Fehler mit `node`, `code`, `meldung` auf Deutsch.
- [x] Optionen mit `cad_supported: false` und Werte außerhalb `cad_supported_values` ergeben eine Warnung `cad_not_supported`, keinen Fehler.
- [x] Beide Demo-Fälle (1 Stellplatz / 5°, 2 Stellplätze / 25°, Pultdach nach vorne) lassen sich vollständig beantworten: `complete: true`.
- [x] Fehlt die Datenbank-Datei, wird sie nicht angelegt; die Endpunkte antworten `503 db_missing`.
- [ ] ~~Aus einem vollständigen Entwurf entsteht eine `job.json` …~~ → verschoben nach B02 (siehe Abweichungen).

## Nicht dabei
- KI / Assistent (Antworten kommen per API oder Formular)
- `job.json`, FreeCAD-Aufruf und Stückliste (B02)
- Plausibilitätsregeln gegen CAD-Kennwerte (B02)
- Fachliche Grenzen (`bounds` bleiben `representation_only` bis Woche 3)
- Anbindung an Team A (`bridge.py`, `project_id` ohne Fremdschlüssel)
- Bestätigen eines Entwurfs (`status: confirmed`): Spalte vorhanden, kein Endpunkt
- Bearbeiten des Entscheidungsbaums über die Oberfläche

## Umsetzung
- **Tabellen** (`migrations/0001_entscheidungsbaum.sql`): `cad_template` (eine Zeile je Revision), `cad_decision` (Knoten), `cad_option`, `cad_plausibility_rule`, `cad_design`, `cad_answer`; Versionen der Migrationen in `cad_schema_version`. Bedingungen, Listen und Standardwerte stehen als JSON-Text, weil sie nur als Ganzes gelesen und nie per SQL gefiltert werden. Grenzen stehen als Dezimal-Text, damit SQLite sie nicht als `float` speichert.
- **Revisionen**: Jede `template_revision` ist eine eigene Zeile mit eigenen Knoten; genau eine ist `is_current`. Entwürfe zeigen auf ihre Zeile und werden immer gegen ihren eigenen Baum geprüft. Eine Prüfsumme über den Inhalt verhindert, dass dieselbe Revision mit anderem Inhalt geladen wird.
- **Prüfung**: `features/designs/rules.py` (reines Python). Regeln in `docs/schnittstellen.md`, Abschnitt 3.
- **Startablauf** (`main.py`, `lifespan`): YAML prüfen → falls die Datenbank-Datei existiert: Migrationen → Bäume laden.

## Abweichungen
- **`job.json` nicht gebaut**: Der Auftrag für B01 schließt `job.json` ausdrücklich aus; sie gehört zum FreeCAD-Aufruf (B02). Der Abnahmepunkt wandert nach B02.
- **Gemeinsamer `cad_alias`**: `cad_alias` muss eindeutig sein – außer, mehrere Knoten beschreiben dasselbe Maß (gleicher Typ, gleiche Einheit, gleicher Bezug). Nötig für `post_section_width`/`post_section_depth` → `pfosten` (offener Punkt 1). Beide Antworten werden getrennt gespeichert; wie sie zu einem CAD-Wert werden, entscheidet B02.
- **Ergänzungen der API** (nur zusätzliche Felder): `status`, `created_at`, `updated_at`, `fixed_values` (nicht gefragte Werte) und das Prüfergebnis auch bei POST und GET; neue Codes `not_asked`, `hidden_answer_ignored`, `db_missing`, `template_not_found`.
- **Beispiel `template_carport.json`**: jede Option hat jetzt `cad_supported` (auch wenn `true`).
- **`depends_on`** wird nur gespeichert, nicht ausgewertet.

## Neues Konzept fürs Team
- **Seed-Daten**: Der Baum steht versioniert als YAML im Repo und wird beim Start in die Datenbank geladen. Was gefragt wird, ändert man in der YAML, nicht im Code – und erhöht dabei `template_revision`.
- **Bedingungen als Daten**: `visible_if`, `required_if`, `confirm_if` sind kleine Ausdrücke (`all`, `node`, `operator`, `value`), die eine einzige Funktion im Backend auswertet. Das Frontend wertet sie nie aus.
- **Eigene Migrationen**: Team B führt seine Tabellen über nummerierte SQL-Dateien und die Tabelle `cad_schema_version`; die Datenbank von Team A bleibt unberührt.
