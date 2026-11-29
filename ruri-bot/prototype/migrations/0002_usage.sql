-- Usage counting for the live-call caps (caps.py; spec: Implementation Decisions, Caps).
-- One row per reservation: a salted hash of the client's IP (never the IP), how many live model
-- calls were reserved (reduced afterwards to those actually made) and when.
CREATE TABLE usage (
    id          bigserial PRIMARY KEY,
    client_hash text NOT NULL,
    calls       integer NOT NULL CHECK (calls >= 0),
    at          timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX usage_at ON usage (at);
CREATE INDEX usage_client_at ON usage (client_hash, at);
