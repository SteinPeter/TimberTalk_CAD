<!-- Kopie aus dem Repository TimberTalk_Server (docs/schnittstelle.md), Stand 28.12.2026. Dort steht das Original: Änderungen erst dort, dann hier. -->

# Schnittstelle: TimberTalk meldet Token-Zahlen

Gilt für Team A, Team B und diesen Server. Version 1.

## Grundsätze

- Die Verbindung geht immer vom Betrieb aus. Der Server ruft nichts ab.
- Gesendet werden nur die Felder unten. Weitere Felder lehnt der Server ab.
- Fällt der Server aus, arbeitet TimberTalk normal weiter und sendet später.

## `POST /api/reports`

Kopfzeile `Authorization: Bearer <Zugang des Betriebs>`. Der Zugang sagt dem Server, welcher Betrieb meldet. Er steht nie im Inhalt.

```json
{
  "version": 1,
  "meldungen": [
    {
      "meldung_id": "7f3a1c52-6f0e-4a0e-9b1d-0c5f0a3b9e11",
      "projekt": "K7M2Q4XD",
      "modul": "cad",
      "ki": "claude-sonnet-5-6",
      "token_gesendet": 2000,
      "token_erhalten": 400,
      "tag": "2026-12-28"
    }
  ]
}
```

| Feld | Regel |
|---|---|
| `meldung_id` | UUID, je KI-Aufruf neu. Dieselbe Nummer zählt je Betrieb nur einmal. |
| `projekt` | Projektcode oder `null` für Aufrufe ohne Projekt |
| `modul` | `app` (Team A) oder `cad` (Team B) |
| `ki` | Modellname beim Anbieter, 1 bis 80 Zeichen aus `a-z A-Z 0-9 . _ : / -` |
| `token_gesendet`, `token_erhalten` | Ganze Zahl von 0 bis 100.000.000 |
| `tag` | Tag des Aufrufs, höchstens 400 Tage alt und höchstens 1 Tag in der Zukunft |

Höchstens 500 Meldungen und 256 KB je Anfrage. Auch gescheiterte KI-Aufrufe werden gemeldet, wenn sie Token gekostet haben.

**Projektcode:** 8 Zeichen aus `0123456789ABCDEFGHJKMNPQRSTVWXYZ` (ohne I, L, O und U). TimberTalk würfelt ihn einmal je Projekt und zeigt ihn beim Projekt an. Er wird nie aus Name, Kunde oder Projektnummer berechnet. Angezeigt wird er als `K7M2-Q4XD`.

### Antwort 200

```json
{"angenommen": ["…"], "bekannt": ["…"], "abgelehnt": [{"meldung_id": "…", "code": "tag_ungueltig"}]}
```

Jede Meldung wird einzeln geprüft, damit eine falsche nicht alle anderen aufhält. TimberTalk löscht `angenommen` und `bekannt` aus der Warteschlange und sendet `abgelehnt` nicht noch einmal. Hat eine Meldung keine gültige `meldung_id`, steht dort `null` und zusätzlich `position` (ab 0).

### Fehler

| Status | Code | Was TimberTalk tut |
|---|---|---|
| 400 | `inhalt_ungueltig` | Nicht erneut senden, Fehler anzeigen |
| 401 | `zugang_ungueltig` | Nicht erneut senden, Hinweis „Zugang prüfen“ |
| 413 | `zu_gross` | In kleineren Paketen senden |
| 429 | `zu_oft` | Nach `Retry-After` Sekunden erneut |
| 5xx oder keine Verbindung | | Später erneut, mit wachsendem Abstand |

Format: `{"errors": [{"code": "…", "meldung": "…"}]}`. Fehler und Protokolle wiederholen nie den gesendeten Inhalt.
