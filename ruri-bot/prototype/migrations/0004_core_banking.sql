-- Synthetic core-banking records (samples_20/core_banking.json), loaded by core_seed.py.
-- Each record is kept whole as jsonb and read back by its ID, so the lookups stay exact.
CREATE TABLE core_meta (key text PRIMARY KEY, value text NOT NULL);
CREATE TABLE core_borrowers (borrower_id text PRIMARY KEY, body jsonb NOT NULL);
CREATE TABLE core_applications (application_id text PRIMARY KEY, body jsonb NOT NULL);
CREATE TABLE core_deposits (deposit_id text PRIMARY KEY, body jsonb NOT NULL);
CREATE TABLE core_loans (loan_id text PRIMARY KEY, body jsonb NOT NULL);
