"""Eval case 20: the chaser list and the reminder run agree (ADR 0004, proposed; fork build).

The scheduled reminder run (chaser.py) reminds only the Cases on the officer's chaser list: no
decision yet, something outstanding, and a borrower silent for remind_after_silent_days
(autonomy.yaml). Each chaser-list row shows where follow-ups stand, and in manual mode the held
reminder is sent from there by the signed-in officer. The list itself still sends and writes nothing.

Synthetic data only.
"""
from datetime import datetime, timedelta

import pytest

import app
import autonomy
import chaser
from conftest import OFFICER_USER, officer_env, sign_in_officer
from lookup import PH_TZ

TEN_AM = datetime(2026, 12, 2, 10, 0, tzinfo=PH_TZ)
DAYS = autonomy.policy().silent_days


@pytest.fixture
def server(client, monkeypatch, tmp_path):
    monkeypatch.setenv("DEMO_OFFLINE", "1")
    monkeypatch.setenv("CASE_STORE_DIR", str(tmp_path))
    officer_env(monkeypatch, tmp_path)
    monkeypatch.delattr(app._engine, "inst", raising=False)
    eng = app._engine()[0]
    eng.clock = lambda: TEN_AM
    sign_in_officer(client)
    yield client, eng
    monkeypatch.delattr(app._engine, "inst", raising=False)


def _open(client, sample="C07"):
    r = client.post("/v2/engine/cases", json={"sample_case": sample})
    assert r.status_code == 201, r.text
    return r.json()["engine_case_id"]


def _at(eng, when):
    eng.clock = lambda: when


def test_the_reminder_run_skips_a_borrower_who_wrote_recently(server):
    client, eng = server
    eng.settings.set("all", "supervised", OFFICER_USER, "eval")
    cid = _open(client)
    _at(eng, TEN_AM + timedelta(days=DAYS - 1))
    client.post(f"/v2/engine/cases/{cid}/replies", json={"text": "Ipapadala ko po bukas."})
    _at(eng, TEN_AM + timedelta(days=DAYS, hours=4))   # the Case is old, but the borrower wrote yesterday
    out = chaser.run(eng)
    assert out["reminders_queued"] == 0 and out["silent_cases"] == 0
    assert all(m["kind"] != "reminder" for m in eng.get(cid).outbox)


def test_the_reminder_run_reminds_exactly_the_chaser_list(server):
    client, eng = server
    eng.settings.set("all", "supervised", OFFICER_USER, "eval")
    quiet, talking = _open(client, "C07"), _open(client, "C09")
    _at(eng, TEN_AM + timedelta(days=DAYS - 1))
    client.post(f"/v2/engine/cases/{talking}/replies", json={"text": "Nasa munisipyo pa po ako."})
    _at(eng, TEN_AM + timedelta(days=DAYS, hours=4))
    listed = {r["case_id"] for r in client.get("/v2/chaser-list").json()["cases"]}
    assert quiet in listed and talking not in listed
    chaser.run(eng)
    reminded = {cid for cid in (quiet, talking) if any(m["kind"] == "reminder" for m in eng.get(cid).outbox)}
    assert reminded == listed & {quiet, talking}


def test_the_default_list_uses_the_reminder_threshold(server):
    client, _ = server
    j = client.get("/v2/chaser-list").json()
    assert j["silent_days"] == j["reminder_silent_days"] == DAYS
    assert client.get("/v2/chaser-list?silent_days=0").json()["silent_days"] == 0


def test_a_row_shows_where_follow_ups_stand_and_the_officer_sends_the_held_reminder(server):
    client, eng = server                                    # manual mode (the default): everything is held
    cid = _open(client)
    _at(eng, TEN_AM + timedelta(days=DAYS, hours=4))
    client.post(f"/v2/engine/cases/{cid}/messages/M1/send")  # the officer sends the gap list
    chaser.run(eng)                                         # queues a reminder; manual mode holds it
    row = next(r for r in client.get("/v2/chaser-list").json()["cases"] if r["case_id"] == cid)
    f = row["follow_up"]
    assert f["mode"] == "manual" and f["messages_stopped"] is False
    assert f["reminders_sent"] == 0 and f["reminders_left"] == autonomy.policy().reminders_per_visit
    assert len(f["waiting"]) == 1 and f["waiting"][0]["kind"] == "reminder"
    assert autonomy.HOLD_REASONS["manual_mode"] in f["waiting"][0]["reasons"]
    events_before = len(eng.events(cid))
    client.get("/v2/chaser-list")                           # reading the list writes nothing
    assert len(eng.events(cid)) == events_before
    r = client.post(f"/v2/engine/cases/{cid}/messages/{f['waiting'][0]['message_id']}/send")
    assert r.status_code == 200, r.text
    f = next(r for r in client.get("/v2/chaser-list").json()["cases"] if r["case_id"] == cid)["follow_up"]
    assert f["waiting"] == [] and f["reminders_sent"] == 1 and f["last_sent_at"]
    sent = [m for m in eng.get(cid).outbox if m["kind"] == "reminder"][0]
    assert sent["status"] == "sent" and sent["sent_by"] == OFFICER_USER


def test_a_borrower_who_stopped_messages_is_marked_and_not_reminded(server):
    client, eng = server
    eng.settings.set("all", "supervised", OFFICER_USER, "eval")
    cid = _open(client)
    client.post(f"/v2/engine/cases/{cid}/replies", json={"text": "TIGIL na po"})
    _at(eng, TEN_AM + timedelta(days=DAYS, hours=4))
    chaser.run(eng)
    row = next(r for r in client.get("/v2/chaser-list").json()["cases"] if r["case_id"] == cid)
    assert row["follow_up"]["messages_stopped"] is True
    assert all(m["status"] != "sent" or m["kind"] != "reminder" for m in eng.get(cid).outbox)
