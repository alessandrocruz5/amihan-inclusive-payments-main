-- Case store (spec: Implementation Decisions, Case store and Schema). No document bytes are stored.

-- One row per Case: its summary for listing, plus the recorded chain head. Appends lock this row.
CREATE TABLE cases (
    case_id        text PRIMARY KEY CHECK (case_id ~ '^[A-Za-z0-9-]{3,64}$'),
    sample_case    text,
    applicant      text,
    borrower_id    text,
    application_id text,
    language       text,
    reader         text,
    message_mode   text,
    policy_sha     text,
    prompt_sha     text,
    created_at     timestamptz NOT NULL DEFAULT now(),
    head_seq       integer NOT NULL DEFAULT 0,
    head_hash      text NOT NULL DEFAULT '0000000000000000000000000000000000000000000000000000000000000000'
);

-- The hash-chained Case timeline, append-only. `at` is kept as written (text) and payload and
-- citations as json (not jsonb) so every field reads back exactly as it was hashed.
CREATE TABLE case_events (
    case_id   text NOT NULL REFERENCES cases (case_id),
    seq       integer NOT NULL CHECK (seq >= 1),
    at        text NOT NULL,
    visit     integer NOT NULL,
    actor     text NOT NULL,
    kind      text NOT NULL,
    source    text NOT NULL,
    payload   json NOT NULL,
    citations json NOT NULL,
    prev_hash text NOT NULL,
    hash      text NOT NULL,
    UNIQUE (case_id, seq)
);

-- Reading cache: a document's full extraction (JSON text, never the document itself). The
-- timeline's extraction event records the sha256 of this body.
CREATE TABLE case_extractions (
    case_id text NOT NULL REFERENCES cases (case_id),
    key     text NOT NULL,
    body    text NOT NULL,
    PRIMARY KEY (case_id, key)
);
