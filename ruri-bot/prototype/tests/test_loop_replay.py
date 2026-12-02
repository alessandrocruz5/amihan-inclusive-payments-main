"""Eval case 31: the loop replay invents nothing, and the Borrower view stays free of officer words
(plan 2026-12-02-demo-hardening, D6).

The replay reads the officer-only Case events and steps through the latest loop iteration. Every badge must
map to a real actor, the demo's readings must be recorded (offline) ones, and a replay must write nothing.
"""
import re

import pytest

from conftest import officer_env, sign_in_officer

# The actors the page maps to a badge; the rest of case_engine.Actor ("system", "dispatcher") fall back to
# the "Recorded event" badge.
MAPPED_ACTORS = {"planner", "lookup", "process", "solution", "borrower", "officer"}
FALLBACK_ACTORS = {"system", "dispatcher"}
BADGES = [
    "Plan (code)", "Look up by ID (code)", "Policy search (code)", "Read by Claude", "Recorded reading",
    "Check (code)", "Check (code): gap list", "Check (code): flag for the officer", "Ask the borrower",
    "Next step (code)", "Person", "Recorded event",
]
OFFICER_WORDS = ["Replay of the recorded", "Recorded reading", "Read by Claude"]


@pytest.fixture
def gated(monkeypatch, tmp_path):
    monkeypatch.setenv("DEMO_OFFLINE", "1")
    officer_env(monkeypatch, tmp_path)


def _open(client, sample):
    r = client.post("/v2/engine/cases", json={"sample_case": sample})
    assert r.status_code == 201, r.text[:300]
    return r.json()["engine_case_id"]


def _events(client, cid):
    r = client.get(f"/v2/engine/cases/{cid}/events")
    assert r.status_code == 200, r.text
    return r.json()


def _page(client):
    r = client.get("/")
    assert r.status_code == 200
    return r.text


def test_officer_page_has_the_replay_heading_and_reduced_motion(gated, client):
    sign_in_officer(client)
    page = _page(client)
    assert "Replay of the recorded Case timeline" in page
    assert "Replay the loop" in page
    assert "prefers-reduced-motion" in page
    assert "Code checks; readings are inputs; a person decides." in page
    assert "The officer decides on the Loan file below." in page


@pytest.mark.parametrize("badge", BADGES)
def test_officer_page_has_every_badge(gated, client, badge):
    sign_in_officer(client)
    assert badge in _page(client)


@pytest.mark.parametrize("actor", sorted(MAPPED_ACTORS))
def test_officer_page_maps_every_actor(gated, client, actor):
    sign_in_officer(client)
    assert f"'{actor}'" in _page(client)


def test_the_borrower_view_stays_clean(gated, client):
    # The replay and its reader words are for officers only; the shared ruri.js must not carry them either.
    borrower = client.get("/borrower")
    assert borrower.status_code == 200
    shared = client.get("/static/ruri.js")
    assert shared.status_code == 200
    for words in OFFICER_WORDS:
        assert words not in borrower.text
        assert words not in shared.text


def test_the_replay_code_only_reads(gated, client):
    sign_in_officer(client)
    page = _page(client)
    code = page[page.index("// ---------- loop replay"):page.index("$('replayBtn').onclick")]
    assert "method: 'POST'" not in code and 'method: "POST"' not in code
    assert "logOfficerView" not in code
    assert not re.search(r"\bshow\(", code)
    assert "setTimeout" in code and "clearTimeout" in code  # a timer, cleared when the panel closes


def test_the_badges_match_the_c21_timeline(gated, client):
    sign_in_officer(client)
    events = _events(client, _open(client, "C21"))["events"]
    assert events
    for e in events:
        assert e["actor"] in MAPPED_ACTORS | FALLBACK_ACTORS, f"unmapped actor {e['actor']!r} (seq {e['seq']})"
    assert [e for e in events if e["kind"] == "flag"], "C21 must carry its instruction flag"
    extractions = [e for e in events if e["kind"] == "extraction"]
    assert extractions
    for e in extractions:
        # the demo's readings are recorded ones: the page shows "Recorded reading", never "Read by Claude"
        assert not re.search(r"\[live", e["source"]), e["source"]
    plans = [e for e in events if e["kind"] == "plan"]
    outcomes = [e for e in events if e["kind"] == "plan_outcome"]
    assert plans and outcomes, "the replay needs a plan and its outcome"
    assert plans[-1]["seq"] < outcomes[-1]["seq"]
    assert outcomes[-1]["payload"].get("next"), "the Next step badge reads payload.next"


def test_the_c21_flag_event_carries_no_document_text(gated, client):
    # The replay shows that the instruction was flagged, not what it said (Hard rule 4).
    sign_in_officer(client)
    events = _events(client, _open(client, "C21"))["events"]
    flag = next(e for e in events if e["kind"] == "flag" and e["payload"].get("check") == "document_instructions")
    assert flag["payload"]["outcome"] == "needs_officer_verification"
    assert flag["payload"]["subject"].endswith(".png")


def test_a_replay_reads_only(gated, client):
    sign_in_officer(client)
    cid = _open(client, "C21")
    before = _events(client, cid)["total"]
    _events(client, cid)
    after = _events(client, cid)
    assert after["total"] == before
    assert not [e for e in after["events"] if e["kind"] == "officer_viewed"]
