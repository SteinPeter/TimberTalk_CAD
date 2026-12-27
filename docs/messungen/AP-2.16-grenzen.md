# AP-2.16 – Gemessene Grenzen des Carport-Modells

Stand: 2026-12-27. Läufe: 454. FreeCAD: 1.1.4. Erzeugt mit `backend/scripts/scan_grenzen.py`.

Je Lauf wurde genau ein Alias gegenüber `job_1_stellplatz_5grad.json` (1SP_5grad) bzw. `job_2_stellplaetze_25grad.json` (2SP_25grad) geändert. Die Grenzen gelten daher **bezogen auf diese Basis**; hängt eine Grenze von anderen Werten ab (Spalte „Abhängig von“), ist sie als Beziehung zu verstehen, nicht als feste Zahl.

- **Baut (ok)**: `result.json` hat `ok: true`.
- **Gültig**: baut und hat keinen GEOMETRIE-Befund (z. B. Kopfband im Boden, Bauteile ineinander).
- **Hinweise** sind gültig, aber ungewöhnlich; zur Entscheidung an Peter.
- Gemessen ist nur die Geometrie. Fachliche Grenzen (Querschnitte, Spannweiten) sind nicht geprüft.
- Der Hinweis **kopfband_unter_lichter_hoehe** trifft in 343 von 343 gültigen Läufen zu (Basis: Kopfband endet bei 1950 mm, lichte Höhe 2500 mm). Ursache ist offener Punkt 2 (was „lichte Höhe“ meint). Er steht deshalb nicht in der Spalte „Hinweise“, nur in der CSV.

## Ergebnis je Alias

| Alias | Basis | Getestet | Baut (ok) | Gültig | Grenze unten – Grund | Grenze oben – Grund | Abhängig von | YAML-bounds heute | Abgleich | Hinweise (→ Peter) | Vorschlag |
|---|---|---|---|---|---|---|---|---|---|---|---|
| stellplaetze | 1SP_5grad | 0 – 3 (4 Werte) | 1–2 | 1–2 | 0: params_invalid | 3: params_invalid | lichte_breite (Mittelpfosten), kopfband_ausladung | parking_spaces: 1 – null (cad_supported_values [1, 2]) | YAML zu weit (3) – durch cad_supported_values [1, 2] schon abgedeckt | – | B3: cad_supported_values [1, 2] (vorhanden) |
| stellplaetze | 2SP_25grad | 0 – 3 (4 Werte) | 1–2 | 1–2 | 0: params_invalid | 3: params_invalid | lichte_breite (Mittelpfosten), kopfband_ausladung | parking_spaces: 1 – null (cad_supported_values [1, 2]) | YAML zu weit (3) – durch cad_supported_values [1, 2] schon abgedeckt | gesamthoehe_ueber_5m: 1–2 | B3: cad_supported_values [1, 2] (vorhanden) |
| lichte_breite | 1SP_5grad | 280 – 20000 (24 Werte) | 290–20000 | 960–20000 | 959: kopfband_kollision | – (nicht erreicht) | pfosten (> 2 · pfosten), stellplaetze, kopfband_ausladung | inner_width: 1 – null | YAML zu weit (280, 290, 500, 750, 875, 937, 952, 956, 958, 959) | – | R2, R4; Obergrenze nur fachlich |
| lichte_breite | 2SP_25grad | 280 – 20000 (24 Werte) | 290–20000 | 2060–20000 | 2059: kopfband_kollision | – (nicht erreicht) | pfosten (> 2 · pfosten), stellplaetze, kopfband_ausladung | inner_width: 1 – null | YAML zu weit (280, 290, 500, 1000, 1500, 2000, 2031, 2046, 2054, 2058, 2059) | gesamthoehe_ueber_5m: 2060–20000 | R2, R4; Obergrenze nur fachlich |
| lichte_tiefe | 1SP_5grad | 280 – 20000 (16 Werte) | 281–20000 | 281–20000 | 280: params_invalid | – (nicht erreicht) | pfosten (> 2 · pfosten), dachwinkel (Gesamthöhe) | inner_depth: 1 – null | YAML zu weit (280) | – | R4; Obergrenze nur fachlich |
| lichte_tiefe | 2SP_25grad | 280 – 20000 (16 Werte) | 281–20000 | 281–20000 | 280: params_invalid | – (nicht erreicht) | pfosten (> 2 · pfosten), dachwinkel (Gesamthöhe) | inner_depth: 1 – null | YAML zu weit (280) | gesamthoehe_ueber_5m: 4000–20000 | R4; Obergrenze nur fachlich |
| lichte_hoehe | 1SP_5grad | 1 – 5000 (15 Werte) | 1–5000 | 551–5000 | 550: kopfband_im_boden | – (nicht erreicht) | kopfband_ausladung, dachwinkel (Gesamthöhe) | inner_clear_height: 1 – null | YAML zu weit (1, 300, 549, 550) | gesamthoehe_ueber_5m: 5000 | R1; Obergrenze nur fachlich |
| lichte_hoehe | 2SP_25grad | 1 – 5000 (15 Werte) | 1–5000 | 551–5000 | 550: kopfband_im_boden | – (nicht erreicht) | kopfband_ausladung, dachwinkel (Gesamthöhe) | inner_clear_height: 1 – null | YAML zu weit (1, 300, 549, 550) | gesamthoehe_ueber_5m: 2000–5000 | R1; Obergrenze nur fachlich |
| dachwinkel | 1SP_5grad | -1 – 90 (23 Werte) | 0–89.9 | 0–89.9 | -0.5: params_invalid | 90: params_invalid | lichte_tiefe, lichte_hoehe (Gesamthöhe) | roof_pitch: 0 – 89.9 | passt | gesamthoehe_ueber_5m: 25–89.9 | B1: bounds passen; sinnvolle Neigung nur fachlich |
| dachwinkel | 2SP_25grad | -1 – 90 (23 Werte) | 0–89.9 | 0–89.9 | -0.5: params_invalid | 90: params_invalid | lichte_tiefe, lichte_hoehe (Gesamthöhe) | roof_pitch: 0 – 89.9 | passt | gesamthoehe_ueber_5m: 25–89.9 | B1: bounds passen; sinnvolle Neigung nur fachlich |
| pfosten | 1SP_5grad | 0 – 1600 (27 Werte) | 1–1598 | 1–1598 | 0: params_invalid | 1600: params_invalid | lichte_breite, lichte_tiefe, traeger_tiefe | post_section_width: 1 – null<br>post_section_depth: 1 – null | YAML zu weit (1600) | – | B4, R4; sonst nur fachlich |
| pfosten | 2SP_25grad | 0 – 1600 (18 Werte) | 1–1600 | 1–1600 | 0: params_invalid | – (nicht erreicht) | lichte_breite, lichte_tiefe, traeger_tiefe | post_section_width: 1 – null<br>post_section_depth: 1 – null | passt | gesamthoehe_ueber_5m: 1–1600 | B4, R4; sonst nur fachlich |
| traeger_tiefe | 1SP_5grad | 20 – 600 (8 Werte) | 20–600 | 20–600 | – (nicht erreicht) | – (nicht erreicht) | pfosten, dach_ueberstand | beam_section_width: 1 – null | passt | – | nur fachlich |
| traeger_tiefe | 2SP_25grad | 20 – 600 (8 Werte) | 20–600 | 20–600 | – (nicht erreicht) | – (nicht erreicht) | pfosten, dach_ueberstand | beam_section_width: 1 – null | passt | gesamthoehe_ueber_5m: 20–600 | nur fachlich |
| traeger_hoehe | 1SP_5grad | 20 – 1000 (15 Werte) | 20–1000 | 70–1000 | 69: kopfband_ueber_traeger | – (nicht erreicht) | kopfband_staerke, sparren_breite (Auflager) | beam_section_height: 1 – null | YAML zu weit (20, 60, 65, 67, 68, 69) | – | R5; Obergrenze nur fachlich |
| traeger_hoehe | 2SP_25grad | 20 – 1000 (15 Werte) | 20–1000 | 70–1000 | 69: kopfband_ueber_traeger | – (nicht erreicht) | kopfband_staerke, sparren_breite (Auflager) | beam_section_height: 1 – null | YAML zu weit (20, 60, 65, 67, 68, 69) | gesamthoehe_ueber_5m: 70–1000 | R5; Obergrenze nur fachlich |
| dach_ueberstand | 1SP_5grad | -1 – 3000 (11 Werte) | 0–3000 | 0–3000 | -1: params_invalid | – (nicht erreicht) | traeger_tiefe, pfosten | roof_overhang: 0 – null | passt | – | B2: bounds passen; Obergrenze nur fachlich |
| dach_ueberstand | 2SP_25grad | -1 – 3000 (11 Werte) | 0–3000 | 0–3000 | -1: params_invalid | – (nicht erreicht) | traeger_tiefe, pfosten | roof_overhang: 0 – null | passt | gesamthoehe_ueber_5m: 0–3000 | B2: bounds passen; Obergrenze nur fachlich |
| dach_dicke | 1SP_5grad | 1 – 400 (8 Werte) | 1–400 | 1–400 | – (nicht erreicht) | – (nicht erreicht) | – | roof_thickness: 1 – null | passt | – | nur fachlich |
| dach_dicke | 2SP_25grad | 1 – 400 (8 Werte) | 1–400 | 1–400 | – (nicht erreicht) | – (nicht erreicht) | – | roof_thickness: 1 – null | passt | gesamthoehe_ueber_5m: 1–400 | nur fachlich |
| sparren_breite | 1SP_5grad | 1 – 1000 (19 Werte) | 1–1000 | 1–568 | – (nicht erreicht) | 569: sparren_ueberlappen | sparren_abstand_max, Dachbreite | rafter_width: 1 – null | YAML zu weit (569, 571, 575, 600, 650, 700, 1000) | – | R3 (asked: false, mit Vorgabe erfüllt) |
| sparren_breite | 2SP_25grad | 1 – 1000 (17 Werte) | 1–1000 | 1–634 | – (nicht erreicht) | 635: sparren_ueberlappen | sparren_abstand_max, Dachbreite | rafter_width: 1 – null | YAML zu weit (635, 637, 650, 700, 1000) | gesamthoehe_ueber_5m: 1–634 | R3 (asked: false, mit Vorgabe erfüllt) |
| sparren_hoehe | 1SP_5grad | 1 – 500 (8 Werte) | 1–500 | 1–500 | – (nicht erreicht) | – (nicht erreicht) | dachwinkel | rafter_height: 1 – null | passt | – | nur fachlich |
| sparren_hoehe | 2SP_25grad | 1 – 500 (8 Werte) | 1–500 | 1–500 | – (nicht erreicht) | – (nicht erreicht) | dachwinkel | rafter_height: 1 – null | passt | gesamthoehe_ueber_5m: 1–500 | nur fachlich |
| sparren_abstand_max | 1SP_5grad | 10 – 10000 (18 Werte) | 10–10000 | 82–10000 | 81: sparren_ueberlappen | – (nicht erreicht) | sparren_breite, Dachbreite (Laufzeit) | rafter_spacing_max: 1 – null | YAML zu weit (10, 50, 75, 81) | – | R3 (asked: false, mit Vorgabe erfüllt) |
| sparren_abstand_max | 2SP_25grad | 10 – 10000 (19 Werte) | 10–10000 | 81–10000 | 80: sparren_ueberlappen | – (nicht erreicht) | sparren_breite, Dachbreite (Laufzeit) | rafter_spacing_max: 1 – null | YAML zu weit (10, 50, 75, 78, 79, 80) | gesamthoehe_ueber_5m: 81–10000 | R3 (asked: false, mit Vorgabe erfüllt) |
| kopfband_ausladung | 1SP_5grad | 1 – 3000 (21 Werte) | 1–3000 | 1–1670 | – (nicht erreicht) | 1671: kopfband_kollision | lichte_hoehe, lichte_breite, pfosten, stellplaetze | knee_brace_reach: 1 – null | YAML zu weit (1671, 1687, 1750, 2000, 2500, 3000) | – | R1, R2 (asked: false, Vorgabe 550) |
| kopfband_ausladung | 2SP_25grad | 1 – 3000 (21 Werte) | 1–3000 | 1–1585 | – (nicht erreicht) | 1586: kopfband_kollision | lichte_hoehe, lichte_breite, pfosten, stellplaetze | knee_brace_reach: 1 – null | YAML zu weit (1586, 1587, 1589, 1593, 1625, 1750, 2000, 2500, 3000) | gesamthoehe_ueber_5m: 1–1585 | R1, R2 (asked: false, Vorgabe 550) |
| kopfband_breite | 1SP_5grad | 1 – 400 (8 Werte) | 1–400 | 1–400 | – (nicht erreicht) | – (nicht erreicht) | traeger_tiefe | knee_brace_width: 1 – null | passt | – | nur fachlich |
| kopfband_breite | 2SP_25grad | 1 – 400 (8 Werte) | 1–400 | 1–400 | – (nicht erreicht) | – (nicht erreicht) | traeger_tiefe | knee_brace_width: 1 – null | passt | gesamthoehe_ueber_5m: 1–400 | nur fachlich |
| kopfband_staerke | 1SP_5grad | 1 – 500 (15 Werte) | 1–500 | 1–312 | – (nicht erreicht) | 313: kopfband_ueber_traeger | traeger_hoehe | knee_brace_thickness: 1 – null | YAML zu weit (313, 315, 318, 325, 350, 400, 500) | – | R5 |
| kopfband_staerke | 2SP_25grad | 1 – 500 (15 Werte) | 1–500 | 1–312 | – (nicht erreicht) | 313: kopfband_ueber_traeger | traeger_hoehe | knee_brace_thickness: 1 – null | YAML zu weit (313, 315, 318, 325, 350, 400, 500) | gesamthoehe_ueber_5m: 1–312 | R5 |

## Beziehungen und Vorschlag

Die Grenzen aus der Tabelle oben sind Beziehungen zwischen Werten. Spalte „Formel = Messung“: in wie vielen Läufen die Formel genau dann eine Grenze vorhersagt, wenn das gebaute Modell sie zeigt (R1–R3, R5: gebaute Modelle; R4, B1–B4: alle Läufe, verglichen mit der Ablehnung params_invalid). Bewertet wurde nur das Modell; die Formeln erklären die Messung.

| Nr | Beziehung | Herleitung | Messgrundlage (Basis-Raster) | Formel = Messung | Umsetzung |
|---|---|---|---|---|---|
| R1 | lichte_hoehe > kopfband_ausladung | Das Kopfband reicht von der Unterkante des vorderen Querträgers (Höhe lichte_hoehe) um kopfband_ausladung nach unten. Bei Gleichheit steht es auf dem Boden (Unterkante 0 mm), darunter steckt es im Boden. | lichte_hoehe (1SP_5grad): 551 gültig, 550 ungültig (kopfband_im_boden)<br>lichte_hoehe (2SP_25grad): 551 gültig, 550 ungültig (kopfband_im_boden) | 435 von 435 Läufen | plausibility_rules (zwei Knoten: inner_clear_height, knee_brace_reach). `lt_node` prüft „kleiner als“ und erfasst die Gleichheit (Kopfband steht auf dem Boden) nicht. Zu klären: zählen feste Werte (asked: false) in Bedingungen? Solange knee_brace_reach fest 550 mm ist, ginge auch bounds.minimum 551 an inner_clear_height. |
| R2 | 2 · kopfband_ausladung < a, mit a = lichte_breite + pfosten (1 Stellplatz) bzw. a = (lichte_breite + pfosten) / 2 (2 Stellplätze) | a ist der Achsabstand der beiden Pfosten eines Feldes. Jedes Kopfband beginnt an der Pfostenachse und reicht waagerecht kopfband_ausladung ins Feld; die zwei Kopfbänder eines Feldes stoßen zusammen, sobald beide zusammen weiter reichen als a. Bei 2 Stellplätzen sitzt in jedem Feld eines am Außen- und eines am Mittelpfosten. | lichte_breite (1SP_5grad): 960 gültig, 959 ungültig (kopfband_kollision)<br>lichte_breite (2SP_25grad): 2060 gültig, 2059 ungültig (kopfband_kollision)<br>kopfband_ausladung (1SP_5grad): 1670 gültig, 1671 ungültig (kopfband_kollision)<br>kopfband_ausladung (2SP_25grad): 1585 gültig, 1586 ungültig (kopfband_kollision) | 435 von 435 Läufen | plausibility_rules, aber mit den heutigen Operatoren (all, eq, gte, lt_node) nicht ausdrückbar: Rechnung aus drei Werten, abhängig von stellplaetze. bounds ungeeignet. Möglich: neuer Operator, Prüfung im Bauskript vor dem Bau (wie R4) oder Kennwert nach dem Bau. |
| R3 | sparren_breite < s, mit s = (Dachbreite − sparren_breite) / (n − 1), Dachbreite = lichte_breite + 2 · pfosten + 2 · dach_ueberstand, n = max(2, ⌈(Dachbreite − sparren_breite) / sparren_abstand_max⌉ + 1) | s ist der tatsächliche Achsabstand der Sparren, n ihre Anzahl (build_carport.rafter_count). Ist ein Sparren breiter als s, überlappen Nachbarn. s ist höchstens sparren_abstand_max, kann aber deutlich kleiner sein – daher überlappen auch Sparren schmaler als sparren_abstand_max. | sparren_breite (1SP_5grad): 568 gültig, 569 ungültig (sparren_ueberlappen)<br>sparren_breite (2SP_25grad): 634 gültig, 635 ungültig (sparren_ueberlappen)<br>sparren_abstand_max (1SP_5grad): 82 gültig, 81 ungültig (sparren_ueberlappen)<br>sparren_abstand_max (2SP_25grad): 81 gültig, 80 ungültig (sparren_ueberlappen) | 435 von 435 Läufen | Keine Regel nötig: Beide Werte sind asked: false (80 / 650 mm); mit diesen Vorgaben gilt die Beziehung, solange Dachbreite > 2 · sparren_breite. Werden die Vorgaben geändert, reicht sparren_breite ≤ sparren_abstand_max / 2 (dann ist s > sparren_breite, sobald mindestens drei Sparren liegen). |
| R4 | lichte_breite > 2 · pfosten und lichte_tiefe > 2 · pfosten | Regel des Bauskripts (build_carport.check_values, wie Makro v2); Fehler params_invalid vor dem Bau. | lichte_tiefe (1SP_5grad): 281 gültig, 280 ungültig (params_invalid)<br>lichte_tiefe (2SP_25grad): 281 gültig, 280 ungültig (params_invalid)<br>pfosten (1SP_5grad): 1 gültig, 0 ungültig (params_invalid)<br>pfosten (1SP_5grad): 1598 gültig, 1600 ungültig (params_invalid)<br>pfosten (2SP_25grad): 1 gültig, 0 ungültig (params_invalid) | 454 von 454 Läufen | Prüft das Bauskript schon (params_invalid). Im Baum als plausibility_rules sinnvoll, damit der Hinweis vor dem Bau kommt; mit `lt_node` nicht ausdrückbar (Faktor 2). bounds ungeeignet (hängt von pfosten ab). |
| R5 | kopfband_staerke / √2 ≤ traeger_hoehe (Toleranz 1 mm) | Das Kopfband liegt unter 45°; seine obere Ecke ragt kopfband_staerke / √2 über die Unterkante des Querträgers. Ist das mehr als traeger_hoehe, durchstößt es den Träger nach oben. | kopfband_staerke (1SP_5grad): 312 gültig, 313 ungültig (kopfband_ueber_traeger)<br>kopfband_staerke (2SP_25grad): 312 gültig, 313 ungültig (kopfband_ueber_traeger)<br>traeger_hoehe (1SP_5grad): 70 gültig, 69 ungültig (kopfband_ueber_traeger)<br>traeger_hoehe (2SP_25grad): 70 gültig, 69 ungültig (kopfband_ueber_traeger) | 435 von 435 Läufen | Mit der Vorgabe kopfband_staerke 100 mm erfüllt, solange traeger_hoehe ≥ 70 mm ist. Mit den heutigen Operatoren nicht ausdrückbar (Faktor √2). |
| B1 | 0 ≤ dachwinkel ≤ 89,9 | Regel des Bauskripts (params_invalid). Innerhalb baut das Modell bei jedem gemessenen Winkel. | dachwinkel (1SP_5grad): 0 gültig, -0.5 ungültig (params_invalid)<br>dachwinkel (1SP_5grad): 89.9 gültig, 90 ungültig (params_invalid)<br>dachwinkel (2SP_25grad): 0 gültig, -0.5 ungültig (params_invalid)<br>dachwinkel (2SP_25grad): 89.9 gültig, 90 ungültig (params_invalid) | 454 von 454 Läufen | bounds; die YAML hat sie schon (roof_pitch 0 – 89.9). Sinnvolle Neigung nur fachlich. |
| B2 | dach_ueberstand ≥ 0 | Regel des Bauskripts (params_invalid). | dach_ueberstand (1SP_5grad): 0 gültig, -1 ungültig (params_invalid)<br>dach_ueberstand (2SP_25grad): 0 gültig, -1 ungültig (params_invalid) | 454 von 454 Läufen | bounds; die YAML hat sie schon (roof_overhang minimum 0). |
| B3 | stellplaetze ∈ {1, 2} | Regel des Bauskripts (params_invalid); das Modell kennt nur 4 oder 6 Pfosten. | stellplaetze (1SP_5grad): 1 gültig, 0 ungültig (params_invalid)<br>stellplaetze (1SP_5grad): 2 gültig, 3 ungültig (params_invalid)<br>stellplaetze (2SP_25grad): 1 gültig, 0 ungültig (params_invalid)<br>stellplaetze (2SP_25grad): 2 gültig, 3 ungültig (params_invalid) | 454 von 454 Läufen | cad_supported_values [1, 2] – schon in der YAML. bounds bleiben Bedarf (minimum 1). |
| B4 | alle übrigen Längen > 0 | Regel des Bauskripts (params_invalid). | pfosten (1SP_5grad): 1 gültig, 0 ungültig (params_invalid)<br>pfosten (1SP_5grad): 1598 gültig, 1600 ungültig (params_invalid)<br>pfosten (2SP_25grad): 1 gültig, 0 ungültig (params_invalid) | 454 von 454 Läufen | bounds minimum 1; die YAML hat sie schon. |

**Nur fachlich** (im getesteten Bereich keine Grenze gemessen, daher keine Messgrundlage für bounds außer minimum 1): traeger_tiefe, dach_dicke, sparren_hoehe, kopfband_breite. Bei den übrigen Aliasen ist die Obergrenze nur fachlich, siehe Spalte „Vorschlag“.

## Beobachtungen

- **Gesamthöhe über 5 m.** Das Vertragsbeispiel job_2 (2 Stellplätze, 25°) ist 5506 mm hoch (höchster Punkt der Dachplatte). Gemessen: 1SP_5grad: über 5 m ab 25° (bei 20° noch darunter); 2SP_25grad: über 5 m ab 25° (bei 20° noch darunter). Ist 5 m als Obergrenze gemeint, widerspricht ihr schon das Vertragsbeispiel. Für eine Prüfung im Backend (outer_max_height) fehlt in result.json ein Kennwert gesamthoehe_mm (offener Punkt 9, Hinweis 6 in docs/schnittstellen.md).

- **Äußere Sparren liegen nicht auf den Querträgern.** Die Querträger enden an der äußeren Pfostenkante (Länge lichte_breite + 2 · pfosten), die Sparren verteilen sich über die ganze Dachbreite einschließlich Überstand. Ab dach_ueberstand ≥ sparren_breite liegen die beiden äußeren Sparren daneben. Basis 1SP_5grad: 2 von 7 Sparren, 170 mm neben dem Querträger (= dach_ueberstand − sparren_breite = 250 − 80). Sparren ohne Auflager je dach_ueberstand: 0 mm: 0, 50 mm: 0, 100 mm: 2, 250 mm: 2, 500 mm: 2, 750 mm: 4, 1000 mm: 4, 1500 mm: 6, 2000 mm: 8, 3000 mm: 10. Der Scan wertet das nicht als Befund, sonst wäre schon die Basis ungültig.

- **stellplaetze „YAML zu weit“.** parking_spaces hat bounds minimum 1 ohne maximum, aber schon cad_supported_values [1, 2]. Größere Anzahlen bleiben als Bedarf erfassbar, ein Bau wird abgelehnt – die gemessene Grenze ist damit schon abgebildet.

## 0° (Flachdach als Pultdach)

| Basis | Änderungen | Gültig | Grund | Prüfungen nicht erfüllt | Volumen gesamt m³ | Gesamthöhe mm |
|---|---|---|---|---|---|---|
| 1SP_5grad | dach_ueberstand=0, dachwinkel=0, sparren_hoehe=40 | ja | gültig | keine | 1.845961 | 2830 |
| 1SP_5grad | dach_ueberstand=0, dachwinkel=0, sparren_hoehe=500 | ja | gültig | keine | 3.206089 | 3290 |
| 1SP_5grad | dach_ueberstand=1000, dachwinkel=0, sparren_hoehe=40 | ja | gültig | keine | 3.467049 | 2830 |
| 1SP_5grad | dach_ueberstand=1000, dachwinkel=0, sparren_hoehe=500 | ja | gültig | keine | 6.146089 | 3290 |
| 1SP_5grad | dachwinkel=0 | ja | gültig | keine | 2.569677 | 2950 |
| 1SP_5grad | dachwinkel=0, kopfband_ausladung=3000 | nein | kopfband_im_boden, kopfband_kollision | keine | 2.708270 | 2950 |
| 1SP_5grad | dachwinkel=0, lichte_tiefe=20000 | ja | gültig | keine | 8.092677 | 2950 |
| 1SP_5grad | dachwinkel=0, pfosten=600 | ja | gültig | keine | 6.972093 | 2950 |
| 1SP_5grad | dachwinkel=0.1 | ja | gültig | (nur 0° geprüft) | 2.570032 | 2960 |
| 1SP_5grad | dachwinkel=0.5 | ja | gültig | (nur 0° geprüft) | 2.571516 | 2998 |
| 1SP_5grad | dachwinkel=1 | ja | gültig | (nur 0° geprüft) | 2.573518 | 3045 |
| 1SP_5grad | dachwinkel=2 | ja | gültig | (nur 0° geprüft) | 2.578010 | 3141 |
| 2SP_25grad | dach_ueberstand=0, dachwinkel=0, sparren_hoehe=40 | ja | gültig | keine | 3.336257 | 2830 |
| 2SP_25grad | dach_ueberstand=0, dachwinkel=0, sparren_hoehe=500 | ja | gültig | keine | 5.473601 | 3290 |
| 2SP_25grad | dach_ueberstand=1000, dachwinkel=0, sparren_hoehe=40 | ja | gültig | keine | 5.402945 | 2830 |
| 2SP_25grad | dach_ueberstand=1000, dachwinkel=0, sparren_hoehe=500 | ja | gültig | keine | 9.153601 | 3290 |
| 2SP_25grad | dachwinkel=0 | ja | gültig | keine | 4.467309 | 2950 |
| 2SP_25grad | dachwinkel=0, kopfband_ausladung=3000 | nein | kopfband_im_boden, kopfband_kollision | keine | 4.744495 | 2950 |
| 2SP_25grad | dachwinkel=0, lichte_tiefe=20000 | ja | gültig | keine | 14.100309 | 2950 |
| 2SP_25grad | dachwinkel=0, pfosten=600 | ja | gültig | keine | 10.823805 | 2950 |
| 2SP_25grad | dachwinkel=0.1 | ja | gültig | (nur 0° geprüft) | 4.467843 | 2960 |
| 2SP_25grad | dachwinkel=0.5 | ja | gültig | (nur 0° geprüft) | 4.470088 | 2998 |
| 2SP_25grad | dachwinkel=1 | ja | gültig | (nur 0° geprüft) | 4.473150 | 3045 |
| 2SP_25grad | dachwinkel=2 | ja | gültig | (nur 0° geprüft) | 4.480126 | 3141 |

## Laufzeit

Läufe: 454, Median 0.7 s, Summe 351 s.

Langsamste Läufe:

- 2SP_25grad|sparren_abstand_max=10: 5.0 s
- 1SP_5grad|sparren_abstand_max=10: 1.9 s
- 2SP_25grad|sparren_abstand_max=50: 1.6 s
- 2SP_25grad|sparren_abstand_max=100: 1.5 s
- 2SP_25grad|sparren_abstand_max=80: 1.2 s
