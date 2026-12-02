"""Eval case 28: a signed-in officer changes their own password on the officer screen (ADR 0003).

POST /v2/officer/password needs a signed-in officer and their current password. The new password
follows the account rule (12+ characters) and must differ from the current one. Only the signed-in
officer's own account changes. Passwords never appear in a response or the log. GET /v2/officer/me
shows who is signed in. Both routes are officer-only in the gate.
"""
import logging

import pytest

import gate
import officers
from conftest import OFFICER_PW, OFFICER_USER, officer_env, sign_in_officer

NEW_PW = "a-brand-new-passphrase-42"


@pytest.fixture
def signed_in(monkeypatch, tmp_path, client):
    officer_env(monkeypatch, tmp_path)
    officers.from_env().add("other.officer", officers.hash_password("other-officer-password"))
    assert sign_in_officer(client).status_code == 303
    return client


def _change(client, current, new):
    return client.post("/v2/officer/password", json={"current_password": current, "new_password": new})


def test_the_routes_are_officer_only(client, monkeypatch, tmp_path):
    officer_env(monkeypatch, tmp_path)
    assert gate.needs_officer("POST", "/v2/officer/password")
    assert gate.needs_officer("GET", "/v2/officer/me")
    assert _change(client, OFFICER_PW, NEW_PW).status_code == 401
    assert client.get("/v2/officer/me").status_code == 401


def test_me_shows_who_is_signed_in(signed_in):
    r = signed_in.get("/v2/officer/me")
    assert r.status_code == 200 and r.json() == {"username": OFFICER_USER}


def test_a_signed_in_officer_changes_their_password(signed_in, client):
    r = _change(signed_in, OFFICER_PW, NEW_PW)
    assert r.status_code == 200 and r.json() == {"changed": True}
    client.post("/logout")
    assert sign_in_officer(client, OFFICER_USER, OFFICER_PW).status_code == 401, "the old password stops working"
    assert sign_in_officer(client, OFFICER_USER, NEW_PW).status_code == 303, "the new one works"


def test_a_wrong_current_password_changes_nothing(signed_in, client):
    r = _change(signed_in, "not-my-current-password", NEW_PW)
    assert r.status_code == 400 and "current password" in r.json()["detail"]
    client.post("/logout")
    assert sign_in_officer(client, OFFICER_USER, OFFICER_PW).status_code == 303


@pytest.mark.parametrize("new", ["short", "x" * 11, OFFICER_PW])
def test_a_weak_or_unchanged_new_password_is_refused(signed_in, new):
    r = _change(signed_in, OFFICER_PW, new)
    assert r.status_code == 400


def test_only_the_signed_in_officers_own_account_changes(signed_in, client):
    """There is no username in the request: another officer's password cannot be changed."""
    r = signed_in.post("/v2/officer/password",
                       json={"username": "other.officer", "current_password": OFFICER_PW, "new_password": NEW_PW})
    assert r.status_code == 422, "unknown fields are refused"
    _change(signed_in, OFFICER_PW, NEW_PW)
    client.post("/logout")
    assert sign_in_officer(client, "other.officer", "other-officer-password").status_code == 303


def test_passwords_never_appear_in_responses_or_logs(signed_in, caplog):
    with caplog.at_level(logging.DEBUG):
        bad = _change(signed_in, "not-my-current-password", NEW_PW)
        good = _change(signed_in, OFFICER_PW, NEW_PW)
    for text in (bad.text, good.text, caplog.text):
        assert OFFICER_PW not in text and NEW_PW not in text and "not-my-current-password" not in text
    assert any("changed their password" in r.getMessage() and OFFICER_USER in r.getMessage() for r in caplog.records)


def test_the_officer_screen_has_the_form(signed_in):
    page = signed_in.get("/").text
    for marker in ('id="accountBtn"', 'id="pwForm"', 'id="pwCurrent"', 'id="pwNew"', 'id="pwConfirm"',
                   'autocomplete="current-password"', 'autocomplete="new-password"'):
        assert marker in page, marker
