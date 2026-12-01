"""Where a borrower follow-up leaves the app (ADR 0004, proposed).

v1 has one sender, `TestOutbox`, which records the message and contacts nobody: no real borrower
is messaged until the pilot bank's compliance team clears real borrower data and the bank agrees
to automated messages (v2 adds an SMS sender behind its own go-ahead). Whether a message goes out
at all is decided in code by autonomy.decide(); the case engine writes every step on the Case
timeline (message_queued, message_sent, message_held, message_cancelled, message_reviewed).
"""
from __future__ import annotations

import threading
from dataclasses import dataclass
from datetime import datetime

import autonomy


@dataclass(frozen=True)
class Delivery:
    channel: str
    delivery_id: str


class Sender:
    channel = "none"

    def send(self, case_id: str, message_id: str, text: str, at: datetime) -> Delivery:
        raise NotImplementedError


class TestOutbox(Sender):
    """Records what would be sent; never contacts anyone. Kept in process memory only: the Case
    timeline is the lasting record of every message, and it follows the Case's retention."""
    channel = "test_outbox"
    __test__ = False  # not a pytest test class

    def __init__(self):
        self._lock = threading.Lock()
        self.deliveries: list[dict] = []

    def send(self, case_id: str, message_id: str, text: str, at: datetime) -> Delivery:
        with self._lock:
            n = len(self.deliveries) + 1
            self.deliveries.append({"case_id": case_id, "message_id": message_id, "text": text,
                                    "at": at.isoformat(timespec="seconds"), "delivery_id": f"test-{n}"})
        return Delivery(self.channel, f"test-{n}")


def case_facts(st) -> autonomy.CaseFacts:
    """What autonomy.decide() needs to know about a Case, from its replayed state (CaseState)."""
    last = st.visits[-1] if st.visits else None
    lf = last.loan_file if last else {}
    illegible = sum(1 for r in lf.get("document_matrix", [])
                    if r.get("status") == "problem" and "illegible" in (r.get("reason") or "").lower())
    return autonomy.CaseFacts(
        officer_decision=st.officer_decision, officer_request_open=st.open_request is not None,
        flags=len(lf.get("flags", [])), illegible_documents=illegible,
        replies_for_officer=st.replies_for_officer,
        opted_out=any(autonomy.opted_out(r.get("text", "")) for r in st.replies))
