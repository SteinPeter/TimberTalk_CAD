-- Änderungen am Carport in eigenen Worten (docs/features/bauteil-anklicken.md).
-- before_json und after_json: nur geänderte Knoten, je {"value", "source", "confirmed"}
-- oder null, wenn es keine Antwort gab.

CREATE TABLE cad_design_change (
    id INTEGER PRIMARY KEY,
    design_pk INTEGER NOT NULL REFERENCES cad_design (id) ON DELETE CASCADE,
    text TEXT NOT NULL,
    part_name TEXT,
    decision TEXT NOT NULL CHECK (decision IN ('fragebogen', 'freies_modell', 'rueckfrage')),
    message TEXT NOT NULL,
    before_json TEXT,
    after_json TEXT,
    ai_design_pk INTEGER REFERENCES cad_ai_design (id) ON DELETE SET NULL,
    model_id TEXT NOT NULL,
    input_tokens INTEGER NOT NULL,
    output_tokens INTEGER NOT NULL,
    created_at DATETIME NOT NULL,
    undone_at DATETIME
);

CREATE INDEX ix_cad_design_change_design ON cad_design_change (design_pk);

-- Carport-Entwurf, aus dem ein freies Modell übernommen wurde.
ALTER TABLE cad_ai_design ADD COLUMN source_design_pk INTEGER REFERENCES cad_design (id) ON DELETE SET NULL;
