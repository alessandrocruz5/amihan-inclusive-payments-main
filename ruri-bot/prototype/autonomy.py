"""Supervised autonomy for borrower follow-ups (ADR 0004, proposed): may this message leave the
app without an officer confirming it?

`decide()` is pure: it reads the policy (autonomy.yaml), the mode set by officers, a summary of the
Case and the messages already sent, and the time, and returns Send or Hold with every reason. It
never sends anything, and the model never calls it or writes its inputs (Hard rule 7). When in
doubt it holds: a held message waits for an officer, exactly as every message does today.
"""
from __future__ import annotations

import functools
import re
from dataclasses import dataclass, field
from datetime import datetime, time
from pathlib import Path
from typing import Literal, Optional

import yaml

from lookup import PH_TZ

POLICY_FILE = Path(__file__).parent / "autonomy.yaml"
ACTION = "borrower_follow_up"
MODES = ("manual", "supervised")
KINDS = ("gap_list", "reminder")

# Every reason a message is held. Plain words: they are logged on the Case timeline and shown to
# officers, and must never read like a decision on the loan.
HOLD_REASONS = {
    "manual_mode": "autonomy is set to manual: an officer sends each message",
    "not_template": "the text is not an approved template",
    "uncited_item": "an item in the message has no checklist clause",
    "decision_wording": "the text has decision wording",
    "case_closed": "an officer has recorded a decision on this case",
    "officer_request_open": "an officer asked the borrower for more and is waiting",
    "flag_open": "the loan file has a flag for an officer to check",
    "document_problem": "a document could not be read",
    "waiting_for_officer": "a borrower reply is waiting for an officer",
    "opted_out": "the borrower asked not to get messages",
    "daily_limit": "a message already went out on this case today",
    "reminder_limit": "the reminder limit for this visit is reached",
    "quiet_hours": "outside sending hours",
}

TIME_REASONS = {"quiet_hours", "daily_limit"}  # holds that pass with time: the reminder run tries them again


@functools.lru_cache(maxsize=4)
def _load(path: str) -> dict:
    return yaml.safe_load(Path(path).read_text())


@dataclass(frozen=True)
class Policy:
    default_mode: str
    per_day: int
    reminders_per_visit: int
    silent_days: int
    send_from: time
    send_until: time
    opt_out_words: tuple[str, ...]
    sample_share: float
    sample_min: int
    wrong_turns_off: bool


def policy(path: Path = POLICY_FILE) -> Policy:
    a = _load(str(path))["actions"][ACTION]
    lim, smp = a["limits"], a["sample"]
    if a["default_mode"] not in MODES:
        raise ValueError(f"default_mode must be one of {MODES}")
    return Policy(default_mode=a["default_mode"], per_day=int(lim["messages_per_case_per_day"]),
                  reminders_per_visit=int(lim["reminders_per_visit"]),
                  silent_days=int(lim.get("remind_after_silent_days", 3)),
                  send_from=time.fromisoformat(lim["send_from"]), send_until=time.fromisoformat(lim["send_until"]),
                  opt_out_words=tuple(w.lower() for w in a["opt_out_words"]),
                  sample_share=float(smp["share"]), sample_min=int(smp["min_per_day"]),
                  wrong_turns_off=bool(a["wrong_turns_off"]))


@dataclass(frozen=True)
class CaseFacts:
    """What decide() needs to know about the Case, computed by code from its timeline."""
    officer_decision: str = "pending"
    officer_request_open: bool = False
    flags: int = 0
    illegible_documents: int = 0
    replies_for_officer: int = 0
    opted_out: bool = False


@dataclass(frozen=True)
class Outgoing:
    """The message about to leave the app."""
    kind: Literal["gap_list", "reminder"]
    visit: int
    generator: str                    # "template" or "live:<model>"
    text: str
    item_clauses: tuple[tuple[str, ...], ...]   # the clauses behind each item


@dataclass(frozen=True)
class Sent:
    """A message that already left the app on this Case."""
    kind: str
    visit: int
    at: datetime


@dataclass(frozen=True)
class Decision:
    send: bool
    reasons: tuple[str, ...] = field(default_factory=tuple)

    @property
    def only_waiting_for_hours(self) -> bool:
        return self.reasons == ("quiet_hours",)


def opted_out(text: str, pol: Optional[Policy] = None) -> bool:
    words = (pol or policy()).opt_out_words
    t = " " + re.sub(r"[^a-zñ ]+", " ", (text or "").lower()) + " "
    return any(f" {w} " in t for w in words)


def in_sending_hours(now: datetime, pol: Optional[Policy] = None) -> bool:
    pol = pol or policy()
    local = now.astimezone(PH_TZ).time()
    return pol.send_from <= local < pol.send_until


def decide(mode: str, msg: Outgoing, case: CaseFacts, sent: list[Sent], now: datetime,
           pol: Optional[Policy] = None) -> Decision:
    """Send only when every check passes; otherwise hold, with every reason that applies."""
    import solution  # the same decision-word scan every agent text gets
    pol = pol or policy()
    if now.tzinfo is None:
        raise ValueError("now must carry a timezone")
    reasons = []
    if mode != "supervised":
        reasons.append("manual_mode")
    if msg.generator != "template":
        reasons.append("not_template")
    if not msg.item_clauses or any(not c for c in msg.item_clauses):
        reasons.append("uncited_item")
    if solution.DECISION_WORDS.search(msg.text or ""):
        reasons.append("decision_wording")
    if case.officer_decision != "pending":
        reasons.append("case_closed")
    if case.officer_request_open:
        reasons.append("officer_request_open")
    if case.flags:
        reasons.append("flag_open")
    if case.illegible_documents:
        reasons.append("document_problem")
    if case.replies_for_officer:
        reasons.append("waiting_for_officer")
    if case.opted_out:
        reasons.append("opted_out")
    today = now.astimezone(PH_TZ).date()
    if sum(1 for s in sent if s.at.astimezone(PH_TZ).date() == today) >= pol.per_day:
        reasons.append("daily_limit")
    if msg.kind == "reminder" and sum(1 for s in sent if s.kind == "reminder" and s.visit == msg.visit) >= pol.reminders_per_visit:
        reasons.append("reminder_limit")
    if not in_sending_hours(now, pol):
        reasons.append("quiet_hours")
    return Decision(send=not reasons, reasons=tuple(reasons))


def in_sample(message_id: str, pol: Optional[Policy] = None) -> bool:
    """Whether a message sent on its own is in the daily sample: a fixed share, chosen by a hash of
    its id, so the same message is always in or out (reproducible, not up to anyone)."""
    import hashlib
    pol = pol or policy()
    return int(hashlib.sha256(message_id.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF < pol.sample_share
