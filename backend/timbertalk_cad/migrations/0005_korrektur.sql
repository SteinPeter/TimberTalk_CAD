-- Automatische Korrektur freier Modelle (docs/features/auto-korrektur.md).
-- 0 = normale Nachricht, 1 oder 2 = Runde. Frage und Antwort einer Runde tragen dieselbe Zahl.

ALTER TABLE cad_ai_message ADD COLUMN correction INTEGER NOT NULL DEFAULT 0;
