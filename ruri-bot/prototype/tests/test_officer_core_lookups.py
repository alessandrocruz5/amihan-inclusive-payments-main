"""Eval case 23: officer-only core-banking reads for the MCP read tools (ADR 0005; CLAUDE.md Hard
rules 5, 6, 7, 8, 9, 11).

GET /v2/engine/cases/{id}/core/{customer|loans|deposits} return the Case's own borrower record, loans
or deposits, exactly by ID, with citations. Each call is logged on that Case's timeline with the
signed-in officer who asked. A Case with no borrower record answers "no record found", never a guess.
Account numbers are masked. The routes are officer-only, read-only, and carry no score or decision.

Synthetic data only.
"""
import re

import pytest

import app
import lookup
from conftest import OFFICER_USER, officer_env, sign_in_officer

ROUTES = ("customer", "loans", "deposits")
NO_DECISION_KEYS = {"score", "rank", "recommendation", "decision", "approve", "decline"}


@pytest.fixture
def signed_in(monkeypatch, tmp_path, client):
    monkeypatch.setenv("DEMO_OFFLINE", "1")
    monkeypatch.setenv("CASE_STORE_DIR", str(tmp_path / "cases"))
    monkeypatch.delattr(app._engine, "inst", raising=False)
    officer_env(monkeypatch, tmp_path)
    assert sign_in_officer(client).status_code == 303
    yield client
    monkeypatch.delattr(app._engine, "inst", raising=False)


def _open(case):
    return app._engine()[0].open_case(case)


def _lookup_events(case_id):
    return [e for e in app._engine()[0].events(case_id) if e.kind == "lookup" and e.payload.get("requested_by")]


@pytest.mark.parametrize("what", ROUTES)
def test_anonymous_visitors_are_refused(what, client, monkeypatch, tmp_path):
    officer_env(monkeypatch, tmp_path)
    r = client.get(f"/v2/engine/cases/C07-any/core/{what}")
    assert r.status_code == 401


def test_customer_is_the_cases_own_borrower_exactly_with_masked_account(signed_in):
    st = _open("C07")
    r = signed_in.get(f"/v2/engine/cases/{st.case_id}/core/customer")
    assert r.status_code == 200
    body = r.json()
    expected = lookup.CoreBanking().borrower(st.borrower_id)
    assert body["found"] is True and body["citations"] == [st.borrower_id]
    rec = body["record"]
    assert rec["borrower_id"] == st.borrower_id and rec["full_name"] == expected.record.full_name
    full = expected.record.deposit_account_id
    assert rec["deposit_account_id"] != full and rec["deposit_account_id"].endswith(full[-4:]), "account masked"
    assert body["data_source"] and not NO_DECISION_KEYS & set(body)


def test_loans_and_deposits_match_core_banking_with_citations(signed_in):
    st = _open("C07")
    full = lookup.CoreBanking().financial_history(st.borrower_id)
    loans = signed_in.get(f"/v2/engine/cases/{st.case_id}/core/loans").json()
    deps = signed_in.get(f"/v2/engine/cases/{st.case_id}/core/deposits").json()
    assert [l["loan_id"] for l in loans["loans"]] == [l.loan_id for l in full.loans]
    assert loans["citations"] == [l.loan_id for l in full.loans]
    assert [d["deposit_id"] for d in deps["deposits"]] == [d.deposit_id for d in full.deposits]
    assert deps["citations"] == [d.deposit_id for d in full.deposits]
    for d in deps["deposits"]:
        assert re.search(r"\d{5,}", d["account_id"]) is None, "deposit account masked"
    assert not NO_DECISION_KEYS & (set(loans) | set(deps))


@pytest.mark.parametrize("what", ROUTES)
def test_every_call_is_logged_on_the_case_with_the_officer_who_asked(signed_in, what):
    st = _open("C07")
    before = len(_lookup_events(st.case_id))
    assert signed_in.get(f"/v2/engine/cases/{st.case_id}/core/{what}").status_code == 200
    evs = _lookup_events(st.case_id)
    assert len(evs) == before + 1
    ev = evs[-1]
    assert ev.payload["requested_by"] == OFFICER_USER
    assert ev.payload["query"]["borrower_id"] == st.borrower_id
    assert ev.payload["data_source"]


def test_a_case_with_no_borrower_record_says_no_record_found(signed_in):
    st = _open("C11")
    assert st.borrower_id is None
    for what in ROUTES:
        body = signed_in.get(f"/v2/engine/cases/{st.case_id}/core/{what}").json()
        assert body["found"] is False and body["note"] == "no record found" and body["citations"] == []
        assert body.get("record") is None and not body.get("loans") and not body.get("deposits")


def test_an_unknown_case_is_a_404(signed_in):
    assert signed_in.get("/v2/engine/cases/C99-nope/core/customer").status_code == 404


def test_the_reads_change_nothing_else(signed_in):
    st = _open("C07")
    before = app._engine()[0].get(st.case_id)
    for what in ROUTES:
        signed_in.get(f"/v2/engine/cases/{st.case_id}/core/{what}")
    after = app._engine()[0].get(st.case_id)
    assert (after.status, after.officer_decision, len(after.visits)) == (before.status, before.officer_decision, len(before.visits))


@pytest.mark.parametrize("what", ROUTES)
def test_the_gate_itself_marks_the_routes_officer_only(what):
    """Refused by the sign-in gate (ADR 0003), not only by the route's own check."""
    import gate
    assert gate.needs_officer("GET", f"/v2/engine/cases/C07-x/core/{what}")
    assert not gate.needs_officer("GET", "/v2/engine/cases/C07-x/core/anything-else")
