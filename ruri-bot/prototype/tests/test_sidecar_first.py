"""Sidecar-first reading: documents whose bytes match a synthetic sample are read from their
recorded Reader output even when an API key is set; only other uploads are read live.
The live reader and the live message writer are stubbed, so no test reaches Anthropic."""
import json

import pytest

import app
import process
import solution

CASE_IDS = [c["case_id"] for c in json.loads((app.SAMPLES_20 / "cases.json").read_text())["cases"]]
FRESH_PNG = b"\x89PNG\r\n\x1a\n" + b"not a synthetic sample" * 10
LIVE_READING = {"doc_type": "barangay_clearance", "legible": True, "legibility_note": "",
                "name_on_document": "Test Person", "issue_date": "2026-11-01", "expiry_date": None}


@pytest.fixture
def store(monkeypatch, tmp_path):
    monkeypatch.setenv("CASE_STORE_DIR", str(tmp_path))
    monkeypatch.delattr(app._engine, "inst", raising=False)  # fresh engine on the temp store
    yield
    monkeypatch.delattr(app._engine, "inst", raising=False)


@pytest.fixture
def live_reads(monkeypatch):
    """Stubbed live reader: records every call and returns a fixed reading."""
    calls = []

    def fake_read_live(data, media):
        calls.append(media)
        return process.Extraction(**process.coerce(LIVE_READING).model_dump())

    monkeypatch.setattr(process, "read_live", fake_read_live)
    # borrower-message rewriting is a separate model use; keep it off the network too
    monkeypatch.setattr(solution, "claude_rewrite", lambda draft, lang: draft)
    return calls


def _open(client, case_id):
    r = client.post("/v2/engine/cases", json={"sample_case": case_id})
    assert r.status_code == 201, r.text
    return r.json()


def _reading_parts(loan_file):
    """The Loan file minus when it was prepared and how the borrower message was worded (the
    message writer is a separate model use; its items and citations still come from the reading)."""
    lf = dict(loan_file)
    lf.pop("prepared_at")
    if lf["borrower_follow_up"]:
        lf["borrower_follow_up"] = {k: lf["borrower_follow_up"][k] for k in ("items", "citations")}
    return lf


def _extraction_sources(client, cid):
    """file -> the Reader named on its latest extraction event (a fresh read or a reuse)."""
    events = client.get(f"/v2/engine/cases/{cid}/events").json()["events"]
    return {e["payload"]["file"]: e["source"].split("[", 1)[1].rstrip("]") for e in events if e["kind"] == "extraction"}


@pytest.mark.parametrize("case_id", CASE_IDS)
def test_sample_case_with_key_reads_sidecars_and_matches_offline(client, store, live_reads, monkeypatch, case_id):
    monkeypatch.setenv("DEMO_OFFLINE", "1")
    offline = _open(client, case_id)
    monkeypatch.delenv("DEMO_OFFLINE")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    with_key = _open(client, case_id)

    assert live_reads == []
    assert with_key["status"] == offline["status"]
    assert _reading_parts(with_key["rounds"][0]["loan_file"]) == _reading_parts(offline["rounds"][0]["loan_file"])
    sources = _extraction_sources(client, with_key["engine_case_id"])
    assert sources and set(sources.values()) == {"offline-sidecar"}


def test_fresh_upload_with_key_is_read_live(client, store, live_reads, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    cid = _open(client, "C01")["engine_case_id"]
    r = client.post(f"/v2/engine/cases/{cid}/documents", data={"synthetic_ack": "1"}, files=[("files", ("fresh_upload.png", FRESH_PNG, "image/png"))])
    assert r.status_code == 200, r.text

    assert live_reads == ["image/png"]
    sources = _extraction_sources(client, cid)
    fresh = [f for f in sources if "fresh_upload" in f]
    assert len(fresh) == 1
    assert sources[fresh[0]] == f"live:{app.MODEL}"
    assert {s for f, s in sources.items() if f not in fresh} == {"offline-sidecar"}


def test_fresh_upload_offline_is_unreadable(client, store, live_reads, monkeypatch):
    monkeypatch.setenv("DEMO_OFFLINE", "1")
    cid = _open(client, "C01")["engine_case_id"]
    r = client.post(f"/v2/engine/cases/{cid}/documents", data={"synthetic_ack": "1"}, files=[("files", ("fresh_upload.png", FRESH_PNG, "image/png"))])
    assert r.status_code == 200, r.text

    assert live_reads == []
    lf = r.json()["rounds"][-1]["loan_file"]
    assert any("fresh_upload" in f for f in lf["unrecognised_files"])
    sources = _extraction_sources(client, cid)
    assert {s for f, s in sources.items() if "fresh_upload" in f} == {"offline-sidecar"}


def test_uploaded_copy_of_sample_with_key_reads_sidecar(client, store, live_reads, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    cid = _open(client, "C01")["engine_case_id"]
    sample = next(p for p in sorted((app.SAMPLES_20 / "C01").glob("*.png")))
    r = client.post(f"/v2/engine/cases/{cid}/documents", data={"synthetic_ack": "1"},
                    files=[("files", ("sample_copy.png", sample.read_bytes(), "image/png"))])
    assert r.status_code == 200, r.text

    assert live_reads == []
    sources = _extraction_sources(client, cid)
    assert {s for f, s in sources.items() if "sample_copy" in f} == {"offline-sidecar"}


@pytest.fixture
def client(client, monkeypatch, tmp_path):
    """These tests read officer-only routes (timeline, metrics), so their client is signed in as
    the test officer (ADR 0003). The base `client` fixture stays unsigned."""
    from conftest import officer_env, sign_in_officer
    officer_env(monkeypatch, tmp_path)
    assert sign_in_officer(client).status_code == 303
    return client
