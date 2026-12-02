"""Review fixes on the pilot demo, through the HTTP API (seam 1) and the Case store contract (seam 2).

- On Vercel the Case store is Postgres or nothing: no silent fallback to files.
- Every live AI call goes through one place, is bounded by the caps and, inside a Case, lands a
  model_call event on its Case timeline (also on the stateless /v2/cases replay).
- Caps fail closed only when a live call is about to happen: sample Cases, viewing and an
  officer's own decision never fail because usage cannot be counted.
- A refused live call on an engine Case is itself a Case timeline event.
- v1 /check reads synthetic sample bytes from their sidecars, even with a key set.
- Uploaded document bytes are not kept after the request on any store.
- Each Case records its policy and reader prompt versions.
The model is stubbed at the Anthropic client (fixtures from test_caps); nothing reaches the network.
"""
import logging
import re

import pytest

import app
import case_store
from conftest import officer_env, vercel_officer  # noqa: F401
from test_caps import ACK, FRESH, _events, _open, _upload, calls, counter, https_client, live  # noqa: F401

HEX12 = re.compile(r"^[0-9a-f]{12}$")


def _vercel(monkeypatch, client, salt=True):
    return vercel_officer(monkeypatch, client, salt=salt)


# ---------- A: on Vercel, no database means no Case store ----------

def test_on_vercel_without_a_database_engine_routes_fail_closed(https_client, monkeypatch, tmp_path):
    monkeypatch.setenv("CASE_STORE_DIR", str(tmp_path))
    monkeypatch.setenv("DEMO_OFFLINE", "1")
    monkeypatch.delattr(app._engine, "inst", raising=False)
    assert _vercel(monkeypatch, https_client).status_code == 503  # no account store: no officer sign in
    r = https_client.post("/v2/engine/cases", json={"sample_case": "C01"})
    assert r.status_code == 503 and "database" in r.json()["detail"].lower()
    assert https_client.get("/v2/engine/cases").status_code == 401  # officer routes need a session
    assert https_client.get("/v2/metrics").status_code == 401
    assert not [p for p in tmp_path.iterdir() if p.is_dir()]  # nothing written to files
    monkeypatch.delattr(app._engine, "inst", raising=False)


# ---------- B: one place for live calls; every call inside a Case is on its timeline ----------

def test_v1_check_live_read_is_counted_and_reported(client, calls, counter, monkeypatch):
    live(monkeypatch, hourly=5)
    r = client.post("/check", data={"applicant": "Test Person", **ACK},
                    files=[("files", ("u.png", FRESH[0], "image/png"))])
    assert r.status_code == 200, r.text
    assert calls["v1_read"] == 1
    used = r.json()["model_calls"]
    assert [(u["call"], u["input_tokens"], u["output_tokens"]) for u in used] == [("read_document_v1", 100, 20)]


def _timeline_calls(body):
    return [e["outputs"]["call"] for e in body["timeline"] if e["step"] == "model_call"]


def test_stateless_evaluate_and_followup_put_model_calls_on_their_timeline(client, calls, counter, monkeypatch):
    live(monkeypatch)
    r = client.post("/v2/cases/C12/evaluate", json={})
    assert r.status_code == 200, r.text
    assert _timeline_calls(r.json()).count("rewrite_borrower_message") == calls["rewrite"] >= 1

    before = calls["total"]()
    r = client.post("/v2/cases/C12/followup", data=ACK, files=[("files", ("u.png", FRESH[0], "image/png"))])
    assert r.status_code == 200, r.text
    got = _timeline_calls(r.json())
    assert "read_document" in got and len(got) == calls["total"]() - before


# ---------- C: fail closed only when a live call is about to happen ----------

def test_caps_unavailable_never_blocks_samples_viewing_or_an_officer_decision(https_client, calls, pg_scratch,
                                                                              monkeypatch):
    client = https_client
    monkeypatch.delattr(app._engine, "inst", raising=False)
    monkeypatch.setenv("DATABASE_URL", pg_scratch)
    _vercel(monkeypatch, client, salt=False)  # no salt: usage cannot be counted per client
    live(monkeypatch)

    r = client.post("/v2/engine/cases", json={"sample_case": "C12"})
    assert r.status_code == 201, r.text
    cid = r.json()["engine_case_id"]
    assert r.json()["rounds"][0]["message"]["generator"] == "template"
    assert client.post(f"/v2/engine/cases/{cid}/documents", data={"use_samples": "1"}).status_code == 200
    assert client.get(f"/v2/engine/cases/{cid}").status_code == 200
    v = client.post(f"/v2/engine/cases/{cid}/officer-view", json={"officer": "Officer Test"})
    assert v.status_code == 200
    sha = v.json()["rounds"][-1]["loan_file_sha256"]
    d = client.post(f"/v2/engine/cases/{cid}/officer-decision",
                    json={"officer": "Officer Test", "decision": "more_info_requested", "reason": "Need a clearer copy",
                          "items": ["barangay_clearance"], "loan_file_sha256": sha})
    assert d.status_code == 200, d.text
    assert client.post("/v2/cases/C12/evaluate", json={}).status_code == 200
    assert client.post("/v2/cases/C12/followup", data={"use_samples": "1"}).status_code == 200
    assert calls["total"]() == 0

    r = _upload(client, cid, [FRESH[0]])  # a real live read: refused
    assert r.status_code == 503 and calls["total"]() == 0
    monkeypatch.delattr(app._engine, "inst", raising=False)


def test_cap_messages_cover_every_live_ai_call(client, calls, counter, monkeypatch):
    live(monkeypatch, hourly=0)
    cid = _open(client)
    detail = _upload(client, cid, [FRESH[0]]).json()["detail"]
    assert "live AI calls" in detail and "live reads" not in detail


# ---------- D: refusals are on the Case timeline ----------

def test_an_up_front_refusal_on_a_case_is_a_system_event_on_its_timeline(client, calls, counter, monkeypatch):
    live(monkeypatch, hourly=0)
    cid = _open(client)
    before = _events(client, cid)
    assert _upload(client, cid, FRESH[:2]).status_code == 429
    after = _events(client, cid)
    assert after[:len(before)] == before and len(after) == len(before) + 1
    ev = after[-1]
    assert (ev["kind"], ev["actor"]) == ("live_call_refused", "system")
    assert ev["payload"]["reason"] == "cap_exceeded" and ev["payload"]["calls_needed"] == 2
    assert "upload_" not in repr(ev)  # no file names
    assert app.engine_events(cid)["verified"] is True


def test_a_cap_hit_mid_read_is_reported_as_a_cap_not_a_document_problem(client, calls, counter, monkeypatch):
    live(monkeypatch, hourly=0)
    cid = _open(client)
    monkeypatch.setattr(app, "live_reads_needed", lambda blobs: 0)  # nothing reserved up front
    r = _upload(client, cid, [FRESH[0]])
    assert r.status_code == 200, r.text
    assert "could not read file" not in r.text and "CapExceeded" not in r.text
    refused = [e for e in _events(client, cid) if e["kind"] == "live_call_refused"]
    assert "read_document" in [e["payload"]["call"] for e in refused]
    assert calls["read"] == 0


def test_a_reply_reading_over_the_cap_is_on_the_timeline(client, calls, counter, monkeypatch):
    live(monkeypatch, hourly=0)
    cid = _open(client, "C12")
    r = client.post(f"/v2/engine/cases/{cid}/replies", json={"text": "I will bring my barangay clearance", "synthetic_ack": True})
    assert r.status_code == 200
    refused = [e["payload"]["call"] for e in _events(client, cid) if e["kind"] == "live_call_refused"]
    assert "interpret_reply" in refused and "rewrite_borrower_message" in refused


# ---------- E: v1 reads sample bytes from sidecars ----------

def test_v1_check_reads_uploaded_sample_bytes_from_sidecars_even_with_a_key(client, calls, counter, monkeypatch):
    live(monkeypatch, hourly=0)  # no live call would fit
    files = [("files", (p.name, p.read_bytes(), "image/png")) for p in sorted(app.SAMPLES.glob("*.png"))]
    r = client.post("/check", data={"applicant": "Juan Dela Cruz", **ACK}, files=files)
    assert r.status_code == 200, r.text
    assert calls["v1_read"] == 0
    r2 = client.post("/check", data={"applicant": "Juan Dela Cruz", "use_samples": "1"})
    assert r2.status_code == 200 and r2.json()["items"] == r.json()["items"]


# ---------- F: retention purge is visible in the logs ----------

def test_retention_purge_logs_counts_and_failures_without_ids(client, offline, monkeypatch, tmp_path, caplog):
    monkeypatch.setenv("CASE_STORE_DIR", str(tmp_path))
    monkeypatch.delattr(app._engine, "inst", raising=False)
    old = _open(client)
    monkeypatch.setenv("CASE_RETENTION_DAYS", "0")
    with caplog.at_level(logging.INFO):
        _open(client, "C02")
    assert any("purged 1" in r.getMessage() for r in caplog.records)
    assert old not in caplog.text

    def boom(self, cutoff):
        raise OSError("disk says no /secret/path")

    monkeypatch.setattr(case_store.FileCaseStore, "purge_created_before", boom)
    caplog.clear()
    with caplog.at_level(logging.INFO):
        assert client.post("/v2/engine/cases", json={"sample_case": "C03"}).status_code == 201
    warn = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert warn and "OSError" in warn[0].getMessage() and "/secret/path" not in caplog.text
    monkeypatch.delattr(app._engine, "inst", raising=False)


# ---------- G: policy and prompt versions per Case ----------

@pytest.mark.parametrize("store", ["file", "postgres"])
def test_each_case_records_its_policy_and_prompt_versions(client, offline, monkeypatch, tmp_path, request, store):
    if store == "postgres":
        monkeypatch.setenv("DATABASE_URL", request.getfixturevalue("pg_scratch"))
    else:
        monkeypatch.setenv("CASE_STORE_DIR", str(tmp_path))
    monkeypatch.delattr(app._engine, "inst", raising=False)
    r = client.post("/v2/engine/cases", json={"sample_case": "C01"})
    body = r.json()
    assert HEX12.match(body["policy_sha"]) and HEX12.match(body["prompt_sha"])
    meta = app._engine.inst.store.meta(body["engine_case_id"])
    assert (meta["policy_sha"], meta["prompt_sha"]) == (body["policy_sha"], body["prompt_sha"])
    assert meta["sample_case"] == "C01" and meta["reader"] == "offline"
    monkeypatch.delattr(app._engine, "inst", raising=False)


# ---------- H: uploads are not kept ----------

def test_uploaded_bytes_are_not_kept_after_the_request(client, offline, monkeypatch, tmp_path):
    monkeypatch.setenv("CASE_STORE_DIR", str(tmp_path))
    monkeypatch.delattr(app._engine, "inst", raising=False)
    cid = _open(client, "C12")
    sample = (app.SAMPLES_20 / "followups" / "C12" / "04_barangay_clearance_v2.png").read_bytes()
    r = client.post(f"/v2/engine/cases/{cid}/documents", data=ACK,
                    files=[("files", ("IMG_2041.png", sample, "image/png")), ("files", ("x.png", FRESH[0], "image/png"))])
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "ready_for_review"
    kept = [p for p in tmp_path.rglob("*") if p.is_file() and p.read_bytes() in (sample, FRESH[0])]
    assert kept == []
    # a later visit still uses the earlier upload's stored reading
    r = client.post(f"/v2/engine/cases/{cid}/replies", json={"text": "thank you", "synthetic_ack": True})
    assert r.status_code == 200 and r.json()["status"] == "ready_for_review"
    monkeypatch.delattr(app._engine, "inst", raising=False)


# ---------- J: the sign-in page uses the shared stylesheet ----------

def test_sign_in_page_uses_the_shared_stylesheet_and_only_it_is_open(client, monkeypatch, tmp_path):
    officer_env(monkeypatch, tmp_path)
    page = client.get("/login").text
    assert '<link rel="stylesheet" href="/static/ruri.css">' in page and "--paper:" not in page
    css = client.get("/static/ruri.css")
    assert css.status_code == 200 and "--paper" in css.text
    assert client.get("/static/ruri.js").status_code == 200  # shared by the borrower view too
    assert client.get("/static/officer.html", follow_redirects=False).status_code == 303  # officer only
    assert client.post("/static/ruri.css").status_code == 405
