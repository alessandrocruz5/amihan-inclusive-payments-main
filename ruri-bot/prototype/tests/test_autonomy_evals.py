"""Must-pass evals A1-A16 for supervised autonomy (ADR 0004, proposed; plan
docs/plans/2026-12-02-supervised-autonomy). A borrower follow-up leaves the app on its own only
when every check in code passes; otherwise it is held for an officer, as every message is today.

Offline, synthetic Cases only, a fixed clock, and the test outbox (contacts nobody).
"""
from datetime import datetime, timedelta

import pytest

import autonomy
import case_engine as ce
import masking
import outbox
import solution
import supervision
from lookup import PH_TZ

TEN_AM = datetime(2026, 12, 2, 10, 0, tzinfo=PH_TZ)


@pytest.fixture
def eng(tmp_path, monkeypatch):
    monkeypatch.delenv("AUTONOMY_DISABLED", raising=False)
    e = ce.CaseEngine(tmp_path / "cases")
    e.settings = supervision.MemorySettings()
    e.sender = outbox.TestOutbox()
    e.clock = lambda: TEN_AM
    return e


def supervised(e, officer="test.officer"):
    e.settings.set("all", "supervised", officer, "eval")


def at(e, when):
    e.clock = lambda: when


def follow_ups(st):
    return list(st.outbox)


# ---------- A1, A2: the mode decides ----------

def test_a1_manual_by_default_every_follow_up_is_held_and_nothing_leaves(eng):
    st = eng.open_case("C07")
    [m] = follow_ups(st)
    assert m["status"] == "held" and "manual_mode" in m["reasons"]
    assert eng.sender.deliveries == []


def test_a2_supervised_a_clean_gap_list_is_sent_once_cited_in_the_borrowers_language(eng):
    supervised(eng)
    st = eng.open_case("C07")
    [m] = follow_ups(st)
    assert m["status"] == "sent" and m["sent_by"] == "dispatcher" and m["channel"] == "test_outbox"
    assert m["citations"] and m["generator"] == "template"
    assert m["text"] == st.visits[-1].message["text"]
    assert m["language"] == st.visits[-1].message["language_used"]
    assert [d["message_id"] for d in eng.sender.deliveries] == [m["message_id"]]


# ---------- A3-A6: anything waiting for an officer holds the message ----------

def test_a3_an_open_flag_holds_it(eng):
    supervised(eng)
    st = eng.open_case("C13")  # a name that differs across documents
    assert st.visits[-1].loan_file["flags"]
    assert follow_ups(st)[0]["status"] == "held" and "flag_open" in follow_ups(st)[0]["reasons"]
    assert eng.sender.deliveries == []


def _facts_and_msg(eng, **overrides):
    st = eng.open_case("C07")
    m = follow_ups(st)[0]
    out = autonomy.Outgoing(kind="gap_list", visit=1, generator="template", text=m["text"],
                            item_clauses=tuple((c,) for c in m["citations"]))
    facts = outbox.case_facts(st)
    return out, autonomy.CaseFacts(**{**facts.__dict__, **overrides})


def test_a4_instruction_like_text_in_a_document_holds_it(eng):
    # PR #5 turns instruction-like text in a document into a flag for the officer
    st = eng.open_case("C07")
    lf = dict(st.visits[-1].loan_file)
    lf["flags"] = [*lf["flags"], {"kind": "tamper", "check": "instruction_like_text", "clause": "POL-AGRI-3.4"}]
    visit = st.visits[-1].model_copy(update={"loan_file": lf})
    facts = outbox.case_facts(st.model_copy(update={"visits": (*st.visits[:-1], visit)}))
    m = follow_ups(st)[0]
    d = autonomy.decide("supervised", autonomy.Outgoing("gap_list", 1, "template", m["text"], ((m["citations"][0],),)),
                        facts, [], TEN_AM)
    assert not d.send and "flag_open" in d.reasons


@pytest.mark.parametrize("override, reason", [
    ({"replies_for_officer": 1}, "waiting_for_officer"),     # incl. a "not covered" answer passed to an officer
    ({"illegible_documents": 1}, "document_problem"),
    ({"officer_decision": "approved"}, "case_closed"),
    ({"officer_request_open": True}, "officer_request_open"),
    ({"opted_out": True}, "opted_out"),
])
def test_a5_a6_waiting_for_an_officer_or_a_closed_case_holds_it(eng, override, reason):
    out, facts = _facts_and_msg(eng, **override)
    d = autonomy.decide("supervised", out, facts, [], TEN_AM)
    assert not d.send and reason in d.reasons


def test_a6_no_reminder_once_an_officer_asked_for_more(eng):
    supervised(eng)
    cid = eng.open_case("C07").case_id
    st = eng.get(cid)
    eng.record_officer_view(cid, "test.officer")
    item = st.visits[-1].loan_file["document_matrix"][0]["item"]
    eng.record_officer_decision(cid, "test.officer", "more_info_requested", eng.get(cid).visits[-1].loan_file_sha256,
                                reason="need the clearance", items=[item])
    assert eng.queue_reminder(cid) is None


def test_a5_opt_out_words_are_recognised(eng):
    assert autonomy.opted_out("STOP po") and autonomy.opted_out("Hunong na") and not autonomy.opted_out("stopover")


# ---------- A7-A9: limits, hours, no duplicates ----------

def test_a7_one_message_a_day_and_three_reminders_per_visit(eng):
    supervised(eng)
    cid = eng.open_case("C07").case_id                       # day 1, 10:00: the gap list is sent
    eng.queue_reminder(cid)                                   # same day: held, daily limit
    assert eng.get(cid).outbox[-1]["reasons"] == ["daily_limit"]
    at(eng, TEN_AM + timedelta(days=1))                       # day 2: the held reminder goes out (reminder 1)
    assert eng.release_due(cid) is True
    for day in (2, 3):                                        # days 3-4: reminders 2 and 3
        at(eng, TEN_AM + timedelta(days=day))
        eng.queue_reminder(cid)
        assert eng.get(cid).outbox[-1]["status"] == "sent"
    at(eng, TEN_AM + timedelta(days=4))                       # a fourth reminder for this visit: held
    eng.queue_reminder(cid)
    assert "reminder_limit" in eng.get(cid).outbox[-1]["reasons"]
    assert eng.release_due(cid) is False                      # and it does not pass with time


def test_a8_never_at_night_and_released_in_the_morning(eng):
    supervised(eng)
    at(eng, datetime(2026, 12, 2, 21, 0, tzinfo=PH_TZ))
    cid = eng.open_case("C07").case_id
    assert eng.get(cid).outbox[0]["reasons"] == ["quiet_hours"] and eng.sender.deliveries == []
    at(eng, datetime(2026, 12, 3, 8, 30, tzinfo=PH_TZ))
    assert eng.release_due(cid) is True
    assert eng.get(cid).outbox[0]["status"] == "sent"


def test_a9_the_same_follow_up_twice_is_sent_once(eng):
    supervised(eng)
    cid = eng.open_case("C07").case_id
    at(eng, TEN_AM + timedelta(days=1))
    assert eng.queue_reminder(cid) is not None
    assert eng.queue_reminder(cid) is None                    # a retry the same day: nothing new
    assert len(eng.get(cid).outbox) == 2 and len(eng.sender.deliveries) == 2


# ---------- A10, A13, A15: what the text may be ----------

def _template_msg(eng):
    st = eng.open_case("C07")
    return st.case_id, dict(st.visits[-1].message), st.applicant


def test_a10_decision_wording_is_never_queued_or_sent(eng):
    supervised(eng)
    cid, msg, name = _template_msg(eng)
    sent_before = len(eng.sender.deliveries)
    msg["text"] = msg["text"] + "\nYour loan is approved."
    with pytest.raises(ce.DecisionGuardError):
        with eng._operation():
            eng._queue_follow_up(cid, 1, "reminder", msg, name)
    assert len(eng.sender.deliveries) == sent_before
    d = autonomy.decide("supervised", autonomy.Outgoing("reminder", 1, "template", "approved na po", (("POL-AGRI-1.1",),)),
                        autonomy.CaseFacts(), [], TEN_AM)
    assert "decision_wording" in d.reasons


def test_a13_id_and_account_numbers_are_masked_before_they_are_logged(eng):
    cid, msg, name = _template_msg(eng)
    msg["text"] = msg["text"] + "\nRef: account 1234 5678 9012"
    at(eng, TEN_AM + timedelta(days=1))
    with eng._operation():
        mid = eng._queue_follow_up(cid, 1, "reminder", msg, name)
    m = next(x for x in eng.get(cid).outbox if x["message_id"] == mid)
    assert "1234 5678 9012" not in m["text"] and not masking.has_unmasked_number(m["text"])


def test_a15_a_live_rewrite_never_leaves_the_app_its_template_does(eng):
    supervised(eng)
    cid, msg, name = _template_msg(eng)
    msg.update(generator="live:test", text="Hello po! (rewritten)")
    at(eng, TEN_AM + timedelta(days=1))
    with eng._operation():
        mid = eng._queue_follow_up(cid, 1, "reminder", msg, name)
    m = next(x for x in eng.get(cid).outbox if x["message_id"] == mid)
    items = [solution.MessageItem(**i) for i in msg["items"]]
    assert m["generator"] == "template" and "rewritten" not in m["text"]
    assert m["text"] == masking.mask_numbers(solution.render_template(m["language"], name, items))
    assert "live rewrite" in m["note"]


# ---------- A11, A12: the off switch and the sample ----------

def test_a11_the_off_switch_holds_the_next_message(eng, monkeypatch):
    supervised(eng)
    assert eng.open_case("C07").outbox[0]["status"] == "sent"
    eng.settings.set("all", "manual", "test.officer", "pause")
    assert "manual_mode" in eng.open_case("C07").outbox[0]["reasons"]
    supervised(eng)
    monkeypatch.setenv("AUTONOMY_DISABLED", "1")          # the stop switch beats any setting
    assert "manual_mode" in eng.open_case("C07").outbox[0]["reasons"]


def test_a12_one_message_marked_wrong_puts_everything_back_to_manual(eng):
    supervised(eng)
    st = eng.open_case("C07")
    eng.review_message(st.case_id, st.outbox[0]["message_id"], "test.officer", "wrong")
    assert eng.settings.mode_for(None) == "manual"
    last = eng.settings.entries()[-1]
    assert last["officer"] == "test.officer" and "marked wrong" in last["why"]
    review = [e for e in eng.events(st.case_id) if e.kind == "message_reviewed"]
    assert review and review[0].actor == "officer" and review[0].payload["verdict"] == "wrong"


def test_a12_only_messages_the_agent_sent_on_its_own_are_reviewed(eng):
    st = eng.open_case("C07")                               # manual: held
    with pytest.raises(ce.CaseConflictError):
        eng.review_message(st.case_id, st.outbox[0]["message_id"], "test.officer", "right")


# ---------- A14, A16: nothing else changes; retention ----------

def test_a14_the_loan_file_is_the_same_in_either_mode(eng):
    manual = eng.open_case("C07").visits[-1].loan_file
    supervised(eng)
    auto = eng.open_case("C07").visits[-1].loan_file
    for key in ("status", "document_matrix", "flags", "officer_decision"):
        assert manual[key] == auto[key]


def test_a16_retention_takes_the_follow_ups_with_the_case(eng, monkeypatch):
    supervised(eng)
    cid = eng.open_case("C07").case_id
    monkeypatch.setenv("CASE_RETENTION_DAYS", "30")
    assert cid in eng.purge_expired(now=datetime.now(PH_TZ) + timedelta(days=31))
    assert not eng.exists(cid)


# ---------- the rules on who may write what ----------

def test_only_the_dispatcher_queues_or_holds_and_it_writes_nothing_else(eng):
    cid = eng.open_case("C07").case_id
    with pytest.raises(ce.DecisionGuardError):
        with eng._operation():
            eng._append(cid, 1, "solution", "message_held", "x", [], {"message_id": "M1", "reasons": ["manual_mode"]})
    with pytest.raises(ce.DecisionGuardError):
        with eng._operation():
            eng._append(cid, 1, "dispatcher", "officer_decision", "x", [], {})


def test_an_officer_sends_and_cancels_held_messages_by_name(eng):
    a = eng.open_case("C07")
    st = eng.send_held(a.case_id, a.outbox[0]["message_id"], "test.officer")
    assert st.outbox[0]["status"] == "sent" and st.outbox[0]["sent_by"] == "test.officer"
    b = eng.open_case("C07")
    st = eng.cancel_message(b.case_id, b.outbox[0]["message_id"], "test.officer")
    assert st.outbox[0]["status"] == "cancelled" and st.outbox[0]["cancelled_by"] == "test.officer"
    with pytest.raises(ce.CaseConflictError):
        eng.send_held(b.case_id, b.outbox[0]["message_id"], "test.officer")  # cancelled: not held any more


def test_every_timeline_still_verifies(eng):
    supervised(eng)
    for sample in ("C01", "C07", "C13"):
        cid = eng.open_case(sample).case_id
        assert eng.verify(cid)[0]


def test_no_reminder_for_a_gap_list_the_borrower_never_got(eng):
    cid = eng.open_case("C07").case_id                    # manual: the gap list is held, not sent
    at(eng, TEN_AM + timedelta(days=1))
    assert eng.queue_reminder(cid) is None
    eng.send_held(cid, "M1", "test.officer")               # an officer sends it
    at(eng, TEN_AM + timedelta(days=2))
    assert eng.queue_reminder(cid) is not None             # now a reminder may follow (held: manual mode)
    assert eng.queue_reminder(cid) is None                 # and none stacks on it while it waits


def test_every_message_event_cites_the_policy_clauses_behind_the_message(eng):
    # Hard rule 5; found by check_case_engine.py, which first flagged message ids cited as sources
    supervised(eng)
    st = eng.open_case("C07")
    eng.review_message(st.case_id, "M1", "test.officer", "right")
    b = eng.open_case("C07")                                 # same day, new Case: sent too (its own daily count)
    eng.settings.set("all", "manual", "test.officer", "")
    c = eng.open_case("C07")
    eng.cancel_message(c.case_id, "M1", "test.officer")
    for cid in (st.case_id, b.case_id, c.case_id):
        msgs = [e for e in eng.events(cid) if e.kind.startswith("message_")]
        assert msgs
        for e in msgs:
            assert e.citations and all(solution.CLAUSE_RE.fullmatch(x) for x in e.citations), (e.kind, e.citations)


def test_a21_unreadable_settings_hold_everything_instead_of_breaking_the_case(eng):
    # Found on the fork's Vercel deploy: its database had not run migration 0004, the settings table was
    # missing, and every new case failed. A settings failure must fall back to manual, never to an error.
    class Broken(supervision.MemorySettings):
        def entries(self):
            raise RuntimeError('relation "autonomy_settings" does not exist')
    eng.settings = Broken()
    st = eng.open_case("C07")
    assert st.outbox[0]["status"] == "held" and "manual_mode" in st.outbox[0]["reasons"]
    assert eng.sender.deliveries == []
