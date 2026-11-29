"""Caps on live model calls (spec: Implementation Decisions, Caps; stories 5 and 6).

Only live model calls count: live document reads, live borrower-message rewrites and live reply
readings. Sidecar reads, reused extractions and `unavailable` placeholders make no call and never
count. Caps apply only when the mode is live (ANTHROPIC_API_KEY set).

Two caps, both rolling windows over the `usage` table:
  LIVE_CAP_DAILY               every client together, last 24 hours (default 200 calls)
  LIVE_CAP_HOURLY_PER_CLIENT   one client, last hour (default 30 calls)
A client is a salted hash (IP_HASH_SALT) of the platform-supplied IP. No raw IP is stored.

Reserve before the call, so a cap that is hit means no call is made:
- An upload request reserves all its live document reads up front (`budget(prepaid=n)`). If they do
  not fit, the request fails with 429 before any work. Unused reads are given back afterwards.
- Every live function (process.read_live, solution.claude_rewrite, replies.claude_read and the v1
  app.read_live) calls `take()` right before its model call; model_usage.record() follows the call.
  `take()` uses a prepaid read if the request has one, else reserves one call. If none is left it
  raises, no call is made, and the caller falls back (template message, keyword reading, or a
  document marked unreadable for the officer).

Counter: Postgres (`usage`, migrations/0002_usage.sql) whenever DATABASE_URL is set; each
reservation runs in one transaction under an advisory lock, so concurrent requests cannot both take
the last call. Locally with no DATABASE_URL, an in-process counter with the same caps. On Vercel a
missing database, a missing salt or a database failure fails closed (CapsUnavailable -> 503).
"""
from __future__ import annotations

import contextvars
import hashlib
import hmac
import logging
import os
import secrets
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Optional

log = logging.getLogger("caps")

CAPS_LOCK = 0x52555249_0002  # "RURI" 0002; distinct from pg_store.MIGRATE_LOCK
DEFAULT_DAILY = 200
DEFAULT_HOURLY = 30
DAY, HOUR = 24 * 3600, 3600


class CapExceeded(Exception):
    """A cap has no room for the calls asked for. The message is shown to the person."""


class CapsUnavailable(Exception):
    """Usage cannot be counted, so live calls are refused (fail closed)."""


def live() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def on_vercel() -> bool:
    return bool(os.environ.get("VERCEL_ENV"))


def _int_env(name: str, default: int) -> int:
    try:
        return max(0, int(os.environ.get(name, default)))
    except ValueError:
        return default


def limits() -> tuple[int, int]:
    return _int_env("LIVE_CAP_DAILY", DEFAULT_DAILY), _int_env("LIVE_CAP_HOURLY_PER_CLIENT", DEFAULT_HOURLY)


def _check(day_used: int, hour_used: int, n: int) -> None:
    daily, hourly = limits()
    if day_used + n > daily:
        raise CapExceeded(f"The demo's limit of {daily} live reads in 24 hours has been reached "
                          f"({day_used} used). Try again later, or use the sample documents.")
    if hour_used + n > hourly:
        raise CapExceeded(f"This connection's limit of {hourly} live reads per hour has been reached "
                          f"({hour_used} used, {n} needed). Try again later, or upload fewer documents.")


# ---------- counters ----------

class MemoryCounter:
    """Local only: one process, same caps, nothing persisted."""

    def __init__(self):
        self._lock = threading.Lock()
        self._rows: dict[int, list] = {}  # id -> [client, calls, at]
        self._next = 0

    def reserve(self, client: str, n: int) -> int:
        now = time.time()
        with self._lock:
            rows = [r for r in self._rows.values() if r[2] > now - DAY]
            _check(sum(r[1] for r in rows), sum(r[1] for r in rows if r[0] == client and r[2] > now - HOUR), n)
            self._next += 1
            self._rows[self._next] = [client, n, now]
            return self._next

    def settle(self, rid: int, used: int) -> None:
        with self._lock:
            if rid in self._rows:
                self._rows[rid][1] = used


class PostgresCounter:
    def __init__(self, url: str):
        self.url = url

    def _connect(self):
        import psycopg
        return psycopg.connect(self.url, autocommit=True, connect_timeout=5)

    def reserve(self, client: str, n: int) -> int:
        import psycopg
        try:
            with self._connect() as c, c.transaction():
                c.execute("SELECT pg_advisory_xact_lock(%s)", (CAPS_LOCK,))
                day_used, hour_used = c.execute(
                    "SELECT coalesce(sum(calls), 0), "
                    "coalesce(sum(calls) FILTER (WHERE client_hash = %s AND at > now() - interval '1 hour'), 0) "
                    "FROM usage WHERE at > now() - interval '24 hours'", (client,)).fetchone()
                _check(int(day_used), int(hour_used), n)
                return c.execute("INSERT INTO usage (client_hash, calls) VALUES (%s, %s) RETURNING id",
                                 (client, n)).fetchone()[0]
        except psycopg.Error as e:
            log.warning("usage counter failed: %s", type(e).__name__)
            raise CapsUnavailable("Live reading is off: the server cannot count usage right now.") from e

    def settle(self, rid: int, used: int) -> None:
        try:
            with self._connect() as c:
                c.execute("UPDATE usage SET calls = %s WHERE id = %s", (used, rid))
        except Exception as e:  # the reservation stands: over-counting is the safe side
            log.warning("could not give back unused reservation: %s", type(e).__name__)


_memory = MemoryCounter()
_local_salt = secrets.token_hex(16)


def reset_memory() -> None:
    """Tests only: an empty in-process counter."""
    global _memory
    _memory = MemoryCounter()


def counter():
    url = os.environ.get("DATABASE_URL")
    if url:
        return PostgresCounter(url)
    if on_vercel():
        raise CapsUnavailable("Live reading is off: no usage database is configured (DATABASE_URL).")
    return _memory


def client_hash(ip: Optional[str]) -> str:
    salt = os.environ.get("IP_HASH_SALT")
    if not salt:
        if on_vercel():
            raise CapsUnavailable("Live reading is off: usage cannot be counted per client (IP_HASH_SALT unset).")
        salt = _local_salt  # local: per process, so a hash is still never a raw IP
    return hmac.new(salt.encode(), (ip or "unknown").encode(), hashlib.sha256).hexdigest()[:32]


def platform_ip(headers, peer: Optional[str]) -> Optional[str]:
    """On Vercel the platform sets x-real-ip / x-forwarded-for (overwriting what a client sends);
    anywhere else those headers are client-controlled, so the socket peer is used."""
    if on_vercel():
        for h in ("x-real-ip", "x-vercel-forwarded-for", "x-forwarded-for"):
            v = headers.get(h)
            if v:
                return v.split(",")[0].strip()
    return peer


# ---------- per-request budget ----------

@dataclass
class Budget:
    client: str
    counter: object
    prepaid: int = 0
    lock: threading.Lock = field(default_factory=threading.Lock)


_budget: contextvars.ContextVar[Optional[Budget]] = contextvars.ContextVar("caps_budget", default=None)


@contextmanager
def budget(ip: Optional[str], prepaid: int = 0):
    """Wrap one request that may make live calls. In live mode: resolve the counter and client
    (CapsUnavailable on Vercel without them) and reserve `prepaid` calls up front (CapExceeded or
    CapsUnavailable before any work). Calls not used are given back at the end."""
    if not live():
        yield
        return
    ctr = counter()
    b = Budget(client=client_hash(ip), counter=ctr)
    rid = ctr.reserve(b.client, prepaid) if prepaid > 0 else None
    b.prepaid = prepaid
    token = _budget.set(b)
    try:
        yield
    finally:
        _budget.reset(token)
        if rid is not None and b.prepaid:
            ctr.settle(rid, prepaid - b.prepaid)


def take() -> None:
    """Call immediately before one live model call. Raises CapExceeded / CapsUnavailable, in which
    case the caller must not make the call."""
    b = _budget.get()
    if b is None:  # outside a request (scripts): still counted, under one shared client
        counter().reserve(client_hash("no-request"), 1)
        return
    with b.lock:
        if b.prepaid > 0:
            b.prepaid -= 1
            return
    b.counter.reserve(b.client, 1)
