"""Validation of per-case metrics and the pilot summary (metrics.py), offline.

  exact       hand-built event logs with fixed timestamps give exact durations, item counts, the
              one-return-visit result, complete-at-first-review and the events behind each figure
  missing     figures that cannot be known yet are empty (None) and cite nothing
  summary     rates say what they are out of; medians skip empty figures
  csv         one row per case; a cell that would run as a spreadsheet formula is neutralised
  engine      real flows (C03 complete at once, C12 fixed in one return visit, C19 sent back by an
              officer) give the expected figures, every evidence event exists in the log, and a
              fresh engine replays identical metrics

    python check_metrics.py
"""
import csv
import io
import shutil
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import _venv

_venv.ensure()

import case_engine  # noqa: E402
import case_store  # noqa: E402
import metrics  # noqa: E402

S = Path(__file__).parent / "samples_20"
fails: list[str] = []


def fail(m):
    fails.append(m)


def expect(name, got, want):
    if got != want:
        fail(f"{name}: got {got!r}, want {want!r}")


T0 = datetime(2026, 11, 2, 8, 0, tzinfo=timezone(timedelta(hours=8)))


class Log:
    """Builds a minimal event log with controlled times."""

    def __init__(self, applicant="Ana Reyes"):
        self.events, self.visit = [], 0
        self.add(0, "case_opened", "case_engine.open_case", {"sample_case": "CX", "applicant": applicant})

    def add(self, hours, kind, source, payload, visit=None):
        self.events.append({"seq": len(self.events) + 1, "at": (T0 + timedelta(hours=hours)).isoformat(),
                            "visit": visit or max(self.visit, 1), "kind": kind, "source": source, "payload": payload})
        return len(self.events)

    def visit_(self, hours, items, sha, status):
        self.visit += 1
        self.add(hours, "documents_submitted", "borrower.upload", {"files": [], "superseded": []})
        if items:
            self.add(hours, "borrower_message", "solution.compose_borrower_message[template]",
                     {"items": [{"key": k} for k in items]})
        self.add(hours, "status_changed", "case_engine", {"from": "x", "to": status})
        return self.add(hours, "loan_file_assembled", "solution.assemble_loan_file",
                        {"loan_file_sha256": sha, "loan_file": {"borrower_follow_up": {"items": len(items)} if items else None}})

    def outcome(self, hours, reads, reused, ms, followed=True):
        return self.add(hours, "plan_outcome", "planner.review_visit",
                        {"reads": reads, "reused": reused, "elapsed_ms": ms, "followed": followed})


# ---------- A: two return visits, then complete; approved at first review ----------
a = Log()
a.visit_(0, ["income_evidence", "application_form"], "sha1", "incomplete")
a.outcome(0, 6, 0, 500)
a.visit_(48, ["application_form"], "sha2", "incomplete")      # only one of the two fixed on the first return
a.outcome(48, 1, 6, 200)
lf3 = a.visit_(72, [], "sha3", "ready_for_review")            # complete 72 h after opening
a.outcome(72, 1, 7, 300)
view = a.add(73, "officer_viewed", "officer:o", {"officer": "o", "loan_file_sha256": "sha3", "status": "ready_for_review"})
dec = a.add(74.5, "officer_decision", "officer:o", {"decision": "approved", "officer": "o", "reason": "", "items": [],
                                                    "loan_file_sha256": "sha3", "status": "ready_for_review"})
m = metrics.case_metrics("CX-a", a.events)
expect("A seconds_to_complete", m.seconds_to_complete, 72 * 3600)
expect("A seconds_to_first_review", m.seconds_to_first_review, 73 * 3600)
expect("A officer_review_seconds", m.officer_review_seconds, 1.5 * 3600)
expect("A seconds_to_decision", m.seconds_to_decision, 74.5 * 3600)
expect("A visits", (m.visits, m.return_visits), (3, 2))
expect("A items", (m.items_asked, m.items_resolved, m.items_open), (2, 2, 0))
expect("A one return", m.first_visit_items_resolved_in_one_return, False)
expect("A complete at first review", m.complete_at_first_review, True)
expect("A decision", (m.officer_decision, m.status, m.officer_requests), ("approved", "ready_for_review", 0))
expect("A agent", (m.documents_read, m.documents_reused, m.agent_processing_ms, m.iterations, m.plans_not_followed),
       (8, 13, 1000, 3, 0))
expect("A evidence complete", m.evidence["seconds_to_complete"], (1, lf3))
expect("A evidence review", m.evidence["officer_review_seconds"], (view, dec))
expect("A evidence first review", m.evidence["complete_at_first_review"], (view, lf3))

# ---------- B: complete at once, officer sends it back, borrower fixes it ----------
b = Log()
lf1 = b.visit_(0, [], "s1", "ready_for_review")
view = b.add(2, "officer_viewed", "officer:o", {"officer": "o", "loan_file_sha256": "s1", "status": "ready_for_review"})
req = b.add(3, "officer_decision", "officer:o", {"decision": "more_info_requested", "officer": "o", "reason": "x",
                                                 "items": ["farmer_registration"], "loan_file_sha256": "s1", "status": "ready_for_review"})
b.add(3, "borrower_message", "solution.compose_officer_request[template]", {"items": [{"key": "farmer_registration"}]})
mid = metrics.case_metrics("CX-b", b.events)
expect("B while waiting", (mid.items_asked, mid.items_resolved, mid.items_open), (1, 0, 1))
b.add(5, "borrower_reply", "borrower.chat", {"reply_id": "R1", "text": "x", "channel": "chat"})
b.add(5, "reply_interpreted", "replies.interpret[keywords]", {"needs_officer": True})
b.visit_(30, [], "s2", "ready_for_review")
m = metrics.case_metrics("CX-b", b.events)
expect("B seconds_to_complete", m.seconds_to_complete, 0)
expect("B complete at first review", m.complete_at_first_review, False)       # an officer had to ask for more
expect("B requests", (m.officer_requests, m.evidence["officer_requests"]), (1, (req,)))
expect("B items after return", (m.items_asked, m.items_resolved, m.items_open), (1, 1, 0))
expect("B one return", m.first_visit_items_resolved_in_one_return, None)       # nothing asked after visit 1
expect("B replies", (m.replies, m.replies_for_officer), (1, 1))
expect("B no decision yet", (m.officer_decision, m.seconds_to_decision, m.officer_review_seconds), ("pending", None, None))
expect("B no plan data", (m.iterations, m.documents_read, m.agent_processing_ms), (None, None, None))
for k in ("seconds_to_decision", "officer_review_seconds", "agent_processing_ms"):
    if k in m.evidence:
        fail(f"B: {k} is empty but cites {m.evidence[k]}")

# ---------- C: incomplete, never reviewed ----------
c = Log(applicant="=HYPERLINK(\"http://x\")")
c.visit_(0, ["identity"], "c1", "incomplete")
m_c = metrics.case_metrics("CX-c", c.events)
expect("C empty figures", (m_c.seconds_to_complete, m_c.seconds_to_first_review, m_c.complete_at_first_review,
                           m_c.first_visit_items_resolved_in_one_return), (None, None, None, None))
expect("C items", (m_c.items_asked, m_c.items_open), (1, 1))

# ---------- summary and CSV ----------
ma, mb = metrics.case_metrics("CX-a", a.events), metrics.case_metrics("CX-b", b.events)
s = metrics.summary([ma, mb, m_c])
expect("summary counts", (s["cases"], s["complete"], s["reviewed"], s["decided"]), (3, 2, 2, 1))
expect("summary median complete", s["median_seconds_to_complete"], 36 * 3600)
expect("summary first review", s["complete_at_first_review"], {"yes": 1, "of": 2, "rate": 0.5})
expect("summary one return", s["first_visit_items_resolved_in_one_return"], {"yes": 0, "of": 1, "rate": 0.0})
expect("summary items", (s["items_asked"], s["items_resolved"], s["item_resolution_rate"]), (4, 3, 0.75))
expect("summary bounce-backs", s["cases_with_officer_requests"], {"yes": 1, "of": 2, "rate": 0.5})
expect("summary no plan data", s["cases_without_plan_data"], 2)
rows = list(csv.reader(io.StringIO(metrics.to_csv([ma, mb, m_c]))))
expect("csv shape", (len(rows), rows[0][:3]), (4, ["case_id", "sample_case", "applicant"]))
expect("csv formula neutralised", rows[3][2][:2], "'=")
expect("csv empty is blank", rows[3][rows[0].index("seconds_to_complete")], "")

# ---------- engine: real flows ----------
store_dir = Path(tempfile.mkdtemp(prefix="ruribot_metrics_"))
store = case_store.scratch_store(store_dir)  # a fresh Postgres schema when DATABASE_URL is set, else files in store_dir
eng = case_engine.CaseEngine(store)
x = eng.open_case("C03")
eng.record_officer_view(x.case_id, "o")
eng.record_officer_decision(x.case_id, "o", "approved", eng.get(x.case_id).visits[-1].loan_file_sha256, underwriting_reviewed=True)
y = eng.open_case("C12")
eng.submit_documents(y.case_id, [str(S / "followups/C12/04_barangay_clearance_v2.png")])
eng.record_officer_view(y.case_id, "o")
eng.record_officer_decision(y.case_id, "o", "approved", eng.get(y.case_id).visits[-1].loan_file_sha256, underwriting_reviewed=True)
z = eng.open_case("C19")
eng.record_officer_view(z.case_id, "o")
eng.record_officer_decision(z.case_id, "o", "more_info_requested", eng.get(z.case_id).visits[-1].loan_file_sha256,
                            "clearer copy", ["barangay_clearance"])
mx, my, mz = (eng.metrics(v.case_id) for v in (x, y, z))
expect("C03", (mx.complete_at_first_review, mx.items_asked, mx.return_visits, mx.officer_decision, mx.documents_read),
       (True, 0, 0, "approved", 6))
expect("C12", (my.first_visit_items_resolved_in_one_return, my.items_asked, my.items_resolved, my.complete_at_first_review,
               my.documents_read, my.documents_reused), (True, 1, 1, True, 7, 5))
expect("C19", (mz.complete_at_first_review, mz.officer_requests, mz.items_open, mz.officer_decision), (False, 1, 1, "pending"))
for mm in (mx, my, mz):
    seqs = {e.seq for e in eng.events(mm.case_id)}
    for k, v in mm.evidence.items():
        if not set(v) <= seqs:
            fail(f"{mm.sample_case}: {k} cites events {v} not in the log")
    for k in ("seconds_to_complete", "seconds_to_first_review", "officer_review_seconds"):
        val = getattr(mm, k)
        if val is not None and val < 0:
            fail(f"{mm.sample_case}: {k} is negative")
eng2 = case_engine.CaseEngine(store)
expect("replay", [eng2.metrics(v.case_id) for v in (x, y, z)], [mx, my, mz])
expect("all_metrics", len(eng.all_metrics()), 3)
shutil.rmtree(store_dir, ignore_errors=True)

print(f"exact scenarios, summary, csv, engine flows: {'all as expected' if not fails else str(len(fails)) + ' problem(s)'}")
if fails:
    print("\nFAIL:")
    for f in fails:
        print("  " + f)
    sys.exit(1)
print("PASS: per-case metrics replay from the audit log, cite their events, and summarise for the pilot")
