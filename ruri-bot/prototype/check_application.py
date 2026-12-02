"""Validation of a borrower starting a Case by applying in chat (diagram: Borrower -> "Applies" -> 1 Plan), offline.

  engine      open_case(application_text=...) writes case_opened (opened_via borrower_chat), then
              application_received (actor borrower, the words as written, cited to the application
              record), then the usual first visit; the loop runs; the state replays it identically
  officer     a Case opened without a message is still "officer_screen" with no application event
  guards      only actor "borrower" writes application_received, only with the fixed shape; empty
              or over-long messages are refused and nothing is written; the borrower's own words are
              not scanned for decision wording (they are theirs), while agent events still are
  http        POST /v2/engine/cases with application_text returns the application and opened_via;
              the borrower's words come back beside, not inside, the scanned agent payload

    python check_application.py
"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

import _venv

_venv.ensure()

import case_engine  # noqa: E402
import case_store  # noqa: E402

store_dir = Path(tempfile.mkdtemp(prefix="ruribot_application_"))
store = case_store.scratch_store(store_dir)
eng = case_engine.CaseEngine(store)
fails: list[str] = []


def fail(m):
    fails.append(m)


def check(cond, m):
    if not cond:
        fail(m)


TEXT = "Magandang araw po. Sana ma-approve agad ang loan ko para sa palay."  # borrower's words may say "approve"

# --- engine: borrower applies in chat
st = eng.open_case("C01", application_text="  " + TEXT + "  ", channel="chat")
evs = eng.events(st.case_id)
kinds = [e.kind for e in evs]
check(kinds[:3] == ["case_opened", "application_received", "documents_submitted"],
      f"engine: event order {kinds[:3]}")
check(evs[0].payload.get("opened_via") == "borrower_chat", "engine: case_opened.opened_via")
app_ev = evs[1]
check(app_ev.actor == "borrower" and app_ev.source == "borrower.chat", "engine: application actor/source")
check(app_ev.payload == {"text": TEXT, "channel": "chat", "language": st.preferred_language},
      f"engine: application payload {app_ev.payload}")
check(app_ev.citations and app_ev.citations[0].endswith(".application_id"), "engine: application cited to the record")
check("plan" in kinds and "loan_file_assembled" in kinds, "engine: the agent loop ran on the first visit")
check(st.opened_via == "borrower_chat" and st.application and st.application["text"] == TEXT,
      "engine: state carries the application")
check(eng.get(st.case_id) == st, "engine: replay is identical")
ok, problems = eng.verify(st.case_id)
check(ok, f"engine: chain verifies {problems}")
check(st.officer_decision == "pending" and st.status in case_engine.CASE_STATUSES, "engine: no decision state")

# language chosen by the borrower is recorded
st_l = eng.open_case("C01", language="ceb", application_text="Gusto ko mo-apply.")
check(st_l.application["language"] == "ceb", "engine: chosen language recorded")

# --- officer-opened Case unchanged
st_o = eng.open_case("C01")
check(st_o.opened_via == "officer_screen" and st_o.application is None, "officer: opened_via / application")
check("application_received" not in [e.kind for e in eng.events(st_o.case_id)], "officer: no application event")

# --- guards
before = len(eng.list_cases())
for bad in ("", "   ", "x" * 1001):
    try:
        eng.open_case("C01", application_text=bad)
        fail(f"guards: accepted application text of length {len(bad)}")
    except ValueError:
        pass
check(len(eng.list_cases()) == before, "guards: a refused application writes no Case")
G = case_engine.DecisionGuardError
for actor, payload, why in [
    ("system", {"text": "hi", "channel": "chat", "language": "tl"}, "non-borrower actor"),
    ("solution", {"text": "hi", "channel": "chat", "language": "tl"}, "agent actor"),
    ("borrower", {"text": "hi", "channel": "chat"}, "missing key"),
    ("borrower", {"text": "hi", "channel": "chat", "language": "tl", "extra": 1}, "extra key"),
    ("borrower", {"text": "hi", "channel": "fax", "language": "tl"}, "bad channel"),
    ("borrower", {"text": "", "channel": "chat", "language": "tl"}, "empty text"),
]:
    try:
        eng._guard("application_received", payload, [], actor)
        fail(f"guards: accepted {why}")
    except G:
        pass
try:  # agent wording is still scanned
    eng._guard("borrower_message", {"text": "Your loan is approved"}, ["x"], "solution")
    fail("guards: agent decision wording not blocked")
except G:
    pass

# --- http
os.environ.setdefault("DEMO_OFFLINE", "1")
os.environ["CASE_STORE_DIR"] = str(store_dir / "http")
try:
    from fastapi.testclient import TestClient
    import app as app_mod
    c = TestClient(app_mod.app)
    r = c.post("/v2/engine/cases", json={"sample_case": "C01", "application_text": TEXT, "synthetic_ack": True})
    check(r.status_code == 201, f"http: status {r.status_code} {r.text[:200]}")
    if r.status_code == 201:
        j = r.json()
        check(j["case"]["opened_via"] == "borrower_chat", "http: opened_via")
        check(j["application"] and j["application"]["text"] == TEXT, "http: application returned as written")
        g = c.get("/v2/engine/cases/" + j["engine_case_id"]).json()
        check(g["application"]["text"] == TEXT, "http: application on reload")
    r = c.post("/v2/engine/cases", json={"sample_case": "C01", "application_text": "x" * 1001, "synthetic_ack": True})
    check(r.status_code == 422, f"http: over-long application {r.status_code}")
    r = c.post("/v2/engine/cases", json={"sample_case": "C01"})
    check(r.status_code == 201 and r.json()["application"] is None
          and r.json()["case"]["opened_via"] == "officer_screen", "http: officer-opened Case")
except ImportError as e:
    fail(f"http: {e}")

shutil.rmtree(store_dir, ignore_errors=True)
if fails:
    print("FAIL")
    for f in fails:
        print(" -", f)
    sys.exit(1)
print("PASS check_application: borrower applies in chat -> logged as written, loop runs, guards hold, officer flow unchanged")
