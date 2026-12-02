"""Eval case 15: a retried application never opens a second Case (CLAUDE.md "No duplicates").

The client sends a retry key with each submission (the Borrower view makes one per application
it sends). The Case ID is derived from the sample case and that key, so a retry of the same
submission, from this process or another, finds the Case already there and gets it back,
unchanged; the store refuses a second Case with the same ID even when two requests race.
The same key with a different application is refused (409). Without a key nothing changes: the
officer screen and the demo still open a new Case for each request.

Synthetic data only.
"""
import pytest

import app
import case_engine

TEXT = "Magandang araw po. Gusto ko pong mag-apply ng agri loan para sa palay."
KEY = "3f1c2a9e-7b4d-4e21-9a55-0c6e1d2b8f10"


@pytest.fixture
def store(monkeypatch, tmp_path):
    monkeypatch.setenv("CASE_STORE_DIR", str(tmp_path))
    monkeypatch.delattr(app._engine, "inst", raising=False)
    yield
    monkeypatch.delattr(app._engine, "inst", raising=False)


@pytest.fixture
def eng(store):
    return app._engine()[0]


def _ids(eng):
    return sorted(c["case_id"] for c in eng.list_cases())


# ---------- the engine ----------

def test_a_retry_with_the_same_key_returns_the_same_case_unchanged(eng):
    a = eng.open_case("C01", application_text=TEXT, retry_key=KEY)
    before = eng.events(a.case_id)
    b = eng.open_case("C01", application_text=TEXT, retry_key=KEY)
    assert b.case_id == a.case_id
    assert eng.events(a.case_id) == before, "a retry writes nothing"
    assert _ids(eng) == [a.case_id]


def test_an_officer_screen_open_with_a_key_is_also_opened_once(eng):
    a = eng.open_case("C10", retry_key=KEY)
    assert eng.open_case("C10", retry_key=KEY).case_id == a.case_id
    assert _ids(eng) == [a.case_id]


def test_the_same_key_with_a_different_application_is_refused(eng):
    a = eng.open_case("C01", application_text=TEXT, retry_key=KEY)
    with pytest.raises(case_engine.CaseConflictError, match="retry key"):
        eng.open_case("C01", application_text=TEXT + " Salamat po.", retry_key=KEY)
    with pytest.raises(case_engine.CaseConflictError, match="retry key"):
        eng.open_case("C01", retry_key=KEY)  # the same key, but now no application message
    assert _ids(eng) == [a.case_id]


def test_different_keys_and_no_key_still_open_new_cases(eng):
    """The demo and the officer screen reopen a sample on purpose: that must keep working."""
    a = eng.open_case("C01", application_text=TEXT, retry_key=KEY)
    b = eng.open_case("C01", application_text=TEXT, retry_key="another-key-0001")
    c, d = eng.open_case("C01"), eng.open_case("C01")
    assert len({a.case_id, b.case_id, c.case_id, d.case_id}) == 4
    assert len(_ids(eng)) == 4


def test_a_race_lost_to_another_instance_returns_its_case(eng, monkeypatch):
    """Two requests check at the same moment and both see no Case: the store's create refuses
    the second, and that request gets the first one's Case back."""
    a = eng.open_case("C01", application_text=TEXT, retry_key=KEY)
    monkeypatch.setattr(eng._db, "exists", lambda case_id: False)
    assert eng.open_case("C01", application_text=TEXT, retry_key=KEY).case_id == a.case_id
    monkeypatch.undo()
    assert _ids(eng) == [a.case_id]


@pytest.mark.parametrize("bad", ["short", "has space in it", "x" * 65, "semi;colon-key"])
def test_a_malformed_key_is_refused(eng, bad):
    with pytest.raises(ValueError, match="retry key"):
        eng.open_case("C01", retry_key=bad)
    assert _ids(eng) == []


# ---------- through the app ----------

def test_a_retried_post_returns_the_same_case(client, store):
    body = {"sample_case": "C01", "application_text": TEXT, "channel": "chat", "retry_key": KEY}
    r1 = client.post("/v2/engine/cases", json=body)
    r2 = client.post("/v2/engine/cases", json=body)
    assert r1.status_code == 201 and r2.status_code == 201, (r1.text, r2.text)
    assert r1.json()["engine_case_id"] == r2.json()["engine_case_id"]
    assert r1.json()["audit"]["events"] == r2.json()["audit"]["events"]
    assert len(client.get("/v2/engine/cases").json()["cases"]) == 1


def test_a_reused_key_for_another_application_is_a_409(client, store):
    body = {"sample_case": "C01", "application_text": TEXT, "retry_key": KEY}
    assert client.post("/v2/engine/cases", json=body).status_code == 201
    r = client.post("/v2/engine/cases", json={**body, "application_text": "Ibang mensahe po ito."})
    assert r.status_code == 409, r.text
    assert len(client.get("/v2/engine/cases").json()["cases"]) == 1


def test_a_malformed_key_is_a_422(client, store):
    r = client.post("/v2/engine/cases", json={"sample_case": "C01", "retry_key": "bad key"})
    assert r.status_code == 422


def test_the_borrower_view_sends_a_retry_key(client):
    page = client.get("/borrower").text
    assert "retry_key" in page


@pytest.fixture
def client(client, monkeypatch, tmp_path):
    """Listing Cases is officer-only (ADR 0003): sign the test client in as the test officer."""
    from conftest import officer_env, sign_in_officer
    officer_env(monkeypatch, tmp_path)
    assert sign_in_officer(client).status_code == 303
    return client
