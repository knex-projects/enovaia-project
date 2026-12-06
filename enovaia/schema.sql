CREATE TABLE obf (
    code text PRIMARY KEY,
    description text NOT NULL,
    guidance text NOT NULL,
    active boolean NOT NULL DEFAULT TRUE,
    position integer GENERATED ALWAYS AS IDENTITY UNIQUE
);

CREATE TABLE obf_relation (
    code_a text NOT NULL REFERENCES obf (code),
    code_b text NOT NULL REFERENCES obf (code),
    kind text NOT NULL CHECK (kind IN ('pair', 'exclusive')),
    PRIMARY KEY (code_a, code_b)
);

CREATE TABLE base_version (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    reason text NOT NULL CHECK (reason IN ('seed', 'correction', 'conflict', 'batch', 'revert')),
    author text NOT NULL,
    created_at timestamp with time zone NOT NULL DEFAULT CURRENT_TIMESTAMP,
    reverts_version_id integer REFERENCES base_version (id)
);

CREATE TABLE suggestion (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_at timestamp with time zone NOT NULL DEFAULT CURRENT_TIMESTAMP,
    ruling text NOT NULL,
    lawsuit text,
    base_version_id integer NOT NULL REFERENCES base_version (id),
    model text NOT NULL,
    prompt_hash text NOT NULL,
    abstained boolean NOT NULL,
    abstention_reason text,
    input_tokens integer,
    output_tokens integer,
    cost_usd numeric,
    latency_ms integer,
    outcome text CHECK (outcome IN ('accepted', 'corrected', 'discarded')),
    reviewer text,
    reviewed_at timestamp with time zone
);

CREATE TABLE cases (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    external_id text,
    lawsuit text NOT NULL,
    decision_type text,
    ruling text NOT NULL,
    ruling_hash text NOT NULL,
    source text NOT NULL CHECK (source IN ('seed', 'correction', 'batch', 'synthetic')),
    author text NOT NULL,
    created_at timestamp with time zone NOT NULL DEFAULT CURRENT_TIMESTAMP,
    suggestion_id integer REFERENCES suggestion (id),
    supersedes_case_id integer REFERENCES cases (id)
);

CREATE INDEX cases_lawsuit ON cases (lawsuit);

CREATE INDEX cases_ruling_hash ON cases (ruling_hash);

CREATE TABLE case_obf (
    case_id integer NOT NULL REFERENCES cases (id),
    obf_code text NOT NULL REFERENCES obf (code),
    PRIMARY KEY (case_id, obf_code)
);

CREATE TABLE base_change (
    version_id integer NOT NULL REFERENCES base_version (id),
    case_id integer NOT NULL REFERENCES cases (id),
    action text NOT NULL CHECK (action IN ('add', 'remove')),
    PRIMARY KEY (version_id, case_id)
);

CREATE TABLE blocked_lawsuit (
    lawsuit text PRIMARY KEY
);

CREATE TABLE suggestion_precedent (
    suggestion_id integer NOT NULL REFERENCES suggestion (id),
    case_id integer NOT NULL REFERENCES cases (id),
    rank integer NOT NULL CHECK (rank BETWEEN 1 AND 5),
    slot text NOT NULL CHECK (slot IN ('bm25', 'rare_obf')),
    PRIMARY KEY (suggestion_id, case_id)
);

CREATE TABLE suggestion_obf (
    suggestion_id integer NOT NULL REFERENCES suggestion (id),
    obf_code text NOT NULL REFERENCES obf (code),
    kind text NOT NULL CHECK (kind IN ('indicated', 'to_check')),
    justification text,
    excerpt text,
    votes integer NOT NULL CHECK (votes BETWEEN 0 AND 5),
    band text CHECK (band IN ('high', 'medium', 'low')),
    declared_confidence integer,
    PRIMARY KEY (suggestion_id, obf_code)
);

CREATE VIEW active_cases AS
SELECT
    cases.id,
    cases.external_id,
    cases.lawsuit,
    cases.decision_type,
    cases.ruling,
    cases.ruling_hash,
    cases.source,
    cases.author,
    cases.created_at,
    cases.suggestion_id,
    cases.supersedes_case_id
FROM cases
JOIN (
    SELECT
        case_id,
        action,
        row_number() OVER (PARTITION BY case_id ORDER BY version_id DESC) AS recency
    FROM base_change
) AS latest_change ON latest_change.case_id = cases.id
WHERE latest_change.recency = 1 AND latest_change.action = 'add';
