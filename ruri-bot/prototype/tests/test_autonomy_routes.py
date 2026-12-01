"""Supervised autonomy over HTTP (ADR 0004, proposed): only a signed-in officer sends, cancels or
reviews a follow-up or changes the mode, and the officer named is the signed-in account."""
from datetime import datetime

import pytest

import app
from lookup import PH_TZ
from conftest import OFFICER_USER, officer_env, sign_in_officer


@pytest.fixture
def server(client, monkeypatch, tmp_path):
    monkeypatch.setenv("DEMO_OFFLINE", "1")
    monkeypatch.setenv("CASE_STORE_DIR", str(tmp_path))
    officer_env(monkeypatch, tmp_path)
    monkeypatch.delattr(app._engine, "inst", raising=False)
    app._engine()[0].clock = lambda: datetime(2026, 12, 2, 10, 0, tzinfo=PH_TZ)  # inside sending hours
    yield client
    monkeypatch.delattr(app._engine, "inst", raising=False)


def _open(client, sample="C07"):
    r = client.post("/v2/engine/cases", json={"sample_case": sample})
    assert r.status_code == 201, r.text
    return r.json()


@pytest.mark.parametrize("method, path", [
    ("GET", "/v2/autonomy"), ("POST", "/v2/autonomy"),
    ("POST", "/v2/engine/cases/C07-x/messages/M1/send"), ("POST", "/v2/engine/cases/C07-x/messages/M1/cancel"),
    ("POST", "/v2/engine/cases/C07-x/messages/M1/review"),
])
def test_signed_out_gets_401(server, method, path):
    assert server.request(method, path, json={}).status_code == 401


def test_an_officer_sends_a_held_follow_up_in_their_own_name(server):
    j = _open(server)
    m = j["outbox"][0]
    assert m["status"] == "held" and "manual_mode" in m["reasons"]
    sign_in_officer(server)
    r = server.post(f"/v2/engine/cases/{j['engine_case_id']}/messages/{m['message_id']}/send")
    assert r.status_code == 200, r.text
    assert r.json()["outbox"][0]["sent_by"] == OFFICER_USER


def test_switching_to_supervised_is_logged_with_the_signed_in_officer(server):
    sign_in_officer(server)
    r = server.post("/v2/autonomy", json={"mode": "supervised", "why": "pilot week 1"})
    assert r.status_code == 200, r.text
    a = r.json()
    assert a["mode"] == "supervised" and a["settings"][0]["officer"] == OFFICER_USER
    j = _open(server)
    assert j["outbox"][0]["status"] == "sent" and j["outbox"][0]["sent_by"] == "dispatcher"
    a = server.get("/v2/autonomy").json()
    assert a["counts"]["sent_on_its_own"] == 1 and a["counts"]["in_sample"] == 1  # at least one a day is checked
    r = server.post(f"/v2/engine/cases/{j['engine_case_id']}/messages/{j['outbox'][0]['message_id']}/review",
                    json={"verdict": "wrong"})
    assert r.status_code == 200
    assert server.get("/v2/autonomy").json()["mode"] == "manual"


def test_a_bad_mode_or_unknown_case_is_refused(server):
    sign_in_officer(server)
    assert server.post("/v2/autonomy", json={"mode": "auto"}).status_code == 422
    assert server.post("/v2/autonomy", json={"mode": "manual", "scope": "C99-nope"}).status_code == 404


def test_the_borrower_view_shows_no_outbox_controls(server):
    page = server.get("/borrower").text.lower()
    for word in ("/messages/", "/v2/autonomy", "supervised"):
        assert word not in page


def test_the_officer_screen_has_the_agent_activity_panel(server):
    sign_in_officer(server)
    page = server.get("/").text
    for marker in ('data-view="agent"', 'id="view-agent"', "/v2/autonomy", 'id="agentSample"'):
        assert marker in page, marker
