"""v2 Borrower view for messages leaving the app (plan prompt 11; evals A17-A20; ADR 0004 proposed).

The Borrower view shows what reached the borrower: sent gap lists and reminders, marked as sent to
their phone. It never shows a held message or why it was held (D9). Stopping messages is the
borrower's own action, through the same opt-out check as a text (D10). Offline, synthetic, the
test outbox only, a fixed clock.
"""
from datetime import datetime, timedelta

import pytest

import app
from lookup import PH_TZ

TEN_AM = datetime(2026, 12, 2, 10, 0, tzinfo=PH_TZ)


@pytest.fixture
def server(client, monkeypatch, tmp_path):
    monkeypatch.setenv("DEMO_OFFLINE", "1")
    monkeypatch.setenv("CASE_STORE_DIR", str(tmp_path))
    monkeypatch.delattr(app._engine, "inst", raising=False)
    eng = app._engine()[0]
    eng.clock = lambda: TEN_AM
    yield client, eng
    monkeypatch.delattr(app._engine, "inst", raising=False)


def _open(client, sample):
    r = client.post("/v2/engine/cases", json={"sample_case": sample})
    assert r.status_code == 201, r.text
    return r.json()["engine_case_id"]


def test_a17_sent_gap_list_and_reminders_reach_the_borrower_view(server):
    client, eng = server
    eng.settings.set("all", "supervised", "test.officer", "eval")
    cid = _open(client, "C07")
    eng.clock = lambda: TEN_AM + timedelta(days=1)
    eng.queue_reminder(cid)
    f = client.get(f"/v2/engine/cases/{cid}").json()["follow_ups"]
    assert [x["kind"] for x in f] == ["gap_list", "reminder"]
    assert all(x["channel"] == "test_outbox" and x["text"] for x in f)


def test_a18_a_held_message_and_its_reason_never_reach_the_borrower_view(server):
    client, eng = server
    eng.settings.set("all", "supervised", "test.officer", "eval")
    cid = _open(client, "C13")                            # an open flag: held
    j = client.get(f"/v2/engine/cases/{cid}").json()
    assert j["follow_ups"] == [] and "outbox" not in j
    body = client.get(f"/v2/engine/cases/{cid}").text
    for officer_only in ("flag_open", "manual_mode", "\"reasons\""):
        assert officer_only not in body


@pytest.mark.parametrize("text", ["STOP: please stop sending me messages.", "TIGIL na po", "Hunong na"])
def test_a19_stopping_holds_every_later_message_and_changes_nothing_else(server, text):
    client, eng = server
    eng.settings.set("all", "supervised", "test.officer", "eval")
    cid = _open(client, "C07")
    before = client.get(f"/v2/engine/cases/{cid}").json()["rounds"][-1]["loan_file"]
    r = client.post(f"/v2/engine/cases/{cid}/replies", json={"text": text})
    assert r.status_code == 200 and r.json()["messages_stopped"] is True
    eng.clock = lambda: TEN_AM + timedelta(days=1)
    eng.queue_reminder(cid)
    assert "opted_out" in eng.get(cid).outbox[-1]["reasons"]
    after = client.get(f"/v2/engine/cases/{cid}").json()["rounds"][-1]["loan_file"]
    for key in ("status", "document_matrix", "flags", "officer_decision"):
        assert before[key] == after[key]


def test_a20_sending_hours_and_how_to_stop_in_every_screen_language(server):
    client, _ = server
    page = client.get("/borrower").text
    for line in ("between 8 AM and 7 PM", "mula 8 ng umaga hanggang 7 ng gabi", "gikan 8 sa buntag hangtod 7 sa gabii",
                 "reply STOP, TIGIL or HUNONG", "mag-reply ng STOP, TIGIL o HUNONG", "i-reply ang STOP, TIGIL o HUNONG",
                 'id="stopMessages"', "Sent to your phone", "Ipinadala sa cellphone mo", "Gipadala sa imong cellphone"):
        assert line in page, line
