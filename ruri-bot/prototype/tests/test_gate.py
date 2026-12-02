"""Loan officer sign-in (ADR 0003), tested through the HTTP API.

Officer screens and officer-only routes need a signed-in officer account. The simulated Borrower
view and the borrower's own routes stay open. DEMO_PASSWORD no longer gates anything.
"""
import time

import pytest

from conftest import OFFICER_PW, OFFICER_USER, officer_env, sign_in_officer


@pytest.fixture
def officer(monkeypatch, tmp_path):
    monkeypatch.setenv("DEMO_OFFLINE", "1")
    officer_env(monkeypatch, tmp_path)


def test_officer_api_route_without_session_is_401(officer, client):
    r = client.get("/v2/engine/cases")
    assert r.status_code == 401
    assert "loan officer" in r.json()["detail"].lower()


@pytest.mark.parametrize("path,headers", [
    ("/", {}),
    ("/static/officer.html", {"accept": "text/html,application/xhtml+xml"}),
])
def test_officer_page_without_session_redirects_to_sign_in(officer, client, path, headers):
    r = client.get(path, headers=headers, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login"


@pytest.mark.parametrize("method,path", [
    ("GET", "/v2/queue"),
    ("GET", "/v2/chaser-list"),
    ("GET", "/v2/engine/cases/C07-x/core/customer"),
    ("GET", "/v2/engine/cases/C07-x/core/loans"),
    ("GET", "/v2/engine/cases/C07-x/core/deposits"),
    ("GET", "/v2/metrics"),
    ("GET", "/v2/policy/search?q=x"),
    ("POST", "/v2/engine/cases/C01-x/officer-decision"),
    ("POST", "/v2/engine/cases/C01-x/officer-view"),
    ("GET", "/v2/engine/cases/C01-x/events"),
])
def test_officer_only_routes_need_a_session(officer, client, method, path):
    r = client.request(method, path)
    assert r.status_code == 401, path


def test_borrower_view_and_borrower_routes_stay_open(officer, client):
    assert client.get("/borrower").status_code == 200
    assert client.get("/static/borrower.html").status_code == 200
    assert client.get("/static/ruri.js").status_code == 200
    assert client.get("/static/ruri.css").status_code == 200
    assert client.get("/v2/cases").status_code == 200
    # a borrower's reply to an unknown Case is answered by the route itself, not refused as signed out
    assert client.post("/v2/engine/cases/C01-x/replies", json={"text": "hi"}).status_code != 401


def test_every_stylesheet_and_font_the_borrower_view_loads_is_open(officer, client):
    """A signed-out borrower gets the whole Higala look: no file the page links to is refused."""
    import re
    page = client.get("/borrower").text
    sheets = re.findall(r'href="(/static/[^"]+\.css)"', page)
    links = list(sheets)
    for url in sheets:  # and every font each linked stylesheet loads
        css = client.get(url)
        assert css.status_code == 200, url
        links += re.findall(r'url\("(/static/[^"]+)"\)', css.text)
    assert {"/static/higala-base.css", "/static/higala.css"} <= set(links) and any(u.endswith(".woff2") for u in links)
    for url in links:
        assert client.get(url).status_code == 200, url
    assert client.get("/static/officer.html", follow_redirects=False).status_code != 200  # still officer-only


def test_sign_in_page_and_health_check_are_open(officer, client):
    r = client.get("/login")
    assert r.status_code == 200 and 'name="password"' in r.text and 'name="username"' in r.text
    assert r.headers["x-frame-options"] == "DENY"
    assert client.get("/healthz").json() == {"ok": True}


def test_correct_credentials_set_a_working_day_session(officer, client):
    r = sign_in_officer(client)
    assert r.status_code == 303 and r.headers["location"] == "/"
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie
    assert "max-age=36000" in cookie  # 10 hours
    assert client.get("/v2/engine/cases").status_code == 200
    assert client.get("/", follow_redirects=False).status_code == 200


def test_username_is_not_case_sensitive(officer, client):
    assert sign_in_officer(client, username="  Test.Officer ").status_code == 303


def test_wrong_password_is_refused_with_clear_message(officer, client):
    r = sign_in_officer(client, password="guess")
    assert r.status_code == 401
    assert "set-cookie" not in r.headers
    assert "username or password is not right" in r.text
    assert client.get("/v2/engine/cases").status_code == 401


def test_unknown_user_gets_the_same_refusal(officer, client):
    wrong_pw = sign_in_officer(client, password="guess")
    no_user = sign_in_officer(client, username="nobody.here", password="guess")
    assert (wrong_pw.status_code, wrong_pw.text) == (no_user.status_code, no_user.text)


def test_demo_password_no_longer_opens_officer_routes(officer, client, monkeypatch):
    monkeypatch.setenv("DEMO_PASSWORD", "the old shared password")
    assert client.get("/v2/engine/cases").status_code == 401
    assert sign_in_officer(client, password="the old shared password").status_code == 401


def test_disabled_officer_cannot_sign_in(officer, client, tmp_path):
    import officers
    officers.FileOfficerStore(tmp_path / "officers.json").set_disabled(OFFICER_USER, True)
    r = sign_in_officer(client)
    assert r.status_code == 401 and "set-cookie" not in r.headers


def test_disabling_an_officer_ends_their_open_session(officer, client, tmp_path):
    import officers
    sign_in_officer(client)
    assert client.get("/v2/engine/cases").status_code == 200
    officers.FileOfficerStore(tmp_path / "officers.json").set_disabled(OFFICER_USER, True)
    assert client.get("/v2/engine/cases").status_code == 401


def test_logout_clears_the_session(officer, client):
    sign_in_officer(client)
    r = client.post("/logout", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login"
    assert client.get("/v2/engine/cases").status_code == 401


def test_rotating_the_session_secret_signs_everyone_out(officer, client, monkeypatch):
    sign_in_officer(client)
    assert client.get("/v2/engine/cases").status_code == 200
    monkeypatch.setenv("SESSION_SECRET", "a brand new secret value that is long enough")
    assert client.get("/v2/engine/cases").status_code == 401


def test_session_expires_after_a_working_day(officer, client, monkeypatch):
    sign_in_officer(client)
    real = time.time()
    monkeypatch.setattr(time, "time", lambda: real + 10 * 3600 + 1)
    assert client.get("/v2/engine/cases").status_code == 401


@pytest.mark.parametrize("value", ["", "garbage", "abc.def", "x.", ".x", "eyJ1IjoieCJ9.deadbeef"])
def test_forged_cookie_is_rejected(officer, client, value):
    client.cookies.set("ruri_officer", value)
    assert client.get("/v2/engine/cases").status_code == 401


def test_a_session_for_one_officer_cannot_be_reused_as_another(officer, client, tmp_path, monkeypatch):
    import gate
    import officers
    officers.FileOfficerStore(tmp_path / "officers.json").add("other.officer", officers.hash_password("another long password"))
    token = gate.make_token("other.officer")
    client.cookies.set("ruri_officer", token)
    assert client.get("/v2/engine/cases").status_code == 200  # a real, active officer
    token_for_gone = gate.make_token("removed.officer")
    client.cookies.set("ruri_officer", token_for_gone)
    assert client.get("/v2/engine/cases").status_code == 401  # no such account


def test_cookie_is_secure_over_https(officer, monkeypatch):
    from fastapi.testclient import TestClient
    import app
    with TestClient(app.app, base_url="https://testserver") as c:
        assert "secure" in sign_in_officer(c).headers["set-cookie"].lower()


def test_on_vercel_without_a_session_secret_officers_fail_closed(officer, client, monkeypatch, tmp_path):
    monkeypatch.setenv("VERCEL_ENV", "production")
    monkeypatch.delenv("SESSION_SECRET")
    r = sign_in_officer(client)
    assert r.status_code == 503 and "set-cookie" not in r.headers
    assert client.get("/v2/engine/cases").status_code == 401
    assert client.get("/healthz").status_code == 200


def test_on_vercel_without_a_database_there_is_no_account_store(officer, client, monkeypatch):
    monkeypatch.setenv("VERCEL_ENV", "production")
    r = sign_in_officer(client)
    assert r.status_code == 503
    assert client.get("/v2/engine/cases").status_code == 401


def test_passwords_are_stored_only_as_hashes(tmp_path):
    import officers
    store = officers.FileOfficerStore(tmp_path / "officers.json")
    store.add("new.officer", officers.hash_password("a long enough password"))
    raw = (tmp_path / "officers.json").read_text()
    assert "a long enough password" not in raw and "scrypt$" in raw
    assert officers.verify_password("a long enough password", store.get("new.officer").password_hash)
    assert not officers.verify_password("a long enough passwor", store.get("new.officer").password_hash)
    assert not officers.verify_password("anything", None)
