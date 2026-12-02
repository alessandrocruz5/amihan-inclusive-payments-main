"""Pilot metrics as a Google Sheets range: one header row and one row per Case.

Built from the same per-Case metrics as /v2/metrics.csv (metrics.py), so every figure still replays
from its Case timeline and carries its event numbers in the Case metrics view. The shared sheet is
for managers, so it holds process figures only: no applicant name, no document contents, no
evidence map, and no score or recommendation (CLAUDE.md guardrail 1).

The values are in the Google Sheets API shape (a list of rows, every cell text) so a connector or a
script can write them with a single call. Cells that start with = + - @ are prefixed with an
apostrophe so a spreadsheet never runs them as formulas.
"""
from __future__ import annotations

import metrics

SHEET_TITLE = "Pilot metrics"
RANGE = f"'{SHEET_TITLE}'!A1"
COLUMNS = [  # (column header, CaseMetrics field); order is the sheet's order
    ("Case", "case_id"),
    ("Sample case", "sample_case"),
    ("Status", "status"),
    ("Officer decision", "officer_decision"),
    ("Opened", "opened_at"),
    ("Seconds to complete file", "seconds_to_complete"),
    ("Seconds to first officer look", "seconds_to_first_review"),
    ("Seconds in officer review", "officer_review_seconds"),
    ("Agent processing (ms)", "agent_processing_ms"),
    ("Visits", "visits"),
    ("Return visits", "return_visits"),
    ("Items asked", "items_asked"),
    ("Items resolved", "items_resolved"),
    ("Items still open", "items_open"),
    ("Resolved in one return visit", "first_visit_items_resolved_in_one_return"),
    ("Complete at first review", "complete_at_first_review"),
    ("Officer requests for more info", "officer_requests"),
    ("Replies", "replies"),
    ("Replies passed to officer", "replies_for_officer"),
    ("Documents read", "documents_read"),
    ("Documents reused", "documents_reused"),
    ("Model calls", "model_calls"),
    ("Cost (USD, estimated)", "cost_usd"),
    ("Follow-ups sent by the agent", "follow_ups_sent_on_their_own"),
    ("Follow-ups sent by an officer", "follow_ups_sent_by_an_officer"),
    ("Follow-ups held for an officer", "follow_ups_held"),
    ("Follow-ups marked wrong", "follow_ups_marked_wrong"),
    ("Seconds to first follow-up", "seconds_visit_to_first_follow_up"),
]
HEADERS = [h for h, _ in COLUMNS]
FIELDS = [f for _, f in COLUMNS]
PROCESS_ONLY = not any(f in FIELDS for f in ("applicant", "evidence", "borrower_id", "application_id"))
assert PROCESS_ONLY, "the shared sheet must not carry names, IDs or evidence"


def _cell(v) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "yes" if v else "no"
    s = str(v)
    if s[:1] in ("=", "+", "-", "@") and not s.lstrip("-").replace(".", "", 1).isdigit():
        return "'" + s
    return s


def rows(cases: list[metrics.CaseMetrics]) -> list[list[str]]:
    """Header row, then one row per Case, every cell text."""
    out = [list(HEADERS)]
    for c in cases:
        data = c.model_dump(mode="json")
        out.append([_cell(data[f]) for f in FIELDS])
    return out


def payload(cases: list[metrics.CaseMetrics]) -> dict:
    """What a connector or script writes: the range and its values, plus what it holds."""
    return {"sheet": SHEET_TITLE, "range": RANGE, "values": rows(cases),
            "cases": len(cases), "synthetic": True,
            "note": "Process figures only. Each row replays from its Case timeline; no decision or score."}
