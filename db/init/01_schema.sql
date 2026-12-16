CREATE TABLE invoices (
    id                SERIAL PRIMARY KEY,
    pipeline          TEXT NOT NULL CHECK (pipeline IN ('n8n', 'python')),
    file_name         TEXT NOT NULL,
    status            TEXT NOT NULL CHECK (status IN ('received', 'extracted', 'valid', 'needs_review', 'failed')),
    document_number   TEXT,
    issue_date        DATE,
    sale_date         DATE,
    due_date          DATE,
    currency          TEXT,
    seller_name       TEXT,
    seller_tax_id     TEXT,
    buyer_name        TEXT,
    buyer_tax_id      TEXT,
    net_total         NUMERIC(12,2),
    vat_total         NUMERIC(12,2),
    gross_total       NUMERIC(12,2),
    raw_text          TEXT,
    llm_output        JSONB,
    llm_duration_ms   INTEGER,
    total_duration_ms INTEGER,
    prompt_tokens     INTEGER,
    completion_tokens INTEGER,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_invoices_duplicate ON invoices (pipeline, document_number, seller_tax_id);

CREATE TABLE invoice_items (
    id          SERIAL PRIMARY KEY,
    invoice_id  INTEGER NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
    position    INTEGER NOT NULL,
    description TEXT,
    quantity    NUMERIC(12,3),
    unit_net    NUMERIC(12,2),
    vat_rate    NUMERIC(5,2),
    line_net    NUMERIC(12,2),
    line_vat    NUMERIC(12,2),
    line_gross  NUMERIC(12,2)
);

CREATE TABLE validation_results (
    id          SERIAL PRIMARY KEY,
    invoice_id  INTEGER NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
    severity    TEXT NOT NULL CHECK (severity IN ('error', 'warning')),
    code        TEXT NOT NULL,
    field       TEXT,
    message     TEXT
);