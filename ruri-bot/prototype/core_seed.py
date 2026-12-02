"""Load the synthetic core-banking file into Postgres (CLAUDE.md Hard rule 10: synthetic data only).

    DATABASE_URL=... python core_seed.py      (migrations first: python pg_store.py migrate)

seed(url) replaces the core-banking tables in one transaction, so running it again changes nothing
that the file does not. Every record is validated with the same models the file loader uses.
"""
import json
import os
import sys
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb

import lookup
import pg_store

TABLES = (
    ("core_borrowers", "borrower_id", lookup.BorrowerRecord, "borrowers"),
    ("core_applications", "application_id", lookup.ApplicationRecord, "applications"),
    ("core_deposits", "deposit_id", lookup.DepositRecord, "deposits"),
    ("core_loans", "loan_id", lookup.LoanRecord, "loans"),
)


def seed(url: str, path: Path = lookup.CORE_BANKING_FILE) -> dict[str, int]:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    pg_store.migrate(url)
    counts = {}
    with psycopg.connect(url, connect_timeout=10) as c, c.transaction():
        for table, key, model, source in TABLES:
            c.execute(f"DELETE FROM {table}")
            for row in raw[source]:
                rec = model.model_validate(row)  # the same validation as the file loader
                c.execute(f"INSERT INTO {table} ({key}, body) VALUES (%s, %s)",
                          (getattr(rec, key), Jsonb(row)))
            counts[table] = len(raw[source])
        c.execute("DELETE FROM core_meta")
        c.execute("INSERT INTO core_meta (key, value) VALUES ('as_of', %s)", (raw["as_of"],))
    return counts


if __name__ == "__main__":
    url = os.environ.get("DATABASE_URL")
    if not url or sys.argv[1:]:
        sys.exit("usage: DATABASE_URL=... python core_seed.py")
    print("seeded:", ", ".join(f"{t} {n}" for t, n in seed(url).items()))
