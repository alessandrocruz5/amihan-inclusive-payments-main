"""Chat plan v2 (ADR 0005, proposed): talk to reply and officer translation, test data only.

B6 a spoken reply needs the synthetic acknowledgement and is logged as voice; B7 the mic only
listens after that box is ticked, and not for Ilocano or Hiligaynon; B8 translation is
officer-only, under the original, masked, logged, and impossible offline; B9 a translation never
changes the file. Offline, synthetic; the model is stubbed, nothing reaches the network.
"""
import pytest

import app
import case_engine as ce
from conftest import officer_env, sign_in_officer


@pytest.fixture
def server(client, monkeypatch, tmp_path):
    monkeypatch.setenv("DEMO_OFFLINE", "1")
    monkeypatch.setenv("CASE_STORE_DIR", str(tmp_path))
    officer_env(monkeypatch, tmp_path)
    monkeypatch.delattr(app._engine, "inst", raising=False)
    yield client
    monkeypatch.delattr(app._engine, "inst", raising=False)


def _open(client, sample="C07"):
    r = client.post("/v2/engine/cases", json={"sample_case": sample})
    assert r.status_code == 201, r.text
    return r.json()["engine_case_id"]


def test_b6_a_spoken_reply_needs_the_acknowledgement_and_is_logged_as_voice(server):
    cid = _open(server)
    r = server.post(f"/v2/engine/cases/{cid}/replies", json={"text": "Dadalhin ko po bukas", "input": "voice"})
    assert r.status_code == 400 and "synthetic test voices" in r.json()["detail"]
    r = server.post(f"/v2/engine/cases/{cid}/replies",
                    json={"text": "Dadalhin ko po bukas", "input": "voice", "synthetic_ack": True})
    assert r.status_code == 200, r.text
    assert r.json()["replies"][-1]["input"] == "voice" and r.json()["replies"][-1]["text"] == "Dadalhin ko po bukas"
    typed = server.post(f"/v2/engine/cases/{cid}/replies", json={"text": "Salamat po"}).json()["replies"][-1]
    assert typed["input"] == "text"
    ev = [e for e in app._engine()[0].events(cid) if e.kind == "borrower_reply"]
    assert [e.payload["input"] for e in ev] == ["voice", "text"] and all(e.actor == "borrower" for e in ev)


def test_b7_the_mic_listens_only_after_the_box_is_ticked_and_not_for_ilocano_or_hiligaynon(server):
    page = server.get("/borrower").text
    assert 'id="micBtn"' in page and 'id="voiceAck"' in page and "These are synthetic test voices only" in page
    assert "if (!$('voiceAck').checked)" in page                 # the first tap asks, it doesn't listen
    hears = page[page.index("const HEARS"):page.index("};", page.index("const HEARS"))]
    assert "fil-PH" in hears and "ceb-PH" in hears and "ilo" not in hears and "hil" not in hears
    assert "processLocally" in page and "getUserMedia" not in page


def test_b8_translation_is_officer_only_and_needs_live_mode(server):
    cid = _open(server)
    server.post(f"/v2/engine/cases/{cid}/replies", json={"text": "Wala po akong GCash"})
    assert server.post(f"/v2/engine/cases/{cid}/replies/R1/translate", json={}).status_code == 401
    sign_in_officer(server)
    r = server.post(f"/v2/engine/cases/{cid}/replies/R1/translate", json={})
    assert r.status_code == 503 and "live mode" in r.json()["detail"]
    assert not [e for e in app._engine()[0].events(cid) if e.kind in ("reply_translated", "model_call")]


def test_b8_b9_a_translation_sits_under_the_original_masked_and_changes_nothing_else(server):
    cid = _open(server)
    server.post(f"/v2/engine/cases/{cid}/replies", json={"text": "Approved na po ba? Account 1234 5678 9012"})
    eng = app._engine()[0]
    before = eng.get(cid).visits[-1].loan_file
    seen = {}

    def fake(text, target):
        seen["text"] = text
        return "Is it approved yet? Account 1234 5678 9012"     # the model echoes a number back
    st = eng.translate_reply(cid, "R1", "test.officer", "en", live=fake)
    assert "1234 5678 9012" not in seen["text"]                 # masked before it left the app
    r = st.replies[0]
    assert r["text"].startswith("Approved na po ba?")            # the borrower's words stay the record
    assert r["translation"]["text"].startswith("Is it approved yet?") and "1234 5678 9012" not in r["translation"]["text"]
    assert r["translation"]["requested_by"] == "test.officer"
    ev = [e for e in eng.events(cid) if e.kind == "reply_translated"]
    assert len(ev) == 1 and ev[0].actor == "process"
    after = eng.get(cid).visits[-1].loan_file
    assert before == after                                       # B9: never a fact source
    # only an officer sees it
    assert "translation" not in server.get(f"/v2/engine/cases/{cid}").json()["replies"][0]
    sign_in_officer(server)
    assert server.get(f"/v2/engine/cases/{cid}").json()["replies"][0]["translation"]["target"] == "en"


def test_only_process_writes_a_translation_and_only_in_shape(server):
    cid = _open(server)
    eng = app._engine()[0]
    with pytest.raises(ce.DecisionGuardError):
        with eng._operation():
            eng._append(cid, 1, "officer", "reply_translated", "x", [],
                        {"reply_id": "R1", "target": "en", "text": "x", "requested_by": "a", "translator": "b"})
