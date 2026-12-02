-- Supervised autonomy settings (ADR 0004, proposed): the off switch, as an append-only log.
-- The current mode is the latest row for a Case, else the latest row for 'all'. Case ids and
-- officer usernames only: no borrower data. Repeatable: CI runs migrations twice.
CREATE TABLE IF NOT EXISTS autonomy_settings (
    id       bigserial PRIMARY KEY,
    scope    text NOT NULL CHECK (scope ~ '^(all|[A-Za-z0-9-]{3,64})$'),
    mode     text NOT NULL CHECK (mode IN ('manual', 'supervised')),
    officer  text NOT NULL CHECK (length(officer) BETWEEN 1 AND 80),
    why      text NOT NULL DEFAULT '' CHECK (length(why) <= 300),
    at       timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS autonomy_settings_scope ON autonomy_settings (scope, id);
