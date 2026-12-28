-- Freie Modelle mit KI: Gespräch und Bauteillisten (docs/features/ki-modell.md).
-- Eine Nachricht mit parts_json ist eine Version des Modells.

CREATE TABLE cad_ai_design (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    created_at DATETIME NOT NULL
);

CREATE TABLE cad_ai_message (
    id INTEGER PRIMARY KEY,
    design_pk INTEGER NOT NULL REFERENCES cad_ai_design (id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    text TEXT NOT NULL,
    parts_json TEXT,
    model_id TEXT,
    input_tokens INTEGER NOT NULL,
    output_tokens INTEGER NOT NULL,
    created_at DATETIME NOT NULL
);

CREATE INDEX ix_cad_ai_message_design ON cad_ai_message (design_pk);
