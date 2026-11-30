-- B01: Entscheidungsbaum, Entwürfe und Antworten.
-- Bedingungen, Listen und Standardwerte stehen als JSON-Text in Spalten mit
-- Endung _json; Grenzen als Dezimal-Text (bound_min/bound_max), damit
-- SQLite sie nicht als float speichert.

CREATE TABLE cad_template (
    id INTEGER PRIMARY KEY,
    template_id TEXT NOT NULL,
    template_revision TEXT NOT NULL,
    schema_version TEXT NOT NULL,
    status TEXT NOT NULL,
    title TEXT NOT NULL,
    locale TEXT NOT NULL,
    length_unit TEXT NOT NULL,
    notice_de TEXT,
    defaults_policy TEXT,
    extra_json TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    is_current BOOLEAN NOT NULL,
    loaded_at DATETIME NOT NULL,
    UNIQUE (template_id, template_revision)
);

CREATE TABLE cad_decision (
    id INTEGER PRIMARY KEY,
    template_pk INTEGER NOT NULL REFERENCES cad_template (id),
    node_id TEXT NOT NULL,
    sort_order INTEGER NOT NULL,
    parameter TEXT NOT NULL,
    cad_alias TEXT,
    asked BOOLEAN NOT NULL,
    question_de TEXT,
    label_de TEXT,
    help_de TEXT,
    type TEXT NOT NULL,
    unit TEXT,
    dimension_reference TEXT,
    bound_min TEXT,
    bound_max TEXT,
    bounds_scope TEXT,
    default_json TEXT,
    required BOOLEAN NOT NULL,
    depends_on_json TEXT NOT NULL,
    visible_if_json TEXT,
    required_if_json TEXT,
    confirm_if_json TEXT,
    cad_supported_values_json TEXT,
    term_de TEXT,
    synonyms_json TEXT NOT NULL,
    UNIQUE (template_pk, node_id)
);

CREATE TABLE cad_option (
    id INTEGER PRIMARY KEY,
    decision_pk INTEGER NOT NULL REFERENCES cad_decision (id),
    position INTEGER NOT NULL,
    value TEXT NOT NULL,
    label_de TEXT NOT NULL,
    cad_supported BOOLEAN NOT NULL,
    UNIQUE (decision_pk, value)
);

CREATE TABLE cad_plausibility_rule (
    id INTEGER PRIMARY KEY,
    template_pk INTEGER NOT NULL REFERENCES cad_template (id),
    rule_id TEXT NOT NULL,
    enabled BOOLEAN NOT NULL,
    category TEXT NOT NULL,
    severity TEXT NOT NULL,
    recheck_on_json TEXT NOT NULL,
    condition_json TEXT,
    message_de TEXT NOT NULL,
    pending_review_json TEXT,
    UNIQUE (template_pk, rule_id)
);

-- project_id ohne Fremdschlüssel: Die Projekte von Team A kommen erst mit B5.
CREATE TABLE cad_design (
    id INTEGER PRIMARY KEY,
    template_pk INTEGER NOT NULL REFERENCES cad_template (id),
    template_id TEXT NOT NULL,
    template_revision TEXT NOT NULL,
    status TEXT NOT NULL,
    project_id INTEGER,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL
);

CREATE TABLE cad_answer (
    id INTEGER PRIMARY KEY,
    design_pk INTEGER NOT NULL REFERENCES cad_design (id) ON DELETE CASCADE,
    decision_pk INTEGER NOT NULL REFERENCES cad_decision (id),
    value_text TEXT NOT NULL,
    source TEXT NOT NULL,
    confirmed BOOLEAN NOT NULL,
    updated_at DATETIME NOT NULL,
    UNIQUE (design_pk, decision_pk)
);
