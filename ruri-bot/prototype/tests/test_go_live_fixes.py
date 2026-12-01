"""Fixes found in the production smoke test (ticket 09).

1. A live call that fails after it was reserved under the caps must still land on the Case timeline
   (guardrail 5: every tool call is logged), with zero cost and the error class only.
2. Writing a Case timeline to Postgres must not cost a database round trip per event: from Vercel
   each round trip to Neon is ~0.2 s. An engine operation writes its events in one statement.
"""
import collections
from types import SimpleNamespace

import pytest

import app
from tests.test_cost_and_retention import _model_calls, _open, store  # noqa: F401  (fixture re-export)


class BadRequestError(Exception):
    """Stands in for anthropic.BadRequestError (e.g. no credit on the account)."""


@pytest.fixture
def failing_claude(monkeypatch):
    import anthropic
    calls = []

    class FakeMessages:
        def parse(self, *, model, max_tokens, output_format, messages):
            calls.append(output_format.__name__)
            raise BadRequestError("Your credit balance is too low (secret detail that must not be stored)")

    class FakeClient:
        def __init__(self, *a, **kw):
            self.messages = FakeMessages()

    monkeypatch.setattr(anthropic, "Anthropic", FakeClient)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    return calls


def test_failed_live_call_is_on_the_case_timeline_with_zero_cost(client, store, failing_claude):
    cid = _open(client, "C10")
    assert failing_claude, "the sample Case should attempt the live message rewrite"
    events = _model_calls(client, cid)
    failed = [e for e in events if e["payload"].get("failed")]
    assert len(failed) == len(failing_claude)
    p = failed[0]["payload"]
    assert p["failed"] == "BadRequestError"
    assert p["cost_usd"] == 0 and p["input_tokens"] == 0 and p["output_tokens"] == 0
    assert "secret" not in str(failed[0])
    assert client.get(f"/v2/engine/cases/{cid}/events").json()["verified"] is True


@pytest.fixture
def statements(monkeypatch):
    """Counts the SQL statements this process sends to Postgres while the block runs."""
    import contextlib
    import psycopg
    orig = psycopg.Connection.execute

    @contextlib.contextmanager
    def count():
        counts = collections.Counter()

        def counting(self, query, *a, **kw):
            counts["statements"] += 1
            return orig(self, query, *a, **kw)

        monkeypatch.setattr(psycopg.Connection, "execute", counting)
        try:
            yield counts
        finally:
            monkeypatch.setattr(psycopg.Connection, "execute", orig)
    return count


@pytest.fixture
def pg_engine(monkeypatch, pg_scratch, offline):
    monkeypatch.setenv("DATABASE_URL", pg_scratch)
    monkeypatch.delattr(app._engine, "inst", raising=False)
    yield
    monkeypatch.delattr(app._engine, "inst", raising=False)


# Each statement is a round trip to Neon (~0.2 s from Vercel): a Case operation writes its whole burst
# of timeline events in one statement, so opening a Case or a return visit costs a handful of round
# trips however many events it records (C10 records ~38 on opening).
ROUND_TRIP_BUDGET = 15


def test_opening_a_case_on_postgres_takes_a_handful_of_statements(client, pg_engine, statements):
    with statements() as counts:
        cid = _open(client, "C10")
    n_events = client.get(f"/v2/engine/cases/{cid}/events").json()["total"]
    assert n_events > 30  # the budget below is far below one statement per event
    assert counts["statements"] <= ROUND_TRIP_BUDGET, f"{counts['statements']} statements for {n_events} events"


def test_a_return_visit_on_a_new_instance_takes_a_handful_of_statements(client, pg_engine, statements, monkeypatch):
    cid = _open(client, "C10")
    before = client.get(f"/v2/engine/cases/{cid}/events").json()["total"]
    monkeypatch.delattr(app._engine, "inst")  # another serverless instance: no head cached in this process
    with statements() as counts:
        r = client.post(f"/v2/engine/cases/{cid}/documents", data={"use_samples": "1"})
    assert r.status_code == 200, r.text
    body = client.get(f"/v2/engine/cases/{cid}/events").json()
    assert body["total"] - before > 15 and body["verified"] is True
    assert counts["statements"] <= ROUND_TRIP_BUDGET, f"{counts['statements']} statements for {body['total'] - before} events"


@pytest.fixture
def client(client, monkeypatch, tmp_path):
    """These tests read officer-only routes (timeline, metrics), so their client is signed in as
    the test officer (ADR 0003). The base `client` fixture stays unsigned."""
    from conftest import officer_env, sign_in_officer
    officer_env(monkeypatch, tmp_path)
    assert sign_in_officer(client).status_code == 303
    return client
