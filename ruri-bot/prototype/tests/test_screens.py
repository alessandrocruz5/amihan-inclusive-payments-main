"""The two screens (ticket 05): the Loan officer's screen and the simulated Borrower view.

Tested through the HTTP API: which page each route serves, that both sit behind the password
gate, and that the Borrower view never carries officer-only controls.
"""
import pytest

from conftest import officer_env, sign_in_officer

SIGN_IN_ON_401 = "location.assign('/login')"


@pytest.fixture
def gated(monkeypatch, tmp_path):
    monkeypatch.setenv("DEMO_OFFLINE", "1")
    officer_env(monkeypatch, tmp_path)


def test_borrower_view_is_its_own_labelled_page(client):
    r = client.get("/borrower")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert "Borrower view (simulated)" in r.text
    for marker in ('id="chat"', 'id="replyBox"', 'id="simulate"', 'id="visitFiles"', "/replies", "/documents"):
        assert marker in r.text, marker
    assert 'href="/"' in r.text  # back to the officer screen
    assert SIGN_IN_ON_401 in r.text


@pytest.mark.parametrize("officer_only", [
    "/officer-decision", "/officer-view", "/policy-search", 'name="act"', "Approve", "Decline",
    "Record decision", "flags", "Flags for officer", "reason", "Case timeline", "/events", "/v2/metrics",
])
def test_borrower_view_has_no_officer_only_content(client, officer_only):
    page = client.get("/borrower").text + client.get("/static/ruri.js").text
    assert officer_only.lower() not in page.lower()


def test_officer_screen_holds_queue_review_timeline_decision_and_metrics(gated, client):
    sign_in_officer(client)
    r = client.get("/")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    for marker in ('id="queue"', 'id="sessions"', 'id="lf"', 'id="actCard"', "/officer-decision", 'id="polCard"',
                   'id="view-audit"', "Case timeline", 'id="view-metrics"', 'id="view-v1"', 'id="loopCard"',
                   'id="lang"', "/borrower?case=", "Borrower view (simulated)"):
        assert marker in r.text, marker
    assert SIGN_IN_ON_401 in r.text


@pytest.mark.parametrize("path", ["/", "/static/officer.html"])
def test_officer_screen_needs_an_officer_sign_in(gated, client, path):
    r = client.get(path, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login"


@pytest.mark.parametrize("path", ["/borrower", "/borrower?case=C12-abc"])
def test_borrower_view_needs_no_sign_in(gated, client, path):
    r = client.get(path, follow_redirects=False)
    assert r.status_code == 200 and "Borrower view (simulated)" in r.text


@pytest.mark.parametrize("path", ["/", "/borrower"])
def test_both_screens_served_after_sign_in_with_security_headers(gated, client, path):
    sign_in_officer(client)
    r = client.get(path, follow_redirects=False)
    assert r.status_code == 200 and "<html" in r.text
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]


@pytest.mark.parametrize("path, box", [("/", 'id="v1Ack"'), ("/borrower", 'id="visitAck"')])
def test_both_upload_places_show_the_data_notice_and_the_acknowledgement(gated, client, path, box):
    sign_in_officer(client)
    page = client.get(path).text
    assert "Anthropic's Claude API" in page and "does not store them" in page
    assert box in page and 'type="checkbox"' in page
    assert "synthetic test documents only" in page


def test_shared_script_explains_413_429_503_even_without_json(client):
    js = client.get("/static/ruri.js").text
    for code in ("413", "429", "503"):
        assert code + ":" in js
    assert "synthetic_ack" in js
