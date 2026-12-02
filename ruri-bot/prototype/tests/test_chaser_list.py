"""Eval case 16: the officer's chaser list shows silent borrowers only (CLAUDE.md Hard rules 1, 2, 5).

The list is read from each Case timeline. A Case appears only when no officer has decided it, something
is still outstanding, and its borrower has been silent for `silent_days` or more. Rows hold facts only,
and nothing is sent or written. The route is officer-only (ADR 0003).

Synthetic data only.
"""
from datetime import datetime, timedelta

import pytest

import app
from conftest import officer_env, sign_in_officer

FACT_KEYS = {"case_id", "applicant", "days_silent", "last_borrower_event", "open_items", "more_info_requested", "follow_up"}


@pytest.fixture
def officer(monkeypatch, tmp_path):
    monkeypatch.setenv("DEMO_OFFLINE", "1")
    officer_env(monkeypatch, tmp_path)


@pytest.fixture
def store(monkeypatch, tmp_path):
    monkeypatch.setenv("CASE_STORE_DIR", str(tmp_path))
    monkeypatch.delattr(app._engine, "inst", raising=False)
    yield
    monkeypatch.delattr(app._engine, "inst", raising=False)


@pytest.fixture
def eng(store):
    return app._engine()[0]


def _case_with_open_items(eng):
    """Returns (a Case with something still outstanding, a Case with nothing outstanding). The
    synthetic files C07-C18 are incomplete; C01 is complete."""
    with_items = None
    for n in range(7, 19):
        st = eng.open_case(f"C{n:02d}")
        if eng.outstanding(st)[0]:
            with_items = st
            break
    assert with_items is not None, "no synthetic Case has open items"
    complete = eng.open_case("C01")
    assert not eng.outstanding(complete)[0], "C01 is expected to be complete"
    return with_items, complete


def _last_borrower_time(eng, case_id):
    evs = [e for e in eng.events(case_id) if e.actor == "borrower"]
    return datetime.fromisoformat(evs[-1].at)


def test_a_silent_case_with_open_items_is_listed_with_its_facts(eng):
    st, _ = _case_with_open_items(eng)
    last = _last_borrower_time(eng, st.case_id)
    rows = eng.chaser_list(last + timedelta(days=5), silent_days=3)
    row = next(r for r in rows if r["case_id"] == st.case_id)
    assert set(row) == FACT_KEYS
    assert row["days_silent"] == 5
    assert row["more_info_requested"] is False
    items, _ = eng.outstanding(st)
    assert [i["item"] for i in row["open_items"]] == [i.key for i in items]
    for listed, item in zip(row["open_items"], items):
        assert listed["clauses"] == list(item.clauses), "every open item carries the clause it cites"


def test_recent_borrower_activity_is_not_listed(eng):
    st, _ = _case_with_open_items(eng)
    last = _last_borrower_time(eng, st.case_id)
    rows = eng.chaser_list(last + timedelta(days=1), silent_days=3)
    assert st.case_id not in {r["case_id"] for r in rows}


def test_a_case_with_a_recorded_decision_is_not_listed(eng):
    st, _ = _case_with_open_items(eng)
    decided = st.model_copy(update={"officer_decision": "approved"})
    eng.get = lambda cid: decided if cid == st.case_id else type(eng).get(eng, cid)
    last = _last_borrower_time(eng, st.case_id)
    rows = eng.chaser_list(last + timedelta(days=5), silent_days=3)
    assert st.case_id not in {r["case_id"] for r in rows}


def test_a_case_with_nothing_open_is_not_listed(eng):
    _, complete = _case_with_open_items(eng)
    last = _last_borrower_time(eng, complete.case_id)
    rows = eng.chaser_list(last + timedelta(days=30), silent_days=3)
    assert complete.case_id not in {r["case_id"] for r in rows}


def test_rows_are_facts_in_case_order_with_no_ranking(eng):
    st, _ = _case_with_open_items(eng)
    last = _last_borrower_time(eng, st.case_id)
    rows = eng.chaser_list(last + timedelta(days=5), silent_days=0)
    ids = [r["case_id"] for r in rows]
    assert ids == sorted(ids)
    for r in rows:
        assert not {"score", "rank", "priority", "recommendation"} & set(r)


def test_the_list_writes_nothing_to_any_timeline(eng):
    st, _ = _case_with_open_items(eng)
    before = len(eng.events(st.case_id))
    eng.chaser_list(_last_borrower_time(eng, st.case_id) + timedelta(days=5), silent_days=3)
    assert len(eng.events(st.case_id)) == before


def test_anonymous_visitors_are_refused_and_officers_see_the_list(officer, client):
    refused = client.get("/v2/chaser-list")
    assert refused.status_code == 401
    assert sign_in_officer(client).status_code == 303
    ok = client.get("/v2/chaser-list?silent_days=3")
    assert ok.status_code == 200
    body = ok.json()
    assert body["silent_days"] == 3 and isinstance(body["cases"], list)


def test_a_case_whose_opening_failed_is_skipped_not_a_500(eng):
    """A Case whose opening failed part way has its opening event but no visit yet. The list must
    skip it and keep answering, not crash the officer screen (eval case 22)."""
    st, _ = _case_with_open_items(eng)
    no_visits = st.model_copy(update={"visits": ()})
    eng.get = lambda cid: no_visits if cid == st.case_id else type(eng).get(eng, cid)
    rows = eng.chaser_list(_last_borrower_time(eng, st.case_id) + timedelta(days=5), silent_days=0)
    assert st.case_id not in {r["case_id"] for r in rows}
