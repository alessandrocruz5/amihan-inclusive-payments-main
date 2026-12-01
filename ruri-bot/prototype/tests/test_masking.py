"""Hard rule 9: account numbers and ID numbers never appear in full in prompts or logs.

A borrower may type an ID or account number into a chat reply or their application, and a reader
may copy one into a note. Before any of it is logged, stored or sent to a model, every run of 9 or
more digits (spaces and dashes allowed between them) keeps only its last 4 digits:
"1234-5678-9012-3456" -> "XXXX-XXXX-XXXX-3456". Dates, peso amounts and record IDs used as
citations (CIF-10001, APP-..., DEP-...) are left alone. The deposit account number in the core
record is never copied into the Case timeline or any response.

Through the HTTP API, with the live reply reader and reader stubbed (no network). Synthetic numbers only.
"""
import json

import pytest

import app
import masking
import process
import replies
import solution

PCN = "1234-5678-9012-3456"           # PhilSys-style card number (synthetic)
ACCOUNT = "0012 3456 7890"            # bank-account-style number (synthetic)
TIN = "123-456-789-000"               # TIN-style number (synthetic)
FRESH_PNG = b"\x89PNG\r\n\x1a\n" + b"synthetic upload, not a sample" * 10


@pytest.fixture
def store(monkeypatch, tmp_path):
    monkeypatch.setenv("CASE_STORE_DIR", str(tmp_path))
    monkeypatch.delattr(app._engine, "inst", raising=False)
    yield
    monkeypatch.delattr(app._engine, "inst", raising=False)


@pytest.fixture
def prompts(monkeypatch):
    """Live mode with every model use stubbed; records the text each would have sent."""
    sent = []

    def fake_claude_read(text, keys):
        sent.append(text)
        return []

    monkeypatch.setattr(replies, "claude_read", fake_claude_read)
    monkeypatch.setattr(solution, "claude_rewrite", lambda draft, lang: (sent.append(draft), draft)[1])
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    return sent


def _everything(client, cid, *bodies):
    events = client.get(f"/v2/engine/cases/{cid}/events").json()
    return json.dumps(events) + "".join(json.dumps(b) for b in bodies)


# ---------- the masking rule itself ----------

@pytest.mark.parametrize("raw, masked", [
    (PCN, "XXXX-XXXX-XXXX-3456"),
    (ACCOUNT, "XXXX XXXX 7890"),
    (TIN, "XXX-XXX-XX9-000"),
    ("09171234567", "XXXXXXX4567"),
    ("my ID is 1234-5678-9012-3456, thanks", "my ID is XXXX-XXXX-XXXX-3456, thanks"),
])
def test_long_numbers_keep_only_their_last_four_digits(raw, masked):
    assert masking.mask_numbers(raw) == masked


@pytest.mark.parametrize("text", [
    "I will bring it on 2026-12-05",          # a date (8 digits)
    "I need PHP 1,250,000.00 for palay",       # an amount with separators
    "CIF-10001 APP-2026-0014",                 # record IDs used as citations
    "Purok 3, Brgy. San Isidro",
])
def test_dates_amounts_and_record_ids_are_left_alone(text):
    assert masking.mask_numbers(text) == text


# ---------- through the app ----------

def test_a_reply_with_id_and_account_numbers_is_masked_in_the_log_and_the_prompt(client, store, prompts):
    cid = client.post("/v2/engine/cases", json={"sample_case": "C12"}).json()["engine_case_id"]
    r = client.post(f"/v2/engine/cases/{cid}/replies",
                    json={"text": f"My national ID is {PCN} and my account is {ACCOUNT}. I will bring the clearance."})
    assert r.status_code == 200, r.text
    everything = _everything(client, cid, r.json())
    for full in (PCN, ACCOUNT, "123456789012", "001234567890"):
        assert full not in everything
        assert all(full not in p for p in prompts)
    assert "XXXX-XXXX-XXXX-3456" in everything
    assert any("XXXX-XXXX-XXXX-3456" in p for p in prompts), "the reply still reaches the reader, masked"


def test_an_application_typed_in_chat_is_masked(client, store, prompts):
    r = client.post("/v2/engine/cases", json={"sample_case": "C01",
                                              "application_text": f"Gusto ko pong mag-apply. TIN ko: {TIN}"})
    assert r.status_code == 201, r.text
    everything = _everything(client, r.json()["engine_case_id"], r.json())
    assert TIN not in everything and "XXX-XXX-XX9-000" in everything


def test_a_number_the_reader_copies_into_a_note_is_masked(client, store, monkeypatch, prompts):
    def fake_read_live(data, media):
        return process.Extraction(**process.coerce({
            "doc_type": "national_id", "legible": True, "name_on_document": "Test Person",
            "legibility_note": f"card number {PCN} clearly printed",
            "tamper_indicators": [f"card number {PCN}: last digits in a different font"]}).model_dump())

    monkeypatch.setattr(process, "read_live", fake_read_live)
    cid = client.post("/v2/engine/cases", json={"sample_case": "C01"}).json()["engine_case_id"]
    r = client.post(f"/v2/engine/cases/{cid}/documents", data={"synthetic_ack": "1"},
                    files=[("files", ("id.png", FRESH_PNG, "image/png"))])
    assert r.status_code == 200, r.text
    assert PCN not in _everything(client, cid, r.json())


def test_the_case_timeline_refuses_an_unmasked_number(store):
    eng = app._engine()[0]
    st = eng.open_case("C12")
    with pytest.raises(Exception, match="masked"):
        eng._append(st.case_id, 1, "borrower", "borrower_reply", "borrower.chat", [],
                    {"text": f"ID {PCN}", "channel": "chat", "reply_id": "R9"})


@pytest.mark.parametrize("case_id", ["C01", "C10", "C19"])
def test_deposit_account_numbers_never_leave_the_core_record(client, store, monkeypatch, case_id):
    monkeypatch.setenv("DEMO_OFFLINE", "1")
    core = json.loads((app.SAMPLES_20 / "core_banking.json").read_text())
    accounts = {b["deposit_account_id"] for b in core["borrowers"]}
    r = client.post("/v2/engine/cases", json={"sample_case": case_id})
    assert r.status_code == 201, r.text
    everything = _everything(client, r.json()["engine_case_id"], r.json())
    assert not [a for a in accounts if a in everything]


@pytest.fixture
def client(client, monkeypatch, tmp_path):
    """The timeline route is officer-only (ADR 0003): sign the test client in as the test officer."""
    from conftest import officer_env, sign_in_officer
    officer_env(monkeypatch, tmp_path)
    assert sign_in_officer(client).status_code == 303
    return client
