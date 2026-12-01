"""A Case survives a restart or a second server instance without its document bytes.

Uploaded files are never kept beyond the request that brought them. A return Visit handled by
another instance (simulated here: the in-process engine is dropped) reuses each earlier document's stored extraction, verified by the
sha256 recorded when it was first read. If that extraction is missing, the document shows as
needing re-upload instead of the Visit failing. Live reader stubbed; runs on every Case store."""
import pytest

import app
import case_engine
import case_store
import process
import solution
from memory_store import MemoryCaseStore

FRESH_PNG = b"\x89PNG\r\n\x1a\n" + b"not a synthetic sample" * 10
LIVE_READING = {"doc_type": "barangay_clearance", "legible": True, "legibility_note": "",
                "name_on_document": "Test Person", "issue_date": "2026-11-01", "expiry_date": None}


@pytest.fixture(params=["file", "memory", "postgres"])
def new_instance(request, monkeypatch, tmp_path):
    """Starts the server on the chosen store; calling the returned function simulates another
    instance taking over: its engine is dropped (uploads were never kept)."""
    if request.param == "file":
        monkeypatch.setenv("CASE_STORE_DIR", str(tmp_path / "cases"))
        make = case_store.from_env
    elif request.param == "postgres":
        monkeypatch.setenv("DATABASE_URL", request.getfixturevalue("pg_scratch"))
        make = case_store.from_env
    else:
        shared = MemoryCaseStore()
        make = lambda: shared  # noqa: E731

    def start():
        app._engine.inst = case_engine.CaseEngine(make())

    start()
    yield start
    monkeypatch.delattr(app._engine, "inst", raising=False)


@pytest.fixture
def live_reads(monkeypatch):
    calls = []

    def fake_read_live(data, media):
        calls.append(media)
        return process.Extraction(**process.coerce(LIVE_READING).model_dump())

    monkeypatch.setattr(process, "read_live", fake_read_live)
    monkeypatch.setattr(solution, "claude_rewrite", lambda draft, lang: draft)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    return calls


def _statuses(view):
    return [(r["item"], r["status"], r["reason"]) for r in view["rounds"][-1]["loan_file"]["document_matrix"]]


def _upload(client, cid, name, data):
    r = client.post(f"/v2/engine/cases/{cid}/documents", data={"synthetic_ack": "1"}, files=[("files", (name, data, "image/png"))])
    assert r.status_code == 200, r.text
    return r.json()


def _open_with_fresh_upload(client):
    r = client.post("/v2/engine/cases", json={"sample_case": "C01"})
    assert r.status_code == 201, r.text
    cid = r.json()["engine_case_id"]
    return cid, _upload(client, cid, "fresh_upload.png", FRESH_PNG)


def _visit_events(client, cid, visit):
    events = client.get(f"/v2/engine/cases/{cid}/events").json()["events"]
    return [e for e in events if e["visit"] == visit]


def test_return_visit_on_another_instance_reuses_stored_extractions(client, new_instance, live_reads):
    cid, before = _open_with_fresh_upload(client)
    assert live_reads == ["image/png"]

    new_instance()
    tax_declaration = (app.SAMPLES_20 / "C01" / "02_tax_declaration.png").read_bytes()
    after = _upload(client, cid, "tax_declaration_again.png", tax_declaration)

    assert _statuses(after) == _statuses(before)
    assert live_reads == ["image/png"]  # nothing read live again
    fresh = [e for e in _visit_events(client, cid, 3) if e["kind"] == "extraction" and "fresh_upload" in e["payload"]["file"]]
    assert len(fresh) == 1 and fresh[0]["source"].startswith("process.reuse_extraction[")
    assert client.get(f"/v2/engine/cases/{cid}/events").json()["verified"] is True


def test_missing_extraction_without_bytes_asks_for_re_upload(client, new_instance, live_reads):
    cid, before = _open_with_fresh_upload(client)
    fresh_ext = next(e for e in _visit_events(client, cid, 2)
                     if e["kind"] == "extraction" and "fresh_upload" in e["payload"]["file"])
    key = f"{fresh_ext['payload']['file_sha256']}_{fresh_ext['payload']['read_mode']}"

    new_instance()
    store = app._engine.inst.store
    store.save_extraction(cid, key, store.load_extraction(cid, key).replace("Test Person", "Someone Else"))
    tax_declaration = (app.SAMPLES_20 / "C01" / "02_tax_declaration.png").read_bytes()
    after = _upload(client, cid, "tax_declaration_again.png", tax_declaration)

    row = next(r for r in after["rounds"][-1]["loan_file"]["document_matrix"] if r["item"] == "barangay_clearance")
    assert row["status"] == "problem" and "upload it again" in row["reason"]
    assert after["status"] == "incomplete"  # a borrower-resolvable need, not a crash
    assert live_reads == ["image/png"]


@pytest.fixture
def client(client, monkeypatch, tmp_path):
    """These tests read officer-only routes (timeline, metrics), so their client is signed in as
    the test officer (ADR 0003). The base `client` fixture stays unsigned."""
    from conftest import officer_env, sign_in_officer
    officer_env(monkeypatch, tmp_path)
    assert sign_in_officer(client).status_code == 303
    return client
