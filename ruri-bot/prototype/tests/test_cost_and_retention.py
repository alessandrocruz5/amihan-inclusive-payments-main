"""Cost per Case and retention (ticket 07), through the HTTP API (seam 1).

Every model call is stubbed at the Anthropic client: the fake returns a fixed token usage, so the
expected costs below are worked by hand from the published per-MTok prices in model_usage.PRICES
(claude-haiku-5-5: $0.10 input, $0.50 output per million tokens)."""
import csv
import io
from types import SimpleNamespace

import pytest

import app


def _png() -> bytes:
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), (200, 10, 10)).save(buf, format="PNG")  # a real image, not a synthetic sample
    return buf.getvalue()


FRESH_PNG = _png()
USAGE = {"input_tokens": 1000, "output_tokens": 200, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0}
# 1000 x $0.10/M + 200 x $0.50/M = $0.0001 + $0.0001
COST_PER_CALL = 0.0002


@pytest.fixture(params=["file", "postgres"])
def store(request, monkeypatch, tmp_path):
    """A fresh engine on an empty file store, or on a scratch Postgres schema (DATABASE_URL)."""
    if request.param == "postgres":
        monkeypatch.setenv("DATABASE_URL", request.getfixturevalue("pg_scratch"))
    else:
        monkeypatch.setenv("CASE_STORE_DIR", str(tmp_path))
    monkeypatch.delattr(app._engine, "inst", raising=False)
    yield
    monkeypatch.delattr(app._engine, "inst", raising=False)


@pytest.fixture
def fake_claude(monkeypatch):
    """Replaces anthropic.Anthropic: every messages.parse call is recorded and answered with a
    fixed, schema-valid output and USAGE. Nothing reaches the network."""
    import anthropic
    calls = []
    outputs = {
        "Extraction": {"doc_type": "barangay_clearance", "legible": True, "legibility_note": "",
                       "name_on_document": "Test Person", "issue_date": "2026-11-01", "expiry_date": None,
                       "address": None, "birth_date": None, "farm_location": None,
                       "amounts": {}, "tamper_indicators": []},
        "LiveText": {"message": "x"},  # rejected by the rewrite checks: the template is sent, the call still cost
        "_LiveReading": {"links": []},
    }

    class FakeMessages:
        def parse(self, *, model, max_tokens, output_format, messages):
            calls.append(output_format.__name__)
            raw = dict(outputs[output_format.__name__])
            if output_format.__name__ == "Extraction":
                raw["amounts"] = {k: None for k in output_format.model_fields["amounts"].annotation.model_fields}
            return SimpleNamespace(parsed_output=output_format.model_validate(raw), stop_reason="end_turn",
                                   model=model, usage=SimpleNamespace(**USAGE))

    class FakeClient:
        def __init__(self, *a, **kw):
            self.messages = FakeMessages()

    monkeypatch.setattr(anthropic, "Anthropic", FakeClient)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    return calls


def _open(client, sample="C01"):
    r = client.post("/v2/engine/cases", json={"sample_case": sample})
    assert r.status_code == 201, r.text
    return r.json()["engine_case_id"]


def _model_calls(client, cid):
    return client.get(f"/v2/engine/cases/{cid}/events", params={"kind": "model_call"}).json()["events"]


def test_live_read_records_tokens_and_cost_on_the_case_timeline(client, store, fake_claude):
    cid = _open(client)
    before = len(_model_calls(client, cid))
    r = client.post(f"/v2/engine/cases/{cid}/documents", data={"synthetic_ack": "1"}, files=[("files", ("fresh.png", FRESH_PNG, "image/png"))])
    assert r.status_code == 200, r.text

    reads = [e for e in _model_calls(client, cid)[before:] if e["payload"]["call"] == "read_document"]
    assert len(reads) == 1
    p = reads[0]["payload"]
    assert p["model"] == app.MODEL
    assert (p["input_tokens"], p["output_tokens"]) == (1000, 200)
    assert p["cost_usd"] == pytest.approx(COST_PER_CALL)
    assert client.get(f"/v2/engine/cases/{cid}/events").json()["verified"] is True


def _csv_row(client, cid):
    r = client.get("/v2/metrics.csv")
    return next(row for row in csv.DictReader(io.StringIO(r.text)) if row["case_id"] == cid)


def test_every_live_call_is_costed_and_case_metrics_and_csv_carry_the_total(client, store, fake_claude):
    cid = _open(client)
    client.post(f"/v2/engine/cases/{cid}/documents", data={"synthetic_ack": "1"}, files=[("files", ("fresh.png", FRESH_PNG, "image/png"))])
    r = client.post(f"/v2/engine/cases/{cid}/replies", json={"text": "I will bring my barangay clearance tomorrow", "synthetic_ack": True})
    assert r.status_code == 200, r.text

    events = _model_calls(client, cid)
    assert {"read_document", "rewrite_borrower_message", "interpret_reply"} <= {e["payload"]["call"] for e in events}
    assert len(events) == len(fake_claude)  # one timeline event per model call, nothing more, nothing less

    m = client.get(f"/v2/engine/cases/{cid}/metrics").json()
    assert m["model_calls"] == len(fake_claude)
    assert (m["input_tokens"], m["output_tokens"]) == (1000 * len(fake_claude), 200 * len(fake_claude))
    assert m["cost_usd"] == pytest.approx(COST_PER_CALL * len(fake_claude))
    assert set(m["evidence"]["cost_usd"]) == {e["seq"] for e in events}
    assert float(_csv_row(client, cid)["cost_usd"]) == pytest.approx(COST_PER_CALL * len(fake_claude))
    summary = client.get("/v2/metrics").json()["summary"]
    assert summary["cost_usd"] == pytest.approx(COST_PER_CALL * len(fake_claude))


def test_prices_are_configurable_and_an_unpriced_model_is_counted_not_guessed(client, store, fake_claude, monkeypatch):
    import json
    monkeypatch.setenv("MODEL_PRICES_JSON", json.dumps({app.MODEL: {"input": 1.0, "output": 2.0}}))
    cid = _open(client)
    client.post(f"/v2/engine/cases/{cid}/documents", data={"synthetic_ack": "1"}, files=[("files", ("fresh.png", FRESH_PNG, "image/png"))])
    # 1000 x $1/M + 200 x $2/M = $0.0014 per call
    costs = [e["payload"]["cost_usd"] for e in _model_calls(client, cid)]
    assert costs and costs == pytest.approx([0.0014] * len(costs))

    monkeypatch.setenv("MODEL_PRICES_JSON", json.dumps({app.MODEL: {"note": "no rates"}}))
    cid = _open(client)
    client.post(f"/v2/engine/cases/{cid}/documents", data={"synthetic_ack": "1"}, files=[("files", ("fresh.png", FRESH_PNG, "image/png"))])
    m =client.get(f"/v2/engine/cases/{cid}/metrics").json()
    assert m["model_calls"] > 0 and m["unpriced_model_calls"] == m["model_calls"] and m["cost_usd"] == 0


def test_opening_a_case_purges_cases_past_retention_and_the_rest_still_verify(client, store, offline, monkeypatch):
    old = _open(client, "C01")
    client.post(f"/v2/engine/cases/{old}/documents", data={"use_samples": "1"})
    monkeypatch.setenv("CASE_RETENTION_DAYS", "0")  # everything opened before now is past retention
    new = _open(client, "C02")

    assert client.get(f"/v2/engine/cases/{old}").status_code == 404
    assert client.get(f"/v2/engine/cases/{old}/metrics").status_code == 404
    assert [c["case_id"] for c in client.get("/v2/engine/cases").json()["cases"]] == [new]
    assert [c["case_id"] for c in client.get("/v2/metrics").json()["cases"]] == [new]
    assert client.get(f"/v2/engine/cases/{new}/events").json()["verified"] is True


def test_default_retention_keeps_recent_cases_and_off_keeps_everything(client, store, offline, monkeypatch):
    first = _open(client, "C01")
    _open(client, "C02")  # default 30 days: a case opened a moment ago stays
    monkeypatch.setenv("CASE_RETENTION_DAYS", "off")
    _open(client, "C03")
    assert len(client.get("/v2/engine/cases").json()["cases"]) == 3
    assert client.get(f"/v2/engine/cases/{first}").status_code == 200


def test_sidecar_only_case_costs_nothing(client, store, offline):
    cid = _open(client)
    client.post(f"/v2/engine/cases/{cid}/documents", data={"use_samples": "1"})
    assert _model_calls(client, cid) == []
    m = client.get(f"/v2/engine/cases/{cid}/metrics").json()
    assert (m["model_calls"], m["cost_usd"]) == (0, 0)
    assert float(_csv_row(client, cid)["cost_usd"]) == 0


@pytest.fixture
def client(client, monkeypatch, tmp_path):
    """These tests read officer-only routes (timeline, metrics), so their client is signed in as
    the test officer (ADR 0003). The base `client` fixture stays unsigned."""
    from conftest import officer_env, sign_in_officer
    officer_env(monkeypatch, tmp_path)
    assert sign_in_officer(client).status_code == 303
    return client
