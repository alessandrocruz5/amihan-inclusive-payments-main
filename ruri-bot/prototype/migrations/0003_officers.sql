-- Loan officer accounts (ADR 0003). Passwords are stored only as scrypt hashes (officers.py).
CREATE TABLE IF NOT EXISTS officers (
    username      text PRIMARY KEY CHECK (username ~ '^[a-z0-9][a-z0-9._-]{2,39}$'),
    password_hash text        NOT NULL,
    disabled      boolean     NOT NULL DEFAULT false,
    created_at    timestamptz NOT NULL DEFAULT now()
);
