-- Token-Verbrauch je KI-Aufruf (docs/features/token-verbrauch.md).
-- Zugleich Warteschlange: Was "offen" ist, geht noch an den Uni-Server.

CREATE TABLE cad_ai_usage (
    id INTEGER PRIMARY KEY,
    report_id TEXT NOT NULL UNIQUE,
    project_code TEXT,
    model TEXT NOT NULL,
    input_tokens INTEGER NOT NULL,
    output_tokens INTEGER NOT NULL,
    day TEXT NOT NULL,
    created_at DATETIME NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('offen', 'gesendet', 'abgelehnt')),
    reject_code TEXT,
    sent_at DATETIME
);

CREATE INDEX ix_cad_ai_usage_status ON cad_ai_usage (status);

-- Zufälliger Code, unter dem der Uni-Server das Projekt sieht. Entsteht vor der ersten KI-Anfrage.
ALTER TABLE cad_design ADD COLUMN project_code TEXT;

ALTER TABLE cad_ai_design ADD COLUMN project_code TEXT;
