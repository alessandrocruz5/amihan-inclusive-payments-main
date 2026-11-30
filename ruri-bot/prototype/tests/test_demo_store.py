"""Temporary demo store (DEMO_EPHEMERAL_STORE=1): lets an offline, synthetic-only demo run on
Vercel without a database. Opt-in only; the fail-closed default is unchanged."""
import pytest
from fastapi.testclient import TestClient

import case_store


@pytest.fixture
def vercel(monkeypatch, tmp_path):
    monkeypatch.setenv("VERCEL_ENV", "preview")
    monkeypatch.setenv("DEMO_OFFLINE", "1")
    monkeypatch.setenv("DEMO_PASSWORD", "pw")
    monkeypatch.setenv("CASE_STORE_DIR", str(tmp_path))
    return tmp_path


def test_still_fails_closed_without_opt_in(vercel):
    assert case_store.store_kind() == "none"
    with pytest.raises(case_store.StoreUnavailable, match="DEMO_EPHEMERAL_STORE=1"):
        case_store.from_env()


def test_opt_in_selects_a_file_store_in_the_temp_folder(vercel, monkeypatch):
    monkeypatch.setenv("DEMO_EPHEMERAL_STORE", "1")
    assert case_store.store_kind() == "temporary"
    s = case_store.from_env()
    assert isinstance(s, case_store.FileCaseStore)
    monkeypatch.delenv("CASE_STORE_DIR")
    assert case_store.demo_store_root().name == "ruribot_cases"


def test_refused_with_an_api_key(vercel, monkeypatch):
    monkeypatch.setenv("DEMO_EPHEMERAL_STORE", "1")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    assert case_store.store_kind() == "none"
    with pytest.raises(case_store.StoreUnavailable, match="offline demo only"):
        case_store.from_env()


def test_database_wins(vercel, monkeypatch):
    monkeypatch.setenv("DEMO_EPHEMERAL_STORE", "1")
    monkeypatch.setenv("DATABASE_URL", "postgresql://x")
    assert not case_store.demo_store_enabled() and case_store.store_kind() == "database"


def test_app_seeds_synthetic_cases_once(vercel, monkeypatch):
    monkeypatch.setenv("DEMO_EPHEMERAL_STORE", "1")
    import app as app_mod
    monkeypatch.delattr(app_mod._engine, "inst", raising=False)
    c = TestClient(app_mod.app, base_url="https://testserver")
    assert c.post("/login", data={"password": "pw"}, follow_redirects=False).status_code in (302, 303)
    assert c.get("/status").json()["case_store"] == "temporary"
    cases = c.get("/v2/engine/cases").json()["cases"]
    assert sorted(x["sample_case"] for x in cases) == sorted(s for s, _ in app_mod.DEMO_SEED)
    eng, _ = app_mod._engine()
    for x in cases:
        ok, problems = eng.verify(x["case_id"])
        assert ok, problems
        st = eng.get(x["case_id"])
        assert st.officer_decision == "pending"
        assert st.opened_via == ("borrower_chat" if x["sample_case"] == "C01" else "officer_screen")
    # a second engine on the same folder does not seed again
    monkeypatch.delattr(app_mod._engine, "inst")
    app_mod._engine()
    assert len(c.get("/v2/engine/cases").json()["cases"]) == len(cases)
    monkeypatch.delattr(app_mod._engine, "inst")
