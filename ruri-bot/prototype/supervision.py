"""The off switch for supervised autonomy (ADR 0004, proposed): which mode each Case runs in, who
set it, when and why.

Settings are an append-only log. The current mode for a Case is its latest Case-level entry, else
the latest entry for all Cases, else the policy default (manual). AUTONOMY_DISABLED=1 forces manual
everywhere and is checked first, so sending on its own can be stopped without a database write.
Only signed-in officers change settings (the routes are officer-only, gate.py); the agent and the
model have no path to them (Hard rule 7).

Two stores, chosen like officers.py: Postgres (table autonomy_settings, migration 0004) when
DATABASE_URL is set, else a JSON file next to the Case store. Entries hold Case ids and officer
usernames only, no borrower data.
"""
from __future__ import annotations

import json
import os
import re
import threading
from datetime import datetime
from pathlib import Path
from typing import Optional

import logging

import autonomy
from lookup import PH_TZ

log = logging.getLogger("supervision")

ALL = "all"
_SCOPE = re.compile(r"^(all|[A-Za-z0-9-]{3,64})$")


def _entry(scope: str, mode: str, officer: str, why: str, at: Optional[datetime] = None) -> dict:
    if not _SCOPE.match(scope or ""):
        raise ValueError("scope is 'all' or a Case id")
    if mode not in autonomy.MODES:
        raise ValueError(f"mode must be one of {autonomy.MODES}")
    officer, why = (officer or "").strip(), (why or "").strip()
    if not officer or len(officer) > 80:
        raise ValueError("officer required (max 80 characters)")
    if len(why) > 300:
        raise ValueError("why is limited to 300 characters")
    return {"scope": scope, "mode": mode, "officer": officer, "why": why,
            "at": (at or datetime.now(PH_TZ)).isoformat(timespec="seconds")}


class _Base:
    def entries(self) -> list[dict]:  # oldest first
        raise NotImplementedError

    def _add(self, e: dict) -> None:
        raise NotImplementedError

    def set(self, scope: str, mode: str, officer: str, why: str = "", at: Optional[datetime] = None) -> dict:
        e = _entry(scope, mode, officer, why, at)
        self._add(e)
        return e

    def mode_for(self, case_id: Optional[str] = None) -> str:
        if os.environ.get("AUTONOMY_DISABLED", "").strip().lower() in ("1", "true", "yes", "on"):
            return "manual"
        case_mode = all_mode = None
        try:
            entries = self.entries()
        except Exception as e:  # e.g. migration 0004 not run: fail safe, an officer sends each message
            log.warning("autonomy settings unreadable (%s); using manual", type(e).__name__)
            return "manual"
        for e in entries:
            if e["scope"] == ALL:
                all_mode = e["mode"]
            elif case_id and e["scope"] == case_id:
                case_mode = e["mode"]
        return case_mode or all_mode or autonomy.policy().default_mode


class MemorySettings(_Base):
    """For tests and for runs where no store can be written."""
    def __init__(self):
        self._e: list[dict] = []

    def entries(self) -> list[dict]:
        return list(self._e)

    def _add(self, e: dict) -> None:
        self._e.append(e)


class FileSettings(_Base):
    def __init__(self, path: Path | str):
        self.path = Path(path)
        self._lock = threading.Lock()

    def entries(self) -> list[dict]:
        try:
            return json.loads(self.path.read_text())
        except FileNotFoundError:
            return []

    def _add(self, e: dict) -> None:
        with self._lock:
            rows = self.entries() + [e]
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(rows, ensure_ascii=False, indent=1))
            tmp.replace(self.path)


class PostgresSettings(_Base):
    def __init__(self, url: str):
        self.url = url

    def _conn(self):
        import psycopg
        return psycopg.connect(self.url, connect_timeout=15)

    def entries(self) -> list[dict]:
        with self._conn() as c:
            rows = c.execute("SELECT scope, mode, officer, why, at FROM autonomy_settings ORDER BY id").fetchall()
        return [{"scope": s, "mode": m, "officer": o, "why": w, "at": a.astimezone(PH_TZ).isoformat(timespec="seconds")}
                for s, m, o, w, a in rows]

    def _add(self, e: dict) -> None:
        with self._conn() as c:
            c.execute("INSERT INTO autonomy_settings (scope, mode, officer, why, at) VALUES (%s, %s, %s, %s, %s)",
                      (e["scope"], e["mode"], e["officer"], e["why"], e["at"]))


def from_env() -> _Base:
    url = os.environ.get("DATABASE_URL")
    if url:
        return PostgresSettings(url)
    if os.environ.get("VERCEL_ENV"):
        return MemorySettings()  # the temporary demo store: nothing outlives the process anyway
    root = Path(os.environ.get("CASE_STORE_DIR") or Path(__file__).parent / ".case_store")
    return FileSettings(root / "autonomy_settings.json")
