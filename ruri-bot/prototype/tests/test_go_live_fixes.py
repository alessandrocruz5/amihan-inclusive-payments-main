"""Fixes found in the production smoke test (ticket 09).

1. A live call that fails after it was reserved under the caps must still land on the Case timeline
   (guardrail 5: every tool call is logged), with zero cost and the error class only.
2. Writing a Case timeline to Postgres must not cost several database round trips per event: on
   Neon each round trip is tens of milliseconds, and opening one Case took about a minute.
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


def test_postgres_writes_one_statement_per_timeline_event(client, monkeypatch, pg_scratch, offline):
    import psycopg
    monkeypatch.setenv("DATABASE_URL", pg_scratch)
    monkeypatch.delattr(app._engine, "inst", raising=False)
    counts = collections.Counter()
    orig = psycopg.Connection.execute

    def counting(self, query, *a, **kw):
        counts["statements"] += 1
        return orig(self, query, *a, **kw)

    monkeypatch.setattr(psycopg.Connection, "execute", counting)
    cid = _open(client, "C10")
    opened = counts["statements"]
    monkeypatch.setattr(psycopg.Connection, "execute", orig)
    n_events = client.get(f"/v2/engine/cases/{cid}/events").json()["total"]
    # one statement per event, plus a small fixed overhead (create, metadata, extractions, purge)
    assert opened <= n_events + 25, f"{opened} statements for {n_events} events"
    monkeypatch.delattr(app._engine, "inst", raising=False)
