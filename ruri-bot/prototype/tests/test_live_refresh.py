"""Eval case 30: the officer screen refreshes on its own, a refresh never writes, and no decision is
recorded on a stale Loan file (plan 2026-12-02-demo-hardening, D4, D5, D7).

officer_viewed gates the officer decision, so the reads the officer screen polls must stay writeless,
and the page must never log a view or re-render the open Case without a person's click.
"""
import pytest

from conftest import OFFICER_USER, officer_env, sign_in_officer


@pytest.fixture
def gated(monkeypatch, tmp_path):
    monkeypatch.setenv("DEMO_OFFLINE", "1")
    officer_env(monkeypatch, tmp_path)


def _open(client, sample="C10"):
    r = client.post("/v2/engine/cases", json={"sample_case": sample})
    assert r.status_code == 201, r.text[:300]
    return r.json()["engine_case_id"]


def _events(client, cid):
    r = client.get(f"/v2/engine/cases/{cid}/events")
    assert r.status_code == 200, r.text
    return r.json()


def test_the_reads_the_officer_screen_polls_write_nothing(gated, client):
    sign_in_officer(client)
    cid = _open(client)
    before = _events(client, cid)["total"]
    for _ in range(5):
        assert client.get(f"/v2/engine/cases/{cid}").status_code == 200
        assert client.get("/v2/engine/cases").status_code == 200
    after = _events(client, cid)
    assert after["total"] == before
    assert not [e for e in after["events"] if e["kind"] == "officer_viewed"]


def test_a_decision_on_a_stale_loan_file_is_refused_and_writes_nothing(gated, client):
    # No other test covers this 409 over HTTP; the officer screen maps it to "This Loan file changed".
    sign_in_officer(client)
    cid = _open(client)
    v = client.post(f"/v2/engine/cases/{cid}/officer-view", json={"officer": OFFICER_USER})
    assert v.status_code == 200, v.text
    old_sha = v.json()["rounds"][-1]["loan_file_sha256"]
    visit = client.post(f"/v2/engine/cases/{cid}/documents", data={"use_samples": "1"})  # the sample return visit
    assert visit.status_code == 200, visit.text
    assert visit.json()["rounds"][-1]["loan_file_sha256"] != old_sha
    r = client.post(f"/v2/engine/cases/{cid}/officer-decision", json={
        "officer": OFFICER_USER, "decision": "declined", "loan_file_sha256": old_sha,
        "reason": "test", "items": [], "underwriting_reviewed": True})
    assert r.status_code == 409, r.text
    assert "loan file changed" in r.json()["detail"].lower()  # officer.html matches this text
    assert not [e for e in _events(client, cid)["events"] if e["kind"] == "officer_decision"]


def _page(client):
    r = client.get("/")
    assert r.status_code == 200
    return r.text


@pytest.mark.parametrize("marker", ["watch(", "New activity on this Case", "A newer Loan file arrived", "ask("])
def test_officer_page_has_the_refresh_and_guard(gated, client, marker):
    sign_in_officer(client)
    assert marker in _page(client)


def test_officer_page_uses_no_native_confirm(gated, client):
    sign_in_officer(client)
    assert "confirm(" not in _page(client)


def test_the_open_case_poll_never_logs_a_view_or_re_renders(gated, client):
    sign_in_officer(client)
    page = _page(client)
    start, end = page.index("// poll: open Case"), page.index("// end poll")
    poll = page[start:end]
    assert "logOfficerView" not in poll
    assert "onClick: () => show(pending)" in poll  # the one show(): a person's click on Show it
    assert "show(" not in poll.replace("onClick: () => show(pending)", "")
    assert "method: 'POST'" not in poll and 'method: "POST"' not in poll
