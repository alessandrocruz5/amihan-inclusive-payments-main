"""Password gate (ADR 0002), tested through the HTTP API."""
import time

import pytest

PW = "correct horse battery staple"


@pytest.fixture
def gated(monkeypatch):
    monkeypatch.setenv("DEMO_PASSWORD", PW)
    monkeypatch.setenv("DEMO_OFFLINE", "1")


def test_api_route_without_session_is_401(gated, client):
    r = client.get("/v2/cases")
    assert r.status_code == 401
    assert "sign in" in r.json()["detail"].lower()


@pytest.mark.parametrize("path,headers", [
    ("/", {}),
    ("/static/index.html", {"accept": "text/html,application/xhtml+xml"}),
])
def test_page_without_session_redirects_to_sign_in(gated, client, path, headers):
    r = client.get(path, headers=headers, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login"


def test_sign_in_page_and_health_check_are_open(gated, client):
    r = client.get("/login")
    assert r.status_code == 200 and 'name="password"' in r.text
    assert r.headers["x-frame-options"] == "DENY"
    assert client.get("/healthz").json() == {"ok": True}


def sign_in(client, pw=PW):
    return client.post("/login", data={"password": pw}, follow_redirects=False)


def test_correct_password_sets_working_day_session_cookie(gated, client):
    r = sign_in(client)
    assert r.status_code == 303 and r.headers["location"] == "/"
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie
    assert "max-age=36000" in cookie  # 10 hours: one working day
    assert client.get("/v2/cases").status_code == 200


def test_wrong_password_is_refused_with_clear_message(gated, client):
    r = sign_in(client, "guess")
    assert r.status_code == 401
    assert "set-cookie" not in r.headers
    assert "password is not right" in r.text
    assert client.get("/v2/cases").status_code == 401


def test_refusal_does_not_reveal_whether_secret_is_set(monkeypatch, client):
    monkeypatch.setenv("DEMO_PASSWORD", PW)
    with_secret = sign_in(client, "guess")
    monkeypatch.delenv("DEMO_PASSWORD")
    monkeypatch.setenv("VERCEL_ENV", "production")
    without_secret = sign_in(client, "guess")
    assert (with_secret.status_code, with_secret.text) == (without_secret.status_code, without_secret.text)


def test_rotating_the_secret_invalidates_existing_sessions(gated, client, monkeypatch):
    sign_in(client)
    assert client.get("/v2/cases").status_code == 200
    monkeypatch.setenv("DEMO_PASSWORD", "a brand new password")
    assert client.get("/v2/cases").status_code == 401


def test_session_expires_after_a_working_day(gated, client, monkeypatch):
    sign_in(client)
    real = time.time()
    monkeypatch.setattr(time, "time", lambda: real + 10 * 3600 + 1)
    assert client.get("/v2/cases").status_code == 401


@pytest.mark.parametrize("value", ["", "garbage", "9999999999.deadbeef", "abc.def"])
def test_forged_cookie_is_rejected(gated, client, value):
    client.cookies.set("ruri_session", value)
    assert client.get("/v2/cases").status_code == 401


def test_locally_without_password_the_gate_is_off(offline, client):
    assert client.get("/", follow_redirects=False).status_code == 200
    assert client.get("/v2/cases").status_code == 200
    assert client.get("/status").status_code == 200


def test_cookie_is_secure_on_vercel(gated, client, monkeypatch):
    monkeypatch.setenv("VERCEL_ENV", "preview")
    assert "secure" in sign_in(client).headers["set-cookie"].lower()


def test_on_vercel_missing_password_fails_closed(monkeypatch, client):
    monkeypatch.setenv("VERCEL_ENV", "production")
    monkeypatch.setenv("DEMO_OFFLINE", "1")
    assert sign_in(client, "").status_code == 401
    assert client.get("/v2/cases").status_code == 401
    assert client.get("/healthz").status_code == 200
