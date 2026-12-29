# Selbstchecks für freie Modelle

Auftrag für Claude Code. Baut auf `ki-modell.md` auf. Alle Prüfungen laufen am gebauten FreeCAD-Modell, nicht am Text der KI.

## Ziel

TimberTalk erkennt nach jedem Bau, ob ein freies Modell auf dem Boden steht und ob jedes Bauteil richtig aufliegt. Heute prüft es nur, ob sich Teile berühren. Ein Balken, der nur an einem Ende gestützt ist, gilt deshalb als in Ordnung.

## Was der Zimmerer danach kann

- Lesen, welches Bauteil nicht richtig aufliegt und warum, zum Beispiel „Pfette 1 (nur an einer Stelle)“.
- Mit der nächsten Nachricht sagen „Behebe die Hinweise“. Die KI bekommt sie schon heute mitgeschickt.

## Entscheidungen

1. **Drei neue Hinweise, keine Fehler.** Der Bau wird nie abgebrochen. Manches ist gewollt oder im Modell nicht sichtbar, zum Beispiel ein Balken an einer Hauswand.
2. **Lage prüfen, nicht Tragfähigkeit.** Keine Meldung sagt, dass etwas hält. Eine Pfette 40 × 60 mm über 8 m bleibt ohne Hinweis. Das ist ein eigener Auftrag und braucht Werte von Ahmad.
3. **Die Zahlen sind technische Grenzen, keine Bauregeln und keine Normwerte.** So steht es auch im Code. Sie stehen als Konstanten oben in der Datei.
4. **Reine Rechnung ohne FreeCAD-Aufrufe.** Alle Bauteile sind Quader. Ecke, Achsen und Maße aus dem Modell genügen. So laufen die Tests auch ohne FreeCAD.
5. **Die zwei vorhandenen Prüfungen bleiben unverändert**, auch ihre Kennungen und Texte.
6. **Nur freie Modelle.** Die Prüfungen des Carports aus dem Fragebogen ändern sich nicht (siehe „Fund in der Carport-Vorlage“).

## Ablauf (Git)

1. `git fetch`, Branch `feature/selbstchecks` von `origin/main`. Diesen Steckbrief als ersten Commit aufnehmen.
2. Ein Commit je Paket, vor jedem Commit alle Tests, möglichst mit FreeCAD (`TIMBERTALK_FREECADCMD`).
3. Nur diesen Branch pushen. Kein Merge, kein Pull Request, kein Force-Push.
4. `backend/.env` nicht öffnen, nicht ausgeben und nicht ändern. Keinen echten KI-Aufruf machen und nichts an einen echten Server übertragen.

## Paket 1: Berührungen berechnen (`cad/supports.py`)

`read_parts()` gibt jedem Bauteil zusätzlich seinen Quader mit: Ecke und drei Achsen aus `obj.Placement`, Länge, Breite und Höhe aus dem Objekt. `supports.py` importiert FreeCAD nicht.

Für jedes Paar:

1. Vorauswahl über die achsparallelen Hüllen. Wer weiter als 2 mm entfernt ist, scheidet aus.
2. **Trennachsen:** 3 + 3 Flächennormalen und 9 Kreuzprodukte (parallele Kanten auslassen). Je Achse den Abstand berechnen, negativ = Überdeckung. Über 2 mm auf einer Achse: keine Berührung. Sonst ist die Achse mit dem größten Abstand die **Richtung der Berührung**. Bei fast gleichem Ergebnis die Flächennormale nehmen, nicht das Kreuzprodukt.
3. **Größe der Auflage:** Beide Quader entlang dieser Richtung auf eine Ebene projizieren und die Umrisse schneiden. Maßgeblich ist die kleinste Breite der Schnittfigur.
4. **Ort der Berührung:** Die Schnittfigur zusätzlich mit beiden Quadern begrenzen (je 2 mm Zugabe). Ohne diesen Schritt verwischt der Ort bei schrägen Teilen, und ein Pfosten mit zwei Kopfbändern bekam in der Probe einen falschen Hinweis.

**Warum projizieren?** Ein geneigter Sparren berührt eine Pfette im Modell nur in einer Linie, weil es keine Kerven gibt. Die reine Berührfläche wäre null und jedes Schrägdach falsch gemeldet. In der Projektion ist die Auflage 80 × 120 mm, bei einer echten Kantenberührung bleibt sie null.

Konstanten: Berührung `2` mm, kleinste Auflage `20` mm (höchstens die halbe dünnste Seite der beiden Teile, damit dünne Latten nicht auffallen), „knapp darunter“ `150` mm.

## Paket 2: Die drei Prüfungen

| Kennung | Prüft | Beispiel für die Meldung |
|---|---|---|
| `auf_dem_boden` | Tiefster Punkt liegt bei Z = 0 (± 2 mm) | „Das Modell schwebt: Der tiefste Punkt liegt 500 mm über dem Boden.“ / „Das Modell reicht 60 mm unter den Boden.“ |
| `auflager` | Jedes Bauteil ist gehalten | „Ohne ausreichendes Auflager: Pfette 1 (nur an einer Stelle), Pfosten 3 (endet 50 mm unter Pfette 1).“ |
| `auflageflaeche` | Teile, die nur wegen zu kleiner Auflage nicht gehalten sind | „Nur an der Kante aufgelegt: Pfette 1 auf Pfosten 1, Pfosten 2.“ |

### Was als Auflager zählt

- Der Boden. Schwebt das ganze Modell, gilt sein tiefster Punkt als Boden. Sonst meldet jeder Pfosten denselben Fehler noch einmal.
- Teile darunter, daneben und am Ende.
- **Teile, die oben aufliegen, zählen nicht.** Sonst hielten die Sparren die Pfette. Ausnahmen: Das obere Teil trifft das Ende eines schrägen Teils (Kopfband unter dem Querträger), oder beide stecken bis über die Mitte ineinander.

### Wann ein Bauteil gehalten ist

- **Stehend** (Längsachse ab 60° steil): mindestens ein Auflager. Nur von oben berührt reicht nicht, ein Kopfband auch nicht (siehe Abweichung 4).
- **Liegend oder schräg:** Entlang der längsten Seite liegt die Mitte zwischen den Auflagern. Außerdem gibt es zwei getrennte Auflager oder eines, das mindestens die halbe Länge stützt. Überstände sind damit erlaubt.
- **Liegende Platten** (mittlere Seite ab 300 mm und mindestens fünfmal so groß wie die dünnste): dieselbe Regel auch in der zweiten Richtung.
- „Längste Seite“ nach dem Maß, nicht nach `laenge_mm`. Bei einer Dachplatte kann die Breite größer sein.
- **Zu kurzer Pfosten:** Ein stehendes Teil mit gedrungenem Querschnitt (Seiten höchstens 3 : 1) endet 2 bis 150 mm unter einem anderen Teil, und an seinem oberen Ende liegt sonst nichts an. Ohne diese Regel bleibt der Fehler unbemerkt, wenn andere Pfosten den Balken halten.

Gründe in der Meldung: `nur an einer Stelle`, `ohne Auflager`, `Auflager nur auf einer Seite der Mitte`, `steht auf nichts`, `endet … mm unter …`.

### Einbau

- `read_model()` hängt die drei Prüfungen an die zwei vorhandenen an, in der Reihenfolge der Tabelle.
- Höchstens 10 Einträge je Meldung über das vorhandene `listing()`.
- Scheitert die Rechnung, bricht der Bau nicht ab: `ok: false` mit „konnte nicht geprüft werden“, wie bei `make_hints()`.
- Positive Meldungen beschreiben nur die Lage („Alle Bauteile liegen auf.“), nie die Tragfähigkeit.

## Paket 3: Die KI soll es gleich richtig machen (`systemtext.md`)

Kurz ergänzen, im Stil der Datei:

- Das Modell steht auf Z = 0.
- Jedes liegende Teil braucht zwei Auflager, die Mitte liegt dazwischen. Überstände sind erlaubt.
- Pfosten enden genau an der Unterkante des Teils, das sie tragen.
- Balken liegen mit voller Breite auf, nicht nur an der Kante. Pfetten reichen bis unter die äußersten Sparren.
- Hauswände gibt es im Modell nicht. Wird etwas an einer Wand befestigt, steht das in `nachricht`, und der Hinweis dazu bleibt.
- Wer beim Beheben eines Hinweises andere Teile ändert, nennt das in `nachricht`.

Das Beispiel in `systemtext.md` muss alle Prüfungen bestehen.

## Paket 4: Doku

`docs/schnittstellen.md` (`checks` mit den drei neuen Kennungen und Grenzen), `CLAUDE.md` (`supports.py` in der Ordnerstruktur), `README.md` (ein kurzer Absatz: was geprüft wird und dass es kein statischer Nachweis ist) und dieser Steckbrief mit „Umgesetzt“ und Abweichungen.

## Tests

Ohne FreeCAD, direkt mit Bauteillisten:

- **Muss gemeldet werden:** Rahmen schwebt 500 mm; Pfette 6 m auf einem Pfosten; dieselbe mit Sparren obendrauf; einzelner Pfosten mittig ohne Kopfbänder; Pfette nur an der Kante und mit 10 mm Auflage; mittlerer von drei Pfosten 50 mm über dem Boden; Pfosten 30 mm zu kurz, während andere Pfosten den Balken halten; Dachplatte auf nur einem Sparren.
- **Darf nicht gemeldet werden:** einfacher Rahmen; einzelner Pfosten mit zwei Kopfbändern; 1 m Überstand auf beiden Seiten; Riegel zwischen zwei Pfosten; seitlich angesetzte Zange; Satteldach mit 10°, 22°, 35°, 45° und 55°; Flachdach mit Platte (längs und quer angegeben) und mit Latten; senkrechte Schalung.
- Ein gedrehtes und ein in der Reihenfolge vertauschtes Modell liefern dasselbe Ergebnis.
- 200 Bauteile: unter 5 Sekunden (in der Probe rund 1 Sekunde).
- Rechenfehler: Hinweis statt Abbruch.

Mit FreeCAD:

- Das Beispiel aus `systemtext.md` und das Terrassendach (`test_terrace_roof`) ohne Hinweis. Dieser Test zählt die Prüfungen einzeln auf und muss die drei neuen nennen. Es ist der einzige vorhandene Test, der sich ändert.
- Carport → freies Modell: siehe nächster Abschnitt.
- Alle übrigen Tests bleiben grün (heute insgesamt 661).

## Fund in der Carport-Vorlage

Die Querträger der Vorlage sind so lang wie der Abstand der Außenpfosten. Das Dach steht seitlich über, die Querträger nicht. **Die äußeren Sparren liegen deshalb auf keinem Balken.** Im Beispiel mit 1 Stellplatz und 250 mm Überstand beginnt der Querträger bei X = 0, der erste Sparren liegt bei X = −250 bis −170. Bei 800 mm Überstand sind es zwei Sparren je Seite.

Wird so ein Carport zum freien Modell, meldet `auflager` diese Sparren zu Recht. **Vorlage und `build_carport.py` nicht ändern.** Ob die Querträger länger werden sollen, entscheidet Ahmad.

Test dazu: Der Beispiel-Carport als freies Modell meldet genau die beiden äußeren Sparren. Mit Querträgern, die bis zum Dachrand reichen, meldet er nichts.

## Ergebnis der Probe

Ein Prototyp dieser Regeln lief in einer Kopie des Projekts:

- Alle 21 Handbeispiele richtig eingeordnet.
- 24 echte Carports aus FreeCAD mit zufälligen Maßen und verlängerten Querträgern: ein Hinweis. Er war berechtigt, die Sparren lagen dort einige Millimeter neben dem vorderen Träger (25°, kein Überstand).
- 109 absichtlich beschädigte Fassungen: 108 erkannt. Nicht erkannt wurde ein angehobener Sparren, der in der Dachplatte steckte.

## Abnahme

- [x] Die Fälle unter „Tests“ verhalten sich wie beschrieben.
- [x] In der Oberfläche erscheinen die neuen Hinweise in der vorhandenen Liste, auch bei 375 px Breite lesbar.
- [x] Die Hinweise stehen in der nächsten Anfrage an die KI (mit Test-KI geprüft).
- [x] Der Carport aus dem Fragebogen baut und prüft wie vorher.
- [x] Alle Tests grün, mit und ohne FreeCAD.

Haken gesetzt am 29.12.2026 (Linux, Firefox ohne Fenster, FreeCAD 1.1.4 als Snap, 751 Tests, KI nur als lokaler Testserver). Nicht geprüft: echte KI, andere Browser, echtes Handy.

## Nicht dabei

- Automatische Korrektur durch die KI nach dem Bau (nächster Auftrag).
- Querschnitte, Spannweiten, Lasten, Normen.
- Verbindungsmittel, Aussteifung gegen Wind, Kerven.
- Änderungen an der Carport-Vorlage und an der Oberfläche.
- Alte Versionen neu prüfen. Sie behalten ihre Hinweise, neu geprüft wird beim nächsten Bau.

## Was nur Menschen erledigen

- Ahmad: Sollen die Querträger bis unter die äußeren Sparren reichen? Sind 20 mm als kleinste Auflage sinnvoll?
- Mit echter KI einige Modelle bauen und die Hinweise auf Fehlalarme ansehen.

## Umgesetzt

Alle vier Pakete sind gebaut. Einstiege: `cad/supports.py` (`find_contact()` Berührung zweier Quader, `check_model()` Regeln), `cad/read_parts.py` (`read_box()` Quader aus dem Modell, `make_support_hints()` Meldungen).

Probe mit dem fertigen Code: 24 echte Carports aus FreeCAD mit zufälligen Maßen. Mit verlängerten Querträgern bekam einer einen Hinweis, zu Recht (45°, kein Überstand, die Sparren liegen neben dem vorderen Träger).

### Bekannte Lücken

1. **Angehobener Sparren in der Dachplatte.** Steckt er weit genug in der Platte (im Beispiel-Carport ab etwa 80 mm), gilt sie als Auflager. Das war schon in der ersten Probe so.

### Abweichungen und Ergänzungen

1. **Carport als freies Modell:** Er meldet auch mit verlängerten Querträgern noch `keine_durchdringung`, weil die Kopfbänder der Vorlage in den Pfosten stecken. Das ist die vorhandene, unveränderte Prüfung. Von den drei neuen kommt kein Hinweis.
2. **Ein Teil steht nur in einer Meldung:** in `auflageflaeche`, wenn es nur an der zu kleinen Auflage liegt, sonst in `auflager`.
3. **Festgelegt, weil der Auftrag es offen lässt:** „Oben“ ist ein Teil ab 10° Neigung der Berührrichtung nach oben. „Getrennt“ sind Auflager mit mehr als 2 mm Abstand entlang des Bauteils. Beim zu kurzen Pfosten heißt „am oberen Ende“ die obersten 150 mm.
4. **Kopfband hält keinen Pfosten** (nachträglich so entschieden). Nach dem Auftrag zählt jedes Teil „daneben“ als Auflager, deshalb fiel ein schwebender Pfosten mit Kopfband nicht auf. Jetzt zählt ein schräges Teil nicht, wenn es den Pfosten mit seinem unteren Ende berührt. Stützt es ihn mit dem oberen Ende, zum Beispiel als Fußstrebe, zählt es weiter.
