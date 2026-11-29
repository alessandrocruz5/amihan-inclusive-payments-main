"""Postgres Case store (Neon in deployment) and its migration runner.

Selected by case_store.from_env() whenever DATABASE_URL is set. Keeps the same contract as the
file store (tests/test_case_store_contract.py): each event row stores seq, prev_hash and its own
hash exactly as the Case engine wrote them; an append runs in one transaction that locks the
Case's row in `cases` (the chain head), so two concurrent appends to one Case cannot both succeed.

No document bytes are stored. Extractions (JSON text) live in `case_extractions`; uploaded files
are copied only into a temporary directory of this process (upload_dir).

Migrations: ordered SQL files in migrations/ (NNNN_name.sql), each applied once and recorded in
schema_migrations. Run them with `python pg_store.py migrate` (uses DATABASE_URL).
"""
from __future__ import annotations

import re
import shutil
import sys
import tempfile
import threading
import uuid
from pathlib import Path
from typing import Any, Mapping, Optional

import psycopg
from psycopg import conninfo, errors, sql

from case_store import CASE_ID_RE, CaseExistsError, Head, StaleHeadError, canon

MIGRATIONS = Path(__file__).parent / "migrations"
EVENT_FIELDS = ("seq", "at", "case_id", "visit", "actor", "kind", "source", "citations", "payload",
                "prev_hash", "hash")
META_FIELDS = ("sample_case", "applicant", "borrower_id", "application_id", "language", "reader",
               "message_mode", "policy_sha", "prompt_sha")
# Advisory lock keys used by this app (pg_advisory_xact_lock). Keep them distinct.
MIGRATE_LOCK = 0x52555249_0001  # "RURI" 0001


def _connect(url: str) -> psycopg.Connection:
    return psycopg.connect(url, autocommit=True, connect_timeout=10)


# ---------- migrations ----------

def migration_files() -> list[Path]:
    files = sorted(MIGRATIONS.glob("*.sql"))
    for f in files:
        if not re.fullmatch(r"\d{4}_[a-z0-9_]+\.sql", f.name):
            raise ValueError(f"bad migration file name {f.name!r}")
    return files


def migrate(url: str) -> list[str]:
    """Apply every migration not yet recorded in schema_migrations, in order, in one transaction
    under an advisory lock (so two runners cannot apply the same file). Returns the versions applied."""
    applied_now = []
    with _connect(url) as c, c.transaction():
        c.execute("SELECT pg_advisory_xact_lock(%s)", (MIGRATE_LOCK,))
        c.execute("CREATE TABLE IF NOT EXISTS schema_migrations ("
                  "version text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())")
        done = {r[0] for r in c.execute("SELECT version FROM schema_migrations")}
        for f in migration_files():
            version = f.stem
            if version in done:
                continue
            c.execute(f.read_text(encoding="utf-8"))
            c.execute("INSERT INTO schema_migrations (version) VALUES (%s)", (version,))
            applied_now.append(version)
    return applied_now


# ---------- scratch schemas (tests and check scripts) ----------

def create_scratch_schema(url: str, prefix: str) -> str:
    """Create an empty schema on the server at `url`; return a connection string scoped to it
    (search_path), so each test or check run gets a fresh, isolated database namespace."""
    if not re.fullmatch(r"[a-z0-9_]{1,20}", prefix):
        raise ValueError("bad scratch prefix")
    name = f"scratch_{prefix}_{uuid.uuid4().hex[:10]}"
    with _connect(url) as c:
        c.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(name)))
    return conninfo.make_conninfo(url, options=f"-csearch_path={name}")


def drop_scratch_schema(scoped_url: str) -> None:
    opts = conninfo.conninfo_to_dict(scoped_url).get("options") or ""
    m = re.fullmatch(r"-csearch_path=(scratch_[a-z0-9_]+)", str(opts))
    if not m:
        raise ValueError("not a scratch schema connection string")
    with _connect(scoped_url) as c:
        c.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(m.group(1))))


# ---------- the store ----------

class PostgresCaseStore:
    """A CaseStore on Postgres. One connection per thread (autocommit, explicit transactions)."""

    def __init__(self, url: str):
        self.url = url
        self._local = threading.local()
        self._uploads: Optional[Path] = None
        self._uploads_lock = threading.Lock()

    def _conn(self) -> psycopg.Connection:
        c = getattr(self._local, "conn", None)
        if c is None or c.closed or c.broken:
            c = self._local.conn = _connect(self.url)
        return c

    @staticmethod
    def _check_id(case_id: str) -> None:
        if not isinstance(case_id, str) or not CASE_ID_RE.fullmatch(case_id):
            raise KeyError(f"bad case id {case_id!r}")

    def _head_row(self, c, case_id: str, lock: bool = False):
        self._check_id(case_id)
        q = "SELECT head_seq, head_hash FROM cases WHERE case_id = %s" + (" FOR UPDATE" if lock else "")
        row = c.execute(q, (case_id,)).fetchone()
        if row is None:
            raise KeyError(f"unknown case {case_id!r}")
        return Head(row[0], row[1])

    def create(self, case_id: str, meta: Mapping[str, Any]) -> None:
        self._check_id(case_id)
        vals = [None if meta.get(k) is None else str(meta.get(k)) for k in META_FIELDS]
        cur = self._conn().execute(
            f"INSERT INTO cases (case_id, {', '.join(META_FIELDS)}) VALUES (%s{', %s' * len(META_FIELDS)}) "
            "ON CONFLICT (case_id) DO NOTHING", (case_id, *vals))
        if cur.rowcount == 0:
            raise CaseExistsError(f"case {case_id!r} exists")

    def exists(self, case_id: str) -> bool:
        try:
            self._check_id(case_id)
        except KeyError:
            return False
        return self._conn().execute("SELECT 1 FROM cases WHERE case_id = %s", (case_id,)).fetchone() is not None

    def head(self, case_id: str) -> Head:
        return self._head_row(self._conn(), case_id)

    def events(self, case_id: str) -> list[dict]:
        c = self._conn()
        with c.transaction():  # one snapshot for the existence check and the rows
            self._head_row(c, case_id)
            rows = c.execute(f"SELECT {', '.join(EVENT_FIELDS)} FROM case_events WHERE case_id = %s ORDER BY seq",
                             (case_id,)).fetchall()
        return [dict(zip(EVENT_FIELDS, r)) for r in rows]

    def append(self, case_id: str, event: Mapping[str, Any], expected_prev_hash: str) -> None:
        extra = set(event) - set(EVENT_FIELDS)
        if extra:
            raise ValueError(f"event has fields the store does not keep: {sorted(extra)}")
        c = self._conn()
        try:
            with c.transaction():
                head = self._head_row(c, case_id, lock=True)  # waits for any other append to this Case
                if (head.hash != expected_prev_hash or event.get("prev_hash") != head.hash
                        or event.get("seq") != head.seq + 1):
                    raise StaleHeadError(f"case {case_id}: append does not extend the current head (seq {head.seq})")
                c.execute(
                    "INSERT INTO case_events (seq, at, case_id, visit, actor, kind, source, citations, payload, "
                    "prev_hash, hash) VALUES (%s, %s, %s, %s, %s, %s, %s, %s::json, %s::json, %s, %s)",
                    (event["seq"], event["at"], case_id, event["visit"], event["actor"], event["kind"],
                     event["source"], canon(event["citations"]), canon(event["payload"]),
                     event["prev_hash"], event["hash"]))
                c.execute("UPDATE cases SET head_seq = %s, head_hash = %s WHERE case_id = %s",
                          (event["seq"], event["hash"], case_id))
        except errors.UniqueViolation as e:  # backstop: the row lock should already prevent this
            raise StaleHeadError(f"case {case_id}: seq {event.get('seq')} already written") from e

    def list_case_ids(self) -> list[str]:
        return [r[0] for r in self._conn().execute("SELECT case_id FROM cases ORDER BY case_id")]

    @staticmethod
    def _check_key(key: str) -> None:
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,160}", key):
            raise KeyError(f"bad extraction key {key!r}")

    def save_extraction(self, case_id: str, key: str, body: str) -> None:
        self._check_id(case_id)
        self._check_key(key)
        try:
            self._conn().execute(
                "INSERT INTO case_extractions (case_id, key, body) VALUES (%s, %s, %s) "
                "ON CONFLICT (case_id, key) DO UPDATE SET body = EXCLUDED.body", (case_id, key, body))
        except errors.ForeignKeyViolation as e:
            raise KeyError(f"unknown case {case_id!r}") from e

    def load_extraction(self, case_id: str, key: str) -> Optional[str]:
        self._check_id(case_id)
        self._check_key(key)
        row = self._conn().execute("SELECT body FROM case_extractions WHERE case_id = %s AND key = %s",
                                   (case_id, key)).fetchone()
        return row[0] if row else None

    def purge_created_before(self, cutoff) -> list[str]:
        """One transaction: lock the old Cases' rows (skipping any another process holds, e.g. an
        append in progress; they go next time), then delete their extractions, events and rows."""
        c = self._conn()
        with c.transaction():
            ids = [r[0] for r in c.execute(
                "SELECT case_id FROM cases WHERE created_at < %s ORDER BY case_id FOR UPDATE SKIP LOCKED", (cutoff,))]
            if ids:
                c.execute("DELETE FROM case_extractions WHERE case_id = ANY(%s)", (ids,))
                c.execute("DELETE FROM case_events WHERE case_id = ANY(%s)", (ids,))
                c.execute("DELETE FROM cases WHERE case_id = ANY(%s)", (ids,))
        if self._uploads is not None:
            for cid in ids:
                shutil.rmtree(self._uploads / cid, ignore_errors=True)
        return ids

    def upload_dir(self, case_id: str) -> Path:
        """A per-process temporary directory: uploads are never stored in the database."""
        self._check_id(case_id)
        with self._uploads_lock:
            if self._uploads is None:
                self._uploads = Path(tempfile.mkdtemp(prefix="ruribot_uploads_"))
        return self._uploads / case_id


if __name__ == "__main__":
    import os
    if sys.argv[1:] != ["migrate"] or not os.environ.get("DATABASE_URL"):
        sys.exit("usage: DATABASE_URL=... python pg_store.py migrate")
    applied = migrate(os.environ["DATABASE_URL"])
    print(f"applied {len(applied)} migration(s): {', '.join(applied) or 'none pending'}")
