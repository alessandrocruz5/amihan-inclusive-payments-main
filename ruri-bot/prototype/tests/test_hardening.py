"""Hardening for a public serverless URL: strict coercion, PH date, upload cap, no API docs,
security headers, JSON 500s, audit hashes."""
import re
from datetime import date, datetime, timezone

import pytest
from fastapi.testclient import TestClient

import app

HEX12 = re.compile(r"^[0-9a-f]{12}$")
DEFAULTS = {"doc_type": "other", "legible": False, "legibility_note": "",
            "name_on_document": None, "issue_date": None, "expiry_date": None}


@pytest.mark.parametrize("raw,key,want", [
    ({"legible": "false"}, "legible", False),
    ({"legible": 1}, "legible", False),
    ({"legible": True}, "legible", True),
    ({"name_on_document": 123}, "name_on_document", None),
    ({"name_on_document": "   "}, "name_on_document", None),
    ({"name_on_document": " Juan "}, "name_on_document", "Juan"),
    ({"issue_date": 20240101}, "issue_date", None),
    ({"issue_date": "2024-13-40"}, "issue_date", None),
    ({"expiry_date": "2024-02-29"}, "expiry_date", "2024-02-29"),
    ({"doc_type": ["x"]}, "doc_type", "other"),
    ({"legibility_note": "x" * 500}, "legibility_note", "x" * 200),
])
def test_clean_strict(raw, key, want):
    assert app.clean(raw)[key] == want


@pytest.mark.parametrize("raw", [None, "text", ["a"], 42])
def test_clean_non_dict(raw):
    assert app.clean(raw) == DEFAULTS


def test_bad_model_output_is_not_500(client, offline, monkeypatch):
    monkeypatch.setattr(app, "read_offline", lambda *a: {
        "doc_type": "national_id", "legible": True, "name_on_document": 123})
    r = client.post("/check", data={"applicant": "Juan Dela Cruz", "use_samples": "1"})
    assert r.status_code == 200
    identity = next(i for i in r.json()["items"] if i["id"] == "identity")
    assert identity["status"] == "problem"


def test_today_ph():
    assert app.today_ph(datetime(2026, 1, 1, 17, 0, tzinfo=timezone.utc)) == date(2026, 1, 2)
    assert app.today_ph(datetime(2026, 1, 1, 15, 59, tzinfo=timezone.utc)) == date(2026, 1, 1)
    assert isinstance(app.today_ph(), date)


def test_upload_over_cap_413(client, offline):
    big = b"\x89PNG" + b"0" * 2_100_000
    r = client.post("/check", data={"applicant": "Juan Dela Cruz", "synthetic_ack": "1"},
                    files=[("files", ("a.png", big, "image/png")), ("files", ("b.png", big, "image/png"))])
    assert r.status_code == 413
    assert "4 MB" in r.json()["detail"]


def test_engine_upload_over_cap_413(client, offline, monkeypatch, tmp_path):
    monkeypatch.setenv("CASE_STORE_DIR", str(tmp_path))
    monkeypatch.delattr(app._engine, "inst", raising=False)  # fresh engine on the temp store
    case = client.post("/v2/engine/cases", json={"sample_case": "C01"})
    assert case.status_code == 201
    cid = case.json()["engine_case_id"]
    big = b"\x89PNG" + b"0" * 2_100_000
    r = client.post(f"/v2/engine/cases/{cid}/documents", data={"synthetic_ack": "1"},
                    files=[("files", ("a.png", big, "image/png")), ("files", ("b.png", big, "image/png"))])
    assert r.status_code == 413
    monkeypatch.delattr(app._engine, "inst", raising=False)


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_no_public_api_docs(client, path):
    assert client.get(path).status_code == 404


def _has_security_headers(r):
    h = r.headers
    assert "frame-ancestors 'none'" in h["content-security-policy"]
    assert h["x-content-type-options"] == "nosniff"
    assert h["x-frame-options"] == "DENY"
    assert h["referrer-policy"] == "no-referrer"


def test_security_headers_on_index(client):
    r = client.get("/")
    assert r.status_code == 200
    _has_security_headers(r)


def test_status_hashes(client):
    body = client.get("/status").json()
    assert HEX12.match(body["policy_sha"]) and HEX12.match(body["prompt_sha"])


def test_check_returns_hashes(client, offline):
    body = client.post("/check", data={"applicant": "Juan Dela Cruz", "use_samples": "1"}).json()
    assert body["policy_sha"] == app.POLICY_SHA and body["prompt_sha"] == app.PROMPT_SHA


def test_unexpected_error_is_json_500(offline, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("secret detail")
    monkeypatch.setattr(app, "evaluate", boom)
    with TestClient(app.app, raise_server_exceptions=False) as c:
        r = c.post("/check", data={"applicant": "Juan Dela Cruz", "use_samples": "1"})
    assert r.status_code == 500
    assert r.json()["detail"] == "Something went wrong on the server. Try again."
    assert "secret" not in r.text
    _has_security_headers(r)
