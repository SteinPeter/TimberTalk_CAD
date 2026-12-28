# Oberfläche im Design von Team A

Steckbrief und Arbeitsauftrag in einem. Stand: Team B `main` `abd4eb5`, Design von Team A (`SteinPeter/TimberTalk`) `main` `b237e42`.

## Ziel
Unsere CAD-Oberfläche bekommt das Design von TimberTalk (Team A). **Nur das Design:** Aufbau, Funktionen und Code-Struktur bleiben, wie sie sind.

## Was der Zimmerer danach kann
- TimberTalk und CAD als zusammengehörig erkennen: gleiche Farben, Schrift, Knöpfe, Felder, Hell- und Dunkelmodus.
- Alles, was heute geht, geht genauso weiter.

## Zielbild
Bilder in `docs/features/bilder/`: `cad-zielbild-hell.png`, `-dunkel.png`, `-handy.png`, `-ergebnis.png`. Sie zeigen unsere echte Seite mit einem Probe-Stylesheet. Dafür reichten `styles.css` und zwei Zeilen in `index.html`. Die Bilder geben die Richtung vor, nicht jeden Pixel.

## Grenzen
- Geändert werden `frontend/styles.css` und kleine Stellen in `frontend/index.html`. In `app.js` höchstens sichtbare Texte und Klassennamen, keine Logik.
- **Nicht** übernehmen: Reiter, Leiste links, Kalender, Projekte, Buchungen, Anmeldung, Glocke, Konto, Ordnerstruktur oder JavaScript von Team A.
- Keine neuen Dateien im Frontend, keine neuen Abhängigkeiten, kein Framework.
- Backend, API, Fragebogen und das Repo von Team A bleiben unberührt.

---

## Ablauf (Git)
1. `git status`: Erlaubt sind nur diese Datei und die vier Bilder als unversionierte Dateien. Sonst **anhalten und nachfragen**.
2. `git fetch origin`, `git switch main`, `git pull --ff-only`, `git switch -c feature/design-team-a`. Gibt es den Branch schon, nachfragen.
3. In `backend/`: `uv run pytest -rs`. Ist der Ausgangsstand rot, nachfragen.
4. Steckbrief und Bilder als ersten Commit, danach das Design, danach die Doku.
5. Pushen. Nicht nach `main` mergen, keinen PR anlegen, sondern den PR-Text ausgeben.

**Vorlage ansehen:** Der lokale Ordner `../../TimberTalk` steht auf einem alten Branch. Nur lesen:
```
git -C ../../TimberTalk fetch origin
git -C ../../TimberTalk show b237e42:frontend/style.css
git -C ../../TimberTalk show b237e42:docs/features/F00f-oberflaeche.md
```
Team A gestaltet mit dem Skill `apple-design`. Ist er unter `~/.claude/skills/apple-design` installiert, laden und die Seite damit durchsehen. Fehlt er, ohne ihn arbeiten und das im Bericht nennen.

---

## Design

**Farben** als CSS-Variablen mit denselben Namen und Werten wie bei Team A. Sonst keine festen Farbwerte in `styles.css`.

| Variable | Hell | Dunkel | Wofür |
|---|---|---|---|
| `--text` | `#2e241b` | `#f2e9dd` | Schrift |
| `--muted` | `#6e5f50` | `#bcae9d` | Nebentext |
| `--page` | `#f3ede3` | `#16110d` | Seite, Felder |
| `--card` | `#fffcf7` | `#231b15` | Karten, Leiste oben, Schrift auf Akzent |
| `--line` | `#e2dbd4` | `#4e3e30` | Rahmen |
| `--accent` | `#9a4f26` | `#e0a072` | Knöpfe, Markierungen |

Der Dunkelmodus folgt dem Gerät (`prefers-color-scheme`), `<meta name="color-scheme">` wird `light dark`. Die kräftigeren Werte für `prefers-contrast: more` aus der Vorlage mitnehmen.

**Bausteine**
- **Schrift:** `system-ui, sans-serif`, Zeilenhöhe 1.5. Überschrift 1.75rem. Fließtext 1rem, Hilfetexte mindestens 0.875rem (heute 11–12 px, zu klein).
- **Leiste oben:** 3.5rem hoch, `--card`, Linie darunter. Statt des blauen „T“ das Dach-Zeichen aus `index.html` von Team A (`brand-mark`), daneben „TimberTalk“ und „CAD-Konfigurator“. Rechts bleibt die Verbindungsanzeige, in gedämpfter Schrift.
- **Karten:** `--card`, 1px `--line`, Radius 0.5rem, kein Schatten.
- **Knöpfe:** mindestens 2.75rem hoch, Radius 0.375rem, Schriftstärke 600. Hauptknopf gefüllt in `--accent` mit Schrift in `--card`, Nebenknopf nur mit Rahmen.
- **Felder:** mindestens 2.75rem hoch, Grund `--page`, Rahmen `--line`, Beschriftung darüber in 600.
- **Meldungen, Prüfergebnis und Hinweise:** Rahmen mit 4px-Balken links in `--accent`. Fehler sind zusätzlich fett, nicht rot. So macht es Team A, und es ist nicht nur an der Farbe erkennbar.
- **Tabelle:** Kopf in `--muted`, nur waagerechte Linien, Zahlen rechtsbündig mit `tabular-nums`.
- **Fokus:** 2px Umriss in `--accent` mit 2px Abstand, überall sichtbar.

**3D-Ansicht:** Das gebaute GLB hat keine Farben und erscheint hellgrau. Auf `--page` ist es im hellen Modus kaum zu sehen. Geprüft und gut erkennbar, auch im Dunkeln:
```css
.viewer-frame { background: color-mix(in srgb, var(--muted) 45%, var(--card)); }
```

**Texte:** durchgehend „Sie“ wie in den Hilfetexten und bei Team A. Heute mischt die Seite „du“ und „Sie“. Sonst keine Texte ändern.

**Doku:** In `CLAUDE.md` zwei Sätze ergänzen: Das Aussehen folgt Team A, Farben stehen nur als Variablen in `frontend/styles.css`. Im B04-Steckbrief einen Satz mit Verweis hierher.

---

## Abnahme
- [x] Seite neben den Zielbildern verglichen, in hell und dunkel.
- [x] Im Browser durchgespielt: neuer Entwurf, beide Demos, Fehler am Feld (`5.000`), Breite bestätigen, Bauen, Hinweise, Stückliste, vier Downloads, Neuladen mit `?entwurf=<id>`.
- [x] Demo-Modell und gebautes Modell sind in hell und dunkel gut zu erkennen.
- [x] Bei 1400, 768, 375 und 320 px kein waagerechtes Scrollen, alles mit der Tastatur erreichbar.
- [x] Text hat überall mindestens 4,5:1 Kontrast.
- [x] `git diff main -- frontend/app.js` zeigt nur Texte oder Klassennamen, keine Logik.
- [x] `uv run pytest` ist grün, ohne geänderte Tests.
- [x] Screenshots vorher und nachher sind angesehen. Was nicht geprüft werden konnte, steht offen im Bericht.

Haken gesetzt am 27.12.2026 (`feature/design-team-a`, Linux, Firefox 161 ohne Fenster, FreeCAD 1.1.4 als Snap). Nicht geprüft: Chrome, Safari, echtes Handy, Bildschirmleser. Der Skill `apple-design` war nicht installiert.

## Nicht dabei
Das technische Zusammenfügen mit Team A. Weil Farben und Namen der Variablen gleich sind, passt das Aussehen dann schon. Wie der CAD-Teil dort eingebaut wird, ist ein eigener Schritt.

## Neues Konzept fürs Team
- **Farben als Variablen:** Jede Farbe steht einmal oben in `styles.css`. Ändert Team A sein Design, ändern wir nur diese Werte.
