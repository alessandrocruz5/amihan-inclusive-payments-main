"""Per-case metrics and the pilot summary, computed only from a case's audit log.

Nothing here is stored separately or estimated: each figure is replayed from the hash-chained
events, and each comes with the event numbers it was computed from (`evidence`), so a pilot report
can be traced back to the log like any other claim. Cases opened before a feature existed simply
have no value for it (None), never a guessed one.

What is measured (see DEFINITIONS for the exact wording shown to readers):
  time      time to a complete file, time to the officer's first look, officer review time
            (first look -> final decision, elapsed, not staff hours), agent processing time
  missing   borrower items asked for, resolved, still open; whether everything asked on the
  items     first visit was resolved by the first return visit (the "one visit" goal); return visits
  review    complete at first review; officer requests for more information (bounce-backs);
            chat replies and how many needed an officer
  agent     documents read versus reused, loop iterations, plans not followed

These are operational measures of the file-assembly process. None of them rates, ranks or scores a
borrower, and none of them is an input to any decision.
"""
from __future__ import annotations

import csv
import io
import statistics
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict

AGENT_MSG = "solution.compose_borrower_message"
OFFICER_REQ = "solution.compose_officer_request"
REPLY_ANSWER = "replies.answer"

DEFINITIONS = {
    "seconds_to_complete": "Seconds from case opened -> first loan file with nothing left for the borrower to bring.",
    "seconds_to_first_review": "Seconds from case opened -> first time a loan officer opened the loan file.",
    "officer_review_seconds": "Seconds from the officer's first look -> their approve or decline. Elapsed time, not staff time.",
    "seconds_to_decision": "Seconds from case opened -> the officer's approve or decline.",
    "agent_processing_ms": "Time RuriBot spent planning, reading, checking and writing, summed over loop iterations.",
    "visits": "Document submissions, including the first one.",
    "return_visits": "Visits after the first one.",
    "items_asked": "Distinct items the borrower was asked to bring, by RuriBot or by an officer.",
    "items_resolved": "Of those, items no longer asked for in the latest file.",
    "items_open": "Items the borrower is still asked to bring.",
    "first_visit_items_resolved_in_one_return": "Everything asked after the first visit was resolved by the first return "
                                                 "visit. Empty when nothing was asked or there is no return visit yet.",
    "complete_at_first_review": "The loan file an officer first opened had nothing left for the borrower, and no officer "
                                "later asked for more information. Empty until an officer opens the file.",
    "officer_requests": "Times an officer asked the borrower for more information (bounce-backs).",
    "replies": "Borrower chat replies.",
    "replies_for_officer": "Replies RuriBot passed to a loan officer instead of answering.",
    "documents_read": "Documents read (one model call each in live mode).",
    "documents_reused": "Documents not read again because an earlier, hash-verified reading was reused.",
    "iterations": "Agent loop iterations (plan -> act -> check).",
    "plans_not_followed": "Iterations where the run differed from its plan.",
    "model_calls": "Live model calls made for this case (document reads, borrower-message rewrites, reply readings). "
                   "Sidecar reads, reused readings and templates make none.",
    "input_tokens": "Input tokens over those calls, including cache reads and writes.",
    "output_tokens": "Output tokens over those calls.",
    "cost_usd": "Estimated model cost in USD: each call's tokens at the per-model prices in model_usage.py "
                "(an estimate, not an invoice). Zero for a case read only from sidecars.",
    "follow_ups_sent_on_their_own": "Borrower follow-ups the agent sent without an officer (supervised mode, every check passed). v1 sends to a test outbox.",
    "follow_ups_sent_by_an_officer": "Held follow-ups an officer then sent.",
    "follow_ups_held": "Follow-ups held for an officer at least once (then sent, cancelled or still waiting).",
    "follow_ups_marked_wrong": "Follow-ups the agent sent on its own that an officer, checking the daily sample, marked wrong.",
    "seconds_visit_to_first_follow_up": "Seconds from the first documents -> the first follow-up that left the app (by the agent or an officer).",
}


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class CaseMetrics(_Strict):
    case_id: str
    sample_case: str
    applicant: str
    status: str
    officer_decision: str
    opened_at: str
    seconds_to_complete: Optional[float]
    seconds_to_first_review: Optional[float]
    officer_review_seconds: Optional[float]
    seconds_to_decision: Optional[float]
    agent_processing_ms: Optional[int]
    visits: int
    return_visits: int
    items_asked: int
    items_resolved: int
    items_open: int
    first_visit_items_resolved_in_one_return: Optional[bool]
    complete_at_first_review: Optional[bool]
    officer_requests: int
    replies: int
    replies_for_officer: int
    documents_read: Optional[int]
    documents_reused: Optional[int]
    iterations: Optional[int]
    plans_not_followed: Optional[int]
    model_calls: int
    input_tokens: int
    output_tokens: int
    cost_usd: float
    unpriced_model_calls: int              # calls whose model has no price: their cost is not in cost_usd
    # supervised autonomy (ADR 0004, proposed): borrower follow-ups leaving the app
    follow_ups_sent_on_their_own: int = 0
    follow_ups_sent_by_an_officer: int = 0
    follow_ups_held: int = 0               # held at least once (then sent, cancelled or still waiting)
    follow_ups_marked_wrong: int = 0
    seconds_visit_to_first_follow_up: Optional[float] = None   # first documents to the first follow-up that left the app
    evidence: dict[str, tuple[int, ...]]   # metric -> event seqs it was computed from


def _t(at: str) -> datetime:
    return datetime.fromisoformat(at)


def _secs(a: str, b: str) -> float:
    return round((_t(b) - _t(a)).total_seconds(), 3)


def case_metrics(case_id: str, events: list[dict]) -> CaseMetrics:
    """events: the case's events as dicts (seq, at, visit, kind, source, payload), in log order."""
    if not events or events[0]["kind"] != "case_opened":
        raise KeyError(f"unknown case {case_id!r}")
    o = events[0]
    ev: dict[str, list[int]] = {}

    def cite(metric, *seqs):
        ev.setdefault(metric, []).extend(s for s in seqs if s is not None)

    status, decision = "open", "pending"
    complete_seq = first_view = decided = None
    lf_by_sha: dict[str, tuple[int, bool]] = {}   # loan file sha -> (seq, complete)
    visits = requests = 0
    asked: dict[str, int] = {}                     # item -> seq first asked
    visit_items: list[str] = []                    # agent items asked in the visit being processed
    open_agent: list[str] = []                     # after the latest loan file
    open_officer: list[str] = []                   # an officer request not yet answered
    asked_v1: Optional[set] = None
    open_after_v2: Optional[set] = None
    v2_seq = None
    replies = replies_officer = 0
    outcomes = []
    request_seqs = []
    calls = []
    for e in events:
        k, p, s = e["kind"], e["payload"], e["seq"]
        if k == "documents_submitted":
            visits += 1
            visit_items, open_officer = [], []
            cite("visits", s)
        elif k == "status_changed":
            status = p["to"]
        elif k == "borrower_message" and e["source"].startswith(AGENT_MSG):
            visit_items = [i["key"] for i in p["items"]]
            for i in visit_items:
                asked.setdefault(i, s)
        elif k == "borrower_message" and e["source"].startswith(OFFICER_REQ):
            open_officer = [i["key"] for i in p["items"]]
            for i in open_officer:
                asked.setdefault(i, s)
        elif k == "loan_file_assembled":
            open_agent = list(visit_items)
            complete = p["loan_file"].get("borrower_follow_up") is None
            lf_by_sha[p["loan_file_sha256"]] = (s, complete)
            if complete and complete_seq is None:
                complete_seq = s
            if e["visit"] == 1:
                asked_v1 = set(visit_items)
            elif e["visit"] == 2 and open_after_v2 is None:
                open_after_v2, v2_seq = set(visit_items), s
            visit_items = []
        elif k == "officer_viewed" and first_view is None:
            first_view = e
        elif k == "officer_decision":
            if p["decision"] == "more_info_requested":
                requests += 1
                request_seqs.append(s)
            elif decided is None:
                decision, decided = p["decision"], e
        elif k == "borrower_reply":
            replies += 1
            cite("replies", s)
        elif k == "reply_interpreted" and p.get("needs_officer"):
            replies_officer += 1
            cite("replies_for_officer", s)
        elif k == "plan_outcome":
            outcomes.append(e)
        elif k == "model_call":
            calls.append(e)
            for m in ("model_calls", "input_tokens", "output_tokens", "cost_usd"):
                cite(m, s)

    def at(seq):
        return next(x["at"] for x in events if x["seq"] == seq)

    # evidence only for figures that exist: a missing figure cites nothing
    h_complete = _secs(o["at"], at(complete_seq)) if complete_seq else None
    if h_complete is not None:
        cite("seconds_to_complete", o["seq"], complete_seq)
    h_review = _secs(o["at"], first_view["at"]) if first_view else None
    if h_review is not None:
        cite("seconds_to_first_review", o["seq"], first_view["seq"])
    review = _secs(first_view["at"], decided["at"]) if first_view and decided else None
    if review is not None:
        cite("officer_review_seconds", first_view["seq"], decided["seq"])
    h_decision = _secs(o["at"], decided["at"]) if decided else None
    if h_decision is not None:
        cite("seconds_to_decision", o["seq"], decided["seq"])

    still = set(open_agent) | set(open_officer)
    if asked:
        cite("items_asked", *sorted(set(asked.values())))
    one_return = None
    if asked_v1 and open_after_v2 is not None:
        one_return = not (asked_v1 & open_after_v2)
        cite("first_visit_items_resolved_in_one_return", v2_seq)
    first_review = None
    if first_view:
        seq, complete = lf_by_sha.get(first_view["payload"]["loan_file_sha256"], (None, False))
        first_review = complete and requests == 0
        cite("complete_at_first_review", first_view["seq"], seq, *request_seqs)
    if request_seqs:
        cite("officer_requests", *request_seqs)
    for o_ in outcomes:
        for m in ("agent_processing_ms", "documents_read", "documents_reused", "iterations"):
            cite(m, o_["seq"])

    def osum(field):
        return sum(x["payload"][field] for x in outcomes) if outcomes else None

    return CaseMetrics(
        case_id=case_id, sample_case=o["payload"]["sample_case"], applicant=o["payload"]["applicant"],
        status=status, officer_decision=decision, opened_at=o["at"],
        seconds_to_complete=h_complete, seconds_to_first_review=h_review, officer_review_seconds=review,
        seconds_to_decision=h_decision, agent_processing_ms=osum("elapsed_ms"),
        visits=visits, return_visits=max(visits - 1, 0), items_asked=len(asked),
        items_resolved=len(set(asked) - still), items_open=len(still),
        first_visit_items_resolved_in_one_return=one_return, complete_at_first_review=first_review,
        officer_requests=requests, replies=replies, replies_for_officer=replies_officer,
        documents_read=osum("reads"), documents_reused=osum("reused"),
        iterations=len(outcomes) if outcomes else None,
        plans_not_followed=sum(1 for x in outcomes if not x["payload"]["followed"]) if outcomes else None,
        model_calls=len(calls),
        input_tokens=sum(c["payload"]["input_tokens"] + c["payload"]["cache_creation_input_tokens"]
                         + c["payload"]["cache_read_input_tokens"] for c in calls),
        output_tokens=sum(c["payload"]["output_tokens"] for c in calls),
        cost_usd=round(sum(c["payload"]["cost_usd"] or 0 for c in calls), 6),
        unpriced_model_calls=sum(1 for c in calls if c["payload"]["cost_usd"] is None),
        evidence={k: tuple(dict.fromkeys(v)) for k, v in ev.items()},
        **_follow_ups(events, cite))


def _follow_ups(events: list[dict], cite) -> dict:
    sent = [e for e in events if e["kind"] == "message_sent"]
    auto = [e for e in sent if e["payload"]["sent_by"] == "dispatcher"]
    held = {e["payload"]["message_id"]: e["seq"] for e in events if e["kind"] == "message_held"}
    wrong = [e for e in events if e["kind"] == "message_reviewed" and e["payload"]["verdict"] == "wrong"]
    first_docs = next((e for e in events if e["kind"] == "documents_submitted"), None)
    cite("follow_ups_sent_on_their_own", *[e["seq"] for e in auto])
    cite("follow_ups_sent_by_an_officer", *[e["seq"] for e in sent if e not in auto])
    cite("follow_ups_held", *held.values())
    cite("follow_ups_marked_wrong", *[e["seq"] for e in wrong])
    first = None
    if sent and first_docs:
        cite("seconds_visit_to_first_follow_up", first_docs["seq"], sent[0]["seq"])
        first = _secs(first_docs["at"], sent[0]["at"])
    return {"follow_ups_sent_on_their_own": len(auto), "follow_ups_sent_by_an_officer": len(sent) - len(auto),
            "follow_ups_held": len(held), "follow_ups_marked_wrong": len(wrong),
            "seconds_visit_to_first_follow_up": first}


# ---------- pilot summary across cases ----------

def _median(xs):
    xs = [x for x in xs if x is not None]
    return round(statistics.median(xs), 3) if xs else None


def _rate(flags):
    flags = [f for f in flags if f is not None]
    return {"yes": sum(1 for f in flags if f), "of": len(flags),
            "rate": round(sum(1 for f in flags if f) / len(flags), 4) if flags else None}


def summary(cases: list[CaseMetrics]) -> dict:
    """Pilot summary. Rates say what they are out of ("of"), so a small sample is visible."""
    asked = sum(c.items_asked for c in cases)
    resolved = sum(c.items_resolved for c in cases)
    with_plans = [c for c in cases if c.iterations is not None]
    return {
        "cases": len(cases),
        "complete": sum(1 for c in cases if c.seconds_to_complete is not None),
        "reviewed": sum(1 for c in cases if c.seconds_to_first_review is not None),
        "decided": sum(1 for c in cases if c.officer_decision != "pending"),
        "median_seconds_to_complete": _median([c.seconds_to_complete for c in cases]),
        "median_seconds_to_first_review": _median([c.seconds_to_first_review for c in cases]),
        "median_officer_review_seconds": _median([c.officer_review_seconds for c in cases]),
        "median_seconds_to_decision": _median([c.seconds_to_decision for c in cases]),
        "complete_at_first_review": _rate([c.complete_at_first_review for c in cases]),
        "first_visit_items_resolved_in_one_return": _rate([c.first_visit_items_resolved_in_one_return for c in cases]),
        "items_asked": asked, "items_resolved": resolved,
        "item_resolution_rate": round(resolved / asked, 4) if asked else None,
        "mean_return_visits": round(statistics.mean(c.return_visits for c in cases), 4) if cases else None,
        "cases_with_officer_requests": _rate([c.officer_requests > 0 for c in cases if c.seconds_to_first_review is not None]),
        "replies": sum(c.replies for c in cases),
        "replies_for_officer": sum(c.replies_for_officer for c in cases),
        "documents_read": sum(c.documents_read or 0 for c in with_plans),
        "documents_reused": sum(c.documents_reused or 0 for c in with_plans),
        "median_agent_processing_ms": _median([c.agent_processing_ms for c in cases]),
        "plans_not_followed": sum(c.plans_not_followed or 0 for c in with_plans),
        "cases_without_plan_data": len(cases) - len(with_plans),
        "model_calls": sum(c.model_calls for c in cases),
        "cost_usd": round(sum(c.cost_usd for c in cases), 6),
        "mean_cost_usd_per_case": round(statistics.mean(c.cost_usd for c in cases), 6) if cases else None,
        "unpriced_model_calls": sum(c.unpriced_model_calls for c in cases),
        # supervised autonomy (ADR 0004, proposed)
        "follow_ups_sent_on_their_own": sum(c.follow_ups_sent_on_their_own for c in cases),
        "follow_ups_sent_by_an_officer": sum(c.follow_ups_sent_by_an_officer for c in cases),
        "follow_ups_held": sum(c.follow_ups_held for c in cases),
        "follow_ups_marked_wrong": sum(c.follow_ups_marked_wrong for c in cases),
        "median_seconds_visit_to_first_follow_up": _median([c.seconds_visit_to_first_follow_up for c in cases]),
    }


CSV_FIELDS = [f for f in CaseMetrics.model_fields if f != "evidence"]


def to_csv(cases: list[CaseMetrics]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(CSV_FIELDS)
    for c in cases:
        row = []
        for f in CSV_FIELDS:
            v = getattr(c, f)
            v = "" if v is None else str(v)
            if v[:1] in ("=", "+", "-", "@") and not v.lstrip("-").replace(".", "", 1).isdigit():
                v = "'" + v  # a spreadsheet must not run a cell as a formula
            row.append(v)
        w.writerow(row)
    return buf.getvalue()
