"""Caps on live model calls and the synthetic acknowledgement (ticket 06; spec: Caps, stories 3 to 8).

Through the HTTP API only. Every live model use is stubbed and recorded: document reads, borrower
message rewrites and reply readings. Caps run against both counters: the in-process one (local,
no DATABASE_URL) and Postgres (the `usage` table), so the Postgres runs need the embedded pgserver
or TEST_DATABASE_URL.

Behaviour under test:
- a request reserves its live document reads before any work; if they do not fit, 429 and no call;
- a message rewrite or reply reading reserves one call just before it is made; if none is left,
  no call is made and the template or keyword reading is used;
- sidecar reads, reused extractions and offline mode never count.
"""
import io
import threading
from types import SimpleNamespace

import psycopg
import pytest

import app
import process

import solution

def _png(i: int) -> bytes:
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), (10 * i, 200, 10)).save(buf, format="PNG")  # real images, not synthetic samples
    return buf.getvalue()


FRESH = [_png(i) for i in range(6)]
ACK = {"synthetic_ack": "1"}
PW = "correct horse battery staple"
USAGE = SimpleNamespace(input_tokens=100, output_tokens=20, cache_creation_input_tokens=0, cache_read_input_tokens=0)


@pytest.fixture
def calls(monkeypatch):
    """Replaces anthropic.Anthropic: every model call that reaches the client is counted by kind."""
    import anthropic
    seen = {"read": 0, "rewrite": 0, "reply": 0, "v1_read": 0}
    kinds = {"Extraction": "read", "LiveText": "rewrite", "_LiveReading": "reply"}
    lock = threading.Lock()

    def bump(kind):
        with lock:
            seen[kind] += 1

    class FakeMessages:
        def parse(self, *, model, max_tokens, output_format, messages):
            bump(kinds[output_format.__name__])
            name, prompt = output_format.__name__, messages[0]["content"]
            if name == "Extraction":
                out = process.Extraction(**process.coerce(
                    {"doc_type": "barangay_clearance", "legible": True, "name_on_document": "Test Person",
                     "issue_date": "2026-11-01"}).model_dump())
            elif name == "LiveText":  # hand the draft back unchanged
                out = output_format(message=prompt.split("<draft>\n", 1)[1].rsplit("\n</draft>", 1)[0])
            else:
                out = output_format(links=[])
            return SimpleNamespace(parsed_output=out, stop_reason="end_turn", model=model, usage=USAGE)

        def create(self, *, model, max_tokens, messages):  # the v1 reader
            bump("v1_read")
            return SimpleNamespace(content=[SimpleNamespace(type="text", text='{"doc_type": "other", "legible": true}')],
                                   model=model, usage=USAGE)

    class FakeClient:
        def __init__(self, *a, **kw):
            self.messages = FakeMessages()

    monkeypatch.setattr(anthropic, "Anthropic", FakeClient)
    seen["total"] = lambda: seen["read"] + seen["rewrite"] + seen["reply"] + seen["v1_read"]
    return seen


@pytest.fixture(params=["memory", "postgres"])
def counter(request, monkeypatch, tmp_path):
    """A fresh engine and an empty usage counter: in-process, or a migrated Postgres schema."""
    monkeypatch.delattr(app._engine, "inst", raising=False)
    if request.param == "postgres":
        monkeypatch.setenv("DATABASE_URL", request.getfixturevalue("pg_scratch"))
    else:
        monkeypatch.setenv("CASE_STORE_DIR", str(tmp_path))
    yield request.param
    monkeypatch.delattr(app._engine, "inst", raising=False)


def live(monkeypatch, hourly=100, daily=100):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    monkeypatch.setenv("LIVE_CAP_HOURLY_PER_CLIENT", str(hourly))
    monkeypatch.setenv("LIVE_CAP_DAILY", str(daily))


def _open(client, case="C01"):
    r = client.post("/v2/engine/cases", json={"sample_case": case})
    assert r.status_code == 201, r.text
    return r.json()["engine_case_id"]


def _upload(client, cid, blobs, ack=True, headers=None):
    files = [("files", (f"upload_{i}.png", b, "image/png")) for i, b in enumerate(blobs)]
    return client.post(f"/v2/engine/cases/{cid}/documents", data=ACK if ack else {}, files=files, headers=headers)


def _events(client, cid):
    # The timeline route is officer-only (ADR 0003) and these tests act as a signed-out borrower,
    # so they read the same response straight from the route function.
    return app.engine_events(cid)["events"]


# ---------- the synthetic acknowledgement ----------

@pytest.mark.parametrize("route", ["/check", "/v2/cases/C12/followup", "engine"])
def test_every_upload_route_refuses_files_without_the_acknowledgement(client, offline, counter, route):
    path = f"/v2/engine/cases/{_open(client)}/documents" if route == "engine" else route
    files = [("files", ("upload.png", FRESH[0], "image/png"))]
    r = client.post(path, data={"applicant": "Test Person"}, files=files)
    assert r.status_code == 400
    assert "synthetic test documents only" in r.json()["detail"]
    r = client.post(path, data={"applicant": "Test Person", **ACK}, files=files)
    assert r.status_code == 200, r.text


@pytest.mark.parametrize("route", ["/check", "/v2/cases/C12/followup", "engine"])
def test_sample_documents_need_no_acknowledgement(client, offline, counter, route):
    path = f"/v2/engine/cases/{_open(client, 'C12')}/documents" if route == "engine" else route
    r = client.post(path, data={"applicant": "Test Person", "use_samples": "1"})
    assert r.status_code == 200, r.text


# ---------- caps ----------

def test_reads_that_do_not_fit_the_hourly_cap_are_refused_before_any_work(client, calls, counter, monkeypatch):
    live(monkeypatch, hourly=2)
    cid = _open(client)
    before, used = _events(client, cid), calls["total"]()

    r = _upload(client, cid, FRESH[:3])
    assert r.status_code == 429
    assert "per hour" in r.json()["detail"]
    assert calls["read"] == 0 and calls["total"]() == used
    after = _events(client, cid)  # nothing was written but the refusal itself
    assert after[:-1] == before and after[-1]["kind"] == "live_call_refused"

    r = _upload(client, cid, FRESH[:2 - used])
    assert r.status_code == 200, r.text
    assert calls["read"] == 2 - used


def test_daily_cap_bounds_every_live_call(client, calls, counter, monkeypatch):
    live(monkeypatch, daily=3)
    for case in ("C01", "C12", "C13", "C05"):
        _open(client, case)  # each may rewrite a borrower message
    cid = _open(client, "C12")
    for blob in FRESH[:4]:
        _upload(client, cid, [blob])
    client.post(f"/v2/engine/cases/{cid}/replies", json={"text": "I will bring my barangay clearance tomorrow", "synthetic_ack": True})
    assert calls["total"]() == 3
    r = _upload(client, cid, [FRESH[5]])
    assert r.status_code == 429 and "24 hours" in r.json()["detail"]


def test_a_message_rewrite_over_the_cap_uses_the_template_and_makes_no_call(client, calls, counter, monkeypatch):
    live(monkeypatch, hourly=0)
    r = client.post("/v2/engine/cases", json={"sample_case": "C12"})  # C12 has gaps: a borrower message
    assert r.status_code == 201, r.text
    msg = r.json()["rounds"][0]["message"]
    assert msg["generator"] == "template" and "cap" in msg["generator_note"].lower()
    assert calls["rewrite"] == 0


def test_a_reply_reading_over_the_cap_uses_keywords_and_makes_no_call(client, calls, counter, monkeypatch):
    live(monkeypatch, hourly=1)
    cid = _open(client, "C12")  # its borrower message uses the one call
    assert calls["rewrite"] == 1
    r = client.post(f"/v2/engine/cases/{cid}/replies", json={"text": "I will bring my barangay clearance", "synthetic_ack": True})
    assert r.status_code == 200, r.text
    reading = r.json()["replies"][-1]["reading"]
    assert reading["interpreter"] == "keywords" and "cap" in reading["note"].lower()
    assert calls["reply"] == 0


def test_sidecar_reads_do_not_count(client, calls, counter, monkeypatch):
    live(monkeypatch, hourly=1)
    monkeypatch.setattr(solution, "claude_rewrite", lambda d, lang: d)  # messages off the count here
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    cid = _open(client, "C01")
    sample = sorted((app.SAMPLES_20 / "C01").glob("*.png"))[0].read_bytes()
    assert _upload(client, cid, [sample]).status_code == 200
    assert _upload(client, cid, [FRESH[0]]).status_code == 200  # the one live read still fits
    assert calls["read"] == 1


def test_v1_check_and_stateless_followup_are_capped(client, calls, counter, monkeypatch):
    live(monkeypatch, hourly=1)
    files = [("files", (f"u{i}.png", b, "image/png")) for i, b in enumerate(FRESH[:2])]
    r = client.post("/check", data={"applicant": "Test Person", **ACK}, files=files)
    assert r.status_code == 429 and calls["v1_read"] == 0
    r = client.post("/v2/cases/C12/followup", data=ACK, files=files[:1])  # one upload, read twice
    assert r.status_code == 429 and calls["total"]() == 0


def test_concurrent_uploads_never_exceed_the_cap(client, calls, counter, monkeypatch):
    live(monkeypatch, hourly=3)
    monkeypatch.setattr(solution, "claude_rewrite", lambda d, lang: d)
    cids = [_open(client, "C01") for _ in range(6)]
    codes = []

    def go(i):
        codes.append(_upload(client, cids[i], [FRESH[i]]).status_code)

    threads = [threading.Thread(target=go, args=(i,)) for i in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert calls["read"] == 3
    assert sorted(codes) == [200, 200, 200, 429, 429, 429]


def test_caps_do_not_apply_offline(client, calls, counter, monkeypatch):
    monkeypatch.setenv("DEMO_OFFLINE", "1")
    monkeypatch.setenv("LIVE_CAP_HOURLY_PER_CLIENT", "0")
    cid = _open(client)
    assert _upload(client, cid, FRESH[:3]).status_code == 200


# ---------- on Vercel: per-client identity and failing closed ----------

@pytest.fixture
def https_client():
    """On Vercel the session cookie is Secure, so the test client talks https."""
    from fastapi.testclient import TestClient
    with TestClient(app.app, base_url="https://testserver") as c:
        yield c


def _vercel(monkeypatch, client, salt=True):
    from conftest import vercel_officer
    r = vercel_officer(monkeypatch, client, salt=salt)
    assert r.status_code == 303


def test_on_vercel_each_client_ip_has_its_own_hourly_cap_and_no_raw_ip_is_stored(https_client, calls, pg_scratch, monkeypatch):
    client = https_client
    monkeypatch.delattr(app._engine, "inst", raising=False)
    monkeypatch.setenv("DATABASE_URL", pg_scratch)
    _vercel(monkeypatch, client)
    live(monkeypatch, hourly=1, daily=10)
    monkeypatch.setattr(solution, "claude_rewrite", lambda d, lang: d)
    cid = _open(client)
    a, b = {"x-real-ip": "203.0.113.7"}, {"x-real-ip": "198.51.100.23"}
    assert _upload(client, cid, [FRESH[0]], headers=a).status_code == 200
    assert _upload(client, cid, [FRESH[1]], headers=a).status_code == 429
    assert _upload(client, cid, [FRESH[2]], headers=b).status_code == 200
    with psycopg.connect(pg_scratch) as c:
        dump = repr(c.execute("SELECT * FROM usage").fetchall())
    assert "203.0.113.7" not in dump and "198.51.100.23" not in dump
    monkeypatch.delattr(app._engine, "inst", raising=False)


@pytest.mark.parametrize("missing", ["database", "salt", "database_down"])
def test_on_vercel_live_uploads_fail_closed_when_usage_cannot_be_counted(https_client, calls, pg_scratch, monkeypatch,
                                                                          tmp_path, missing):
    client = https_client
    monkeypatch.delattr(app._engine, "inst", raising=False)
    monkeypatch.setenv("DATABASE_URL", pg_scratch)
    _vercel(monkeypatch, client, salt=missing != "salt")
    cid = _open(client)  # offline, so the Case opens; then the server goes live
    live(monkeypatch)
    if missing == "database":
        monkeypatch.delenv("DATABASE_URL")
    if missing == "database_down":
        monkeypatch.setenv("DATABASE_URL", "postgresql://nobody@127.0.0.1:1/none?connect_timeout=1")
    r = _upload(client, cid, [FRESH[0]])
    assert r.status_code == 503
    assert "usage" in r.json()["detail"].lower()
    assert calls["total"]() == 0
    monkeypatch.delattr(app._engine, "inst", raising=False)
