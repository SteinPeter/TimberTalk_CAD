# AP-2.16 – Gemessene Grenzen des Carport-Modells

Stand: 2026-12-11. Läufe: 385. FreeCAD: 1.1.4. Erzeugt mit `backend/scripts/scan_grenzen.py`.

Je Lauf wurde genau ein Alias gegenüber `job_1_stellplatz_5grad.json` (1SP_5grad) bzw. `job_2_stellplaetze_25grad.json` (2SP_25grad) geändert. Die Grenzen gelten daher **bezogen auf diese Basis**; hängt eine Grenze von anderen Werten ab (Spalte „Abhängig von“), ist sie als Beziehung zu verstehen, nicht als feste Zahl.

- **Baut (ok)**: `result.json` hat `ok: true`.
- **Gültig**: baut und hat keinen GEOMETRIE-Befund (z. B. Kopfband im Boden, Bauteile ineinander).
- **Hinweise** sind gültig, aber ungewöhnlich; zur Entscheidung an Peter.
- Gemessen ist nur die Geometrie. Fachliche Grenzen (Querschnitte, Spannweiten) sind nicht geprüft.

## Ergebnis je Alias

| Alias | Basis | Getestet | Baut (ok) | Gültig | Grenze unten – Grund | Grenze oben – Grund | Abhängig von | YAML-bounds heute | Abgleich | Hinweise (→ Peter) | Vorschlag |
|---|---|---|---|---|---|---|---|---|---|---|---|
| stellplaetze | 1SP_5grad | 0 – 3 (4 Werte) | 1–2 | 1–2 | 0: params_invalid | 3: params_invalid | lichte_breite (Mittelpfosten), kopfband_ausladung | parking_spaces: 1 – null (cad_supported_values [1, 2]) | YAML zu weit (3) | kopfband_unter_lichter_hoehe: 1–2 | |
| stellplaetze | 2SP_25grad | 0 – 3 (4 Werte) | 1–2 | 1–2 | 0: params_invalid | 3: params_invalid | lichte_breite (Mittelpfosten), kopfband_ausladung | parking_spaces: 1 – null (cad_supported_values [1, 2]) | YAML zu weit (3) | gesamthoehe_ueber_5m: 1–2<br>kopfband_unter_lichter_hoehe: 1–2 | |
| lichte_breite | 1SP_5grad | 280 – 20000 (18 Werte) | 290–20000 | 1000–20000 | 937: kopfband_kollision | – (nicht erreicht) | pfosten (> 2 · pfosten), stellplaetze, kopfband_ausladung | inner_width: 1 – null | YAML zu weit (280, 290, 500, 750, 875, 937) | kopfband_unter_lichter_hoehe: 1000–20000 | |
| lichte_breite | 2SP_25grad | 280 – 20000 (18 Werte) | 290–20000 | 2062–20000 | 2000: kopfband_kollision | – (nicht erreicht) | pfosten (> 2 · pfosten), stellplaetze, kopfband_ausladung | inner_width: 1 – null | YAML zu weit (280, 290, 500, 1000, 1500, 2000) | gesamthoehe_ueber_5m: 2062–20000<br>kopfband_unter_lichter_hoehe: 2062–20000 | |
| lichte_tiefe | 1SP_5grad | 280 – 20000 (16 Werte) | 281–20000 | 281–20000 | 280: params_invalid | – (nicht erreicht) | pfosten (> 2 · pfosten), dachwinkel (Gesamthöhe) | inner_depth: 1 – null | YAML zu weit (280) | kopfband_unter_lichter_hoehe: 281–20000 | |
| lichte_tiefe | 2SP_25grad | 280 – 20000 (16 Werte) | 281–20000 | 281–20000 | 280: params_invalid | – (nicht erreicht) | pfosten (> 2 · pfosten), dachwinkel (Gesamthöhe) | inner_depth: 1 – null | YAML zu weit (280) | gesamthoehe_ueber_5m: 4000–20000<br>kopfband_unter_lichter_hoehe: 281–20000 | |
| lichte_hoehe | 1SP_5grad | 1 – 5000 (15 Werte) | 1–5000 | 551–5000 | 550: kopfband_im_boden | – (nicht erreicht) | kopfband_ausladung, dachwinkel (Gesamthöhe) | inner_clear_height: 1 – null | YAML zu weit (1, 300, 549, 550) | gesamthoehe_ueber_5m: 5000<br>kopfband_unter_lichter_hoehe: 551–5000 | |
| lichte_hoehe | 2SP_25grad | 1 – 5000 (15 Werte) | 1–5000 | 551–5000 | 550: kopfband_im_boden | – (nicht erreicht) | kopfband_ausladung, dachwinkel (Gesamthöhe) | inner_clear_height: 1 – null | YAML zu weit (1, 300, 549, 550) | gesamthoehe_ueber_5m: 2000–5000<br>kopfband_unter_lichter_hoehe: 551–5000 | |
| dachwinkel | 1SP_5grad | -1 – 90 (23 Werte) | 0–89.9 | 0–89.9 | -0.5: params_invalid | 90: params_invalid | lichte_tiefe, lichte_hoehe (Gesamthöhe) | roof_pitch: 0 – 89.9 | passt | gesamthoehe_ueber_5m: 25–89.9<br>kopfband_unter_lichter_hoehe: 0–89.9 | |
| dachwinkel | 2SP_25grad | -1 – 90 (23 Werte) | 0–89.9 | 0–89.9 | -0.5: params_invalid | 90: params_invalid | lichte_tiefe, lichte_hoehe (Gesamthöhe) | roof_pitch: 0 – 89.9 | passt | gesamthoehe_ueber_5m: 25–89.9<br>kopfband_unter_lichter_hoehe: 0–89.9 | |
| pfosten | 1SP_5grad | 0 – 1600 (20 Werte) | 2–1525 | 2–1525 | 0: params_invalid | 1600: params_invalid | lichte_breite, lichte_tiefe, traeger_tiefe | post_section_width: 1 – null<br>post_section_depth: 1 – null | YAML zu weit (1600) | kopfband_unter_lichter_hoehe: 2–1525 | |
| pfosten | 2SP_25grad | 0 – 1600 (17 Werte) | 2–1600 | 2–1600 | 0: params_invalid | – (nicht erreicht) | lichte_breite, lichte_tiefe, traeger_tiefe | post_section_width: 1 – null<br>post_section_depth: 1 – null | passt | gesamthoehe_ueber_5m: 2–1600<br>kopfband_unter_lichter_hoehe: 2–1600 | |
| traeger_tiefe | 1SP_5grad | 20 – 600 (8 Werte) | 20–600 | 20–600 | – (nicht erreicht) | – (nicht erreicht) | pfosten, dach_ueberstand | beam_section_width: 1 – null | passt | kopfband_unter_lichter_hoehe: 20–600 | |
| traeger_tiefe | 2SP_25grad | 20 – 600 (8 Werte) | 20–600 | 20–600 | – (nicht erreicht) | – (nicht erreicht) | pfosten, dach_ueberstand | beam_section_width: 1 – null | passt | gesamthoehe_ueber_5m: 20–600<br>kopfband_unter_lichter_hoehe: 20–600 | |
| traeger_hoehe | 1SP_5grad | 20 – 1000 (9 Werte) | 20–1000 | 20–1000 | – (nicht erreicht) | – (nicht erreicht) | sparren_breite (Auflager) | beam_section_height: 1 – null | passt | kopfband_unter_lichter_hoehe: 20–1000 | |
| traeger_hoehe | 2SP_25grad | 20 – 1000 (9 Werte) | 20–1000 | 20–1000 | – (nicht erreicht) | – (nicht erreicht) | sparren_breite (Auflager) | beam_section_height: 1 – null | passt | gesamthoehe_ueber_5m: 20–1000<br>kopfband_unter_lichter_hoehe: 20–1000 | |
| dach_ueberstand | 1SP_5grad | -1 – 3000 (11 Werte) | 0–3000 | 0–3000 | -1: params_invalid | – (nicht erreicht) | traeger_tiefe, pfosten | roof_overhang: 0 – null | passt | kopfband_unter_lichter_hoehe: 0–3000 | |
| dach_ueberstand | 2SP_25grad | -1 – 3000 (11 Werte) | 0–3000 | 0–3000 | -1: params_invalid | – (nicht erreicht) | traeger_tiefe, pfosten | roof_overhang: 0 – null | passt | gesamthoehe_ueber_5m: 0–3000<br>kopfband_unter_lichter_hoehe: 0–3000 | |
| dach_dicke | 1SP_5grad | 1 – 400 (8 Werte) | 1–400 | 1–400 | – (nicht erreicht) | – (nicht erreicht) | – | roof_thickness: 1 – null | passt | kopfband_unter_lichter_hoehe: 1–400 | |
| dach_dicke | 2SP_25grad | 1 – 400 (8 Werte) | 1–400 | 1–400 | – (nicht erreicht) | – (nicht erreicht) | – | roof_thickness: 1 – null | passt | gesamthoehe_ueber_5m: 1–400<br>kopfband_unter_lichter_hoehe: 1–400 | |
| sparren_breite | 1SP_5grad | 1 – 1000 (15 Werte) | 1–1000 | 1–550 | – (nicht erreicht) | 575: sparren_ueberlappen | sparren_abstand_max, Dachbreite | rafter_width: 1 – null | YAML zu weit (575, 600, 650, 700, 1000) | kopfband_unter_lichter_hoehe: 1–550 | |
| sparren_breite | 2SP_25grad | 1 – 1000 (15 Werte) | 1–1000 | 1–631 | – (nicht erreicht) | 637: sparren_ueberlappen | sparren_abstand_max, Dachbreite | rafter_width: 1 – null | YAML zu weit (637, 650, 700, 1000) | gesamthoehe_ueber_5m: 1–631<br>kopfband_unter_lichter_hoehe: 1–631 | |
| sparren_hoehe | 1SP_5grad | 1 – 500 (8 Werte) | 1–500 | 1–500 | – (nicht erreicht) | – (nicht erreicht) | dachwinkel | rafter_height: 1 – null | passt | kopfband_unter_lichter_hoehe: 1–500 | |
| sparren_hoehe | 2SP_25grad | 1 – 500 (8 Werte) | 1–500 | 1–500 | – (nicht erreicht) | – (nicht erreicht) | dachwinkel | rafter_height: 1 – null | passt | gesamthoehe_ueber_5m: 1–500<br>kopfband_unter_lichter_hoehe: 1–500 | |
| sparren_abstand_max | 1SP_5grad | 10 – 10000 (16 Werte) | 10–10000 | 87–10000 | 81: sparren_ueberlappen | – (nicht erreicht) | sparren_breite, Dachbreite (Laufzeit) | rafter_spacing_max: 1 – null | YAML zu weit (10, 50, 75, 81) | kopfband_unter_lichter_hoehe: 87–10000 | |
| sparren_abstand_max | 2SP_25grad | 10 – 10000 (16 Werte) | 10–10000 | 81–10000 | 75: sparren_ueberlappen | – (nicht erreicht) | sparren_breite, Dachbreite (Laufzeit) | rafter_spacing_max: 1 – null | YAML zu weit (10, 50, 75) | gesamthoehe_ueber_5m: 81–10000<br>kopfband_unter_lichter_hoehe: 81–10000 | |
| kopfband_ausladung | 1SP_5grad | 1 – 3000 (15 Werte) | 1–3000 | 1–1625 | – (nicht erreicht) | 1687: kopfband_kollision | lichte_hoehe, lichte_breite, pfosten, stellplaetze | knee_brace_reach: 1 – null | YAML zu weit (1687, 1750, 2000, 2500, 3000) | kopfband_unter_lichter_hoehe: 1–1625 | |
| kopfband_ausladung | 2SP_25grad | 1 – 3000 (15 Werte) | 1–3000 | 1–1562 | – (nicht erreicht) | 1625: kopfband_kollision | lichte_hoehe, lichte_breite, pfosten, stellplaetze | knee_brace_reach: 1 – null | YAML zu weit (1625, 1750, 2000, 2500, 3000) | gesamthoehe_ueber_5m: 1–1562<br>kopfband_unter_lichter_hoehe: 1–1562 | |
| kopfband_breite | 1SP_5grad | 1 – 400 (8 Werte) | 1–400 | 1–400 | – (nicht erreicht) | – (nicht erreicht) | traeger_tiefe | knee_brace_width: 1 – null | passt | kopfband_unter_lichter_hoehe: 1–400 | |
| kopfband_breite | 2SP_25grad | 1 – 400 (8 Werte) | 1–400 | 1–400 | – (nicht erreicht) | – (nicht erreicht) | traeger_tiefe | knee_brace_width: 1 – null | passt | gesamthoehe_ueber_5m: 1–400<br>kopfband_unter_lichter_hoehe: 1–400 | |
| kopfband_staerke | 1SP_5grad | 1 – 500 (8 Werte) | 1–500 | 1–500 | – (nicht erreicht) | – (nicht erreicht) | kopfband_ausladung | knee_brace_thickness: 1 – null | passt | kopfband_unter_lichter_hoehe: 1–500 | |
| kopfband_staerke | 2SP_25grad | 1 – 500 (8 Werte) | 1–500 | 1–500 | – (nicht erreicht) | – (nicht erreicht) | kopfband_ausladung | knee_brace_thickness: 1 – null | passt | gesamthoehe_ueber_5m: 1–500<br>kopfband_unter_lichter_hoehe: 1–500 | |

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

Läufe: 385, Median 0.7 s, Summe 290 s.

Langsamste Läufe:

- 2SP_25grad|sparren_abstand_max=10: 2.7 s
- 1SP_5grad|sparren_abstand_max=10: 1.7 s
- 2SP_25grad|sparren_abstand_max=50: 1.2 s
- 2SP_25grad|sparren_breite=60: 1.1 s
- 2SP_25grad|sparren_abstand_max=81: 1.1 s
