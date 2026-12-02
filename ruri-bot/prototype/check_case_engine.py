"""End-to-end validation of the Case Engine (case_engine.py), offline.

Part A drives the engine directly against a throwaway store:
  20 cases        status, gaps, flags and message match expected_20.json; every lookup,
                  extraction, check, gap, flag, status change, message and loan file is an event
                  with a timestamp, a source and resolvable citations; the hash chain verifies
  follow-ups      the 7 sample return visits reach their expected status
  multi-turn      3-visit scenarios: partial documents, an unreadable upload, a corrected form
  officer view    logged with who/which loan file; status and decision unchanged
  replay          a fresh engine on the same store rebuilds identical case states
  append-only     events are frozen, no update/delete API, and edits, deletions, truncation and
                  head tampering are all detected by verify()
  officer decide  a named officer records approved / declined / more_info_requested on the exact
                  loan file they opened; closed cases refuse visits and decisions; a request sends
                  the borrower a cited message and the next visit is re-checked before a decision
  no automated    agent-written decision events, decision statuses, decision wording, a decision
  decisions       on the view event, a non-pending loan file and any officer_decision not written
                  by actor "officer" are all refused, nothing written
Part B starts its own offline Uvicorn server (temp store, no API key) and runs the HTTP routes.

    python check_case_engine.py
"""
import http.cookiejar
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime
from pathlib import Path

import _venv

_venv.ensure()

import case_engine  # noqa: E402
import case_store  # noqa: E402
import lookup  # noqa: E402
import policy_search  # noqa: E402
import process  # noqa: E402
import solution  # noqa: E402

BASE = Path(__file__).parent
S = BASE / "samples_20"
EXP = json.loads((S / "expected_20.json").read_text())["cases"]
CASES = {c["case_id"]: c for c in json.loads((S / "cases.json").read_text())["cases"]}
FOLLOW = json.loads((S / "followups" / "followups.json").read_text())["cases"]
POL = lookup.policy()
fails: dict[str, list[str]] = {}
counts = {}


def fail(k, m):
    fails.setdefault(k, []).append(m)


def resolves(c: str, st: case_engine.CaseState) -> bool:
    if solution.CLAUSE_RE.fullmatch(c):
        return POL.clause(c).found
    if policy_search.corpus().passage(c):  # a manual or circular passage found by policy search
        return True
    target, _, field = c.partition("#")
    names = {Path(f).name for v in st.visits for f in v.files} | {Path(f).name for f in st.files}
    if target in names or (not field and target in names):
        return True
    if target == "cases.json" or target.startswith("cases.json"):
        return True if field.split(".")[0] == st.sample_case else False
    if not field and target.endswith(".png"):
        return target in names
    bid = st.borrower_id
    if target.startswith("CIF-"):
        return target == bid and lookup.lookup_borrower_profile(target).found
    if target.startswith("APP-"):
        a = lookup.lookup_application(target)
        return a.found and a.record.borrower_id == bid
    if bid and target.startswith(("DEP-", "LN-")):
        h = lookup.lookup_financial_history(bid)
        return target in {d.deposit_id for d in h.deposits} | {l.loan_id for l in h.loans}
    if target.startswith("C") and target[1:3].isdigit():  # loan file case id on officer_viewed
        return target == st.sample_case
    return False


def check_events(cid, eng, st, exp_flags=None, exp_gaps=None):
    evs = eng.events(st.case_id)
    ok, problems = eng.verify(st.case_id)
    if not ok:
        fail(cid, f"chain: {problems}")
    last = None
    for e in evs:
        t = datetime.fromisoformat(e.at)
        if last and t < last:
            fail(cid, f"event {e.seq} time goes backwards")
        last = t
        if not e.source:
            fail(cid, f"event {e.seq} has no source")
        if e.kind in ("gap", "flag", "borrower_message", "loan_file_assembled", "status_changed", "check") and not e.citations:
            fail(cid, f"{e.kind} event {e.seq} has no citations")
        for c in e.citations:
            if not resolves(c, st):
                fail(cid, f"{e.kind} event {e.seq} cites {c}, which does not resolve")
        if e.kind == "officer_decision":  # a person's decision: must be the officer's, never the agent's
            if e.actor != "officer" or not e.source.startswith("officer:"):
                fail(cid, f"officer_decision event {e.seq} not written by an officer")
            continue
        if e.kind == "borrower_reply":  # the borrower's own words, kept as written
            if e.actor != "borrower":
                fail(cid, f"borrower_reply event {e.seq} not written by the borrower")
            continue
        hit = solution.DECISION_WORDS.search(json.dumps(e.payload, ensure_ascii=False))
        if hit:
            fail(cid, f"decision wording {hit.group(0)!r} in event {e.seq}")
    kinds = [e.kind for e in evs]
    for k in ("case_opened", "documents_submitted", "lookup", "extraction", "check", "status_changed", "loan_file_assembled"):
        if k not in kinds:
            fail(cid, f"no {k} event")
    return evs


# ================= Part A: the engine =================

store_dir = Path(tempfile.mkdtemp(prefix="ruribot_cases_"))
store = case_store.scratch_store(store_dir)  # a fresh Postgres schema when DATABASE_URL is set, else files in store_dir
eng = case_engine.CaseEngine(store)
opened = {}
for cid in CASES:
    exp = EXP[cid]
    st = eng.open_case(cid)
    opened[cid] = st.case_id
    evs = check_events(cid, eng, st)
    v = st.visits[0]
    if st.status != exp["expected_status"]:
        fail(cid, f"status {st.status} != {exp['expected_status']}")
    if st.status_history != ((1, "open", exp["expected_status"]),):
        fail(cid, f"status history {st.status_history}")
    if {d["item"]: d["status"] for d in v.loan_file["document_matrix"]} != exp["checklist"]:
        fail(cid, "checklist differs")
    got_flags = {(e.payload["check"], e.payload["subject"]) for e in evs if e.kind == "flag"}
    if got_flags != {(f["check"], f["subject"]) for f in exp["flags"]}:
        fail(cid, f"flag events {sorted(got_flags)}")
    got_gaps = {(e.payload["item"], e.payload["status"]) for e in evs if e.kind == "gap"}
    if got_gaps != {(g["item"], g["status"]) for g in exp["gaps"]}:
        fail(cid, f"gap events {sorted(got_gaps)}")
    n_extract = sum(1 for e in evs if e.kind == "extraction")
    if n_extract != len(CASES[cid]["files"]):
        fail(cid, f"{n_extract} extraction events for {len(CASES[cid]['files'])} files")
    rules = [r for r in POL.retrieve(POL.product).rules if r.section != "checklist"]
    checks = {e.source for e in evs if e.kind == "check"}
    for r in rules:
        if f"process.check:{r.rule_id}" not in checks:
            fail(cid, f"no check event for {r.rule_id}")
    borrower_flags = [f for f in exp["flags"] if f["check"] in solution.BORROWER_CHECKS]
    has_msg = any(e.kind == "borrower_message" for e in evs)
    if has_msg != bool(exp["gaps"] or borrower_flags):
        fail(cid, f"borrower_message event present={has_msg}")
    lf_ev = [e for e in evs if e.kind == "loan_file_assembled"][-1]
    if lf_ev.payload["loan_file"]["officer_decision"] != "pending":
        fail(cid, "loan file not pending")
    if case_engine._sha(lf_ev.payload["loan_file"]) != lf_ev.payload["loan_file_sha256"]:
        fail(cid, "loan file hash mismatch")
counts["cases"] = sum(1 for c in CASES if c not in fails)

# ---- the 7 sample return visits ----
fu_ok = 0
for cid, fu in FOLLOW.items():
    st = eng.open_case(cid)
    st = eng.submit_documents(st.case_id, [str(S / f) for f in fu["files"]])
    check_events(f"{cid}/visit2", eng, st)
    if st.status != fu["expected_status_after"] or len(st.visits) != 2 or st.visits[-1].message is not None:
        fail(f"{cid}/visit2", f"status {st.status}, visits {len(st.visits)}, message {bool(st.visits[-1].message)}")
    else:
        fu_ok += 1
counts["followups"] = fu_ok

# ---- multi-turn scenarios ----
multi = []
# a) C10: income first, application later; the past-due flag stays for the officer
st = eng.open_case("C10")
st = eng.submit_documents(st.case_id, [str(S / "followups/C10/05_gcash_statement_v2.png")])
m2 = st.visits[-1].message
if st.status != "incomplete" or not m2 or [i["key"] for i in m2["items"]] != ["application_form"]:
    fail("multi/C10", f"visit 2: {st.status}, asks {[i['key'] for i in m2['items']] if m2 else None}")
st = eng.submit_documents(st.case_id, [str(S / "followups/C10/06_loan_application_v2.png")])
if st.status != "flagged" or st.visits[-1].message is not None:
    fail("multi/C10", f"visit 3: {st.status}")
if st.status_history != ((1, "open", "incomplete"), (3, "incomplete", "flagged")):
    fail("multi/C10", f"history {st.status_history}")
check_events("multi/C10", eng, st)
multi.append(("C10", " -> ".join(v.status for v in st.visits), "no_past_due stays for the officer"))

# b) C12: an unreadable upload first, then a copy of the corrected clearance from outside samples_20
tmpup = Path(tempfile.mkdtemp(prefix="ruribot_up_"))
junk = tmpup / "photo.png"
shutil.copyfile(BASE / "samples" / "06_unrelated_photo.png", junk)  # not a samples_20 image: no sidecar
good = tmpup / "IMG_2041.png"
shutil.copyfile(S / "followups/C12/04_barangay_clearance_v2.png", good)
st = eng.open_case("C12", language="ceb")
st = eng.submit_documents(st.case_id, [str(junk)], upload_names=["photo.png"])
v2 = st.visits[-1]
if st.status != "incomplete" or v2.superseded or not v2.message or "USA RA KA BISITA" not in v2.message["text"]:
    fail("multi/C12", f"visit 2 after unreadable upload: {st.status}, superseded {v2.superseded}")
st = eng.submit_documents(st.case_id, [str(good)], upload_names=["IMG_2041.png"])
stored = [f for f in st.files if "visit3_" in f]
if st.status != "ready_for_review" or st.visits[-1].superseded != ("04_barangay_clearance.png",) or not stored \
        or Path(stored[0]).is_file():  # uploads are read, never kept: no bytes after the visit
    fail("multi/C12", f"visit 3: {st.status}, superseded {st.visits[-1].superseded}, stored {stored}")
check_events("multi/C12", eng, st)
multi.append(("C12", " -> ".join(v.status for v in st.visits), "unreadable upload kept the gap open"))

# c) C14: flagged amount mismatch -> corrected form
st = eng.open_case("C14")
st = eng.submit_documents(st.case_id, [str(S / "followups/C14/06_loan_application_v2.png")])
if st.status_history != ((1, "open", "flagged"), (2, "flagged", "ready_for_review")):
    fail("multi/C14", f"history {st.status_history}")
check_events("multi/C14", eng, st)
multi.append(("C14", " -> ".join(v.status for v in st.visits), "amount corrected"))
counts["multi"] = sum(1 for k in ("multi/C10", "multi/C12", "multi/C14") if k not in fails)

# ---- officer view ----
cid = opened["C19"]
before = eng.get(cid)
after = eng.record_officer_view(cid, "demo-officer")
ev = eng.events(cid)[-1]
if not (ev.kind == "officer_viewed" and ev.actor == "officer" and ev.payload["officer"] == "demo-officer"
        and ev.payload["loan_file_sha256"] == before.visits[-1].loan_file_sha256
        and after.status == before.status and after.officer_decision == "pending" and len(after.officer_views) == 1):
    fail("officer", f"officer view event wrong: {ev}")
for bad in ("", "   ", "x" * 81):
    try:
        eng.record_officer_view(cid, bad)
        fail("officer", f"officer name {bad!r} accepted")
    except ValueError:
        pass

# ---- officer decisions (a person decides; the engine records it) ----
dec = {}


def refused(name, fn, exc=ValueError):
    """fn must raise exc and leave the log unchanged."""
    case = fn.__defaults__[0] if fn.__defaults__ else None
    n = len(eng.events(case)) if case else None
    try:
        fn()
        dec[name] = False
        fail("decision", f"{name}: accepted")
    except exc:
        dec[name] = case is None or len(eng.events(case)) == n
        if not dec[name]:
            fail("decision", f"{name}: refused but the log changed")


c19, c14, c12 = opened["C19"], opened["C14"], opened["C12"]
sha19 = eng.get(c19).visits[-1].loan_file_sha256
refused("decide without opening the file", lambda c=c19: eng.record_officer_decision(c, "other-officer", "approved", sha19, underwriting_reviewed=True))
refused("decide on a stale loan file", lambda c=c19: eng.record_officer_decision(c, "demo-officer", "approved", "0" * 64, underwriting_reviewed=True),
        case_engine.CaseConflictError)
refused("unknown decision", lambda c=c19: eng.record_officer_decision(c, "demo-officer", "maybe", sha19))
refused("decline without a reason", lambda c=c19: eng.record_officer_decision(c, "demo-officer", "declined", sha19, underwriting_reviewed=True))
refused("items on an approval", lambda c=c19: eng.record_officer_decision(c, "demo-officer", "approved", sha19, "ok", ["identity"], underwriting_reviewed=True))

# a flagged file: approving it needs the officer's reason
eng.record_officer_view(c14, "demo-officer")
sha14 = eng.get(c14).visits[-1].loan_file_sha256
refused("approve a flagged file without a reason", lambda c=c14: eng.record_officer_decision(c, "demo-officer", "approved", sha14, underwriting_reviewed=True))
st = eng.record_officer_decision(c14, "demo-officer", "approved", sha14, "Amount difference explained by the borrower in person.", underwriting_reviewed=True)
ev = eng.events(c14)[-1]
dec["approval recorded"] = (st.officer_decision == "approved" and st.status == "flagged"  # agent status untouched
                            and ev.kind == "officer_decision" and ev.actor == "officer" and ev.source == "officer:demo-officer"
                            and ev.payload["loan_file_sha256"] == sha14 and st.visits[-1].loan_file["officer_decision"] == "pending")
if not dec["approval recorded"]:
    fail("decision", f"approval event wrong: {ev}")
refused("decide on a closed case", lambda c=c14: eng.record_officer_decision(c, "demo-officer", "declined", sha14, "x", underwriting_reviewed=True),
        case_engine.CaseConflictError)
refused("return visit on a closed case", lambda c=c14: eng.submit_documents(c, [str(S / "followups/C14/06_loan_application_v2.png")]),
        case_engine.CaseConflictError)

# the loop: request more info -> borrower returns -> agent re-checks -> officer decides on the new file
eng.record_officer_view(c12, "demo-officer")
sha12 = eng.get(c12).visits[-1].loan_file_sha256
refused("request an unknown item", lambda c=c12: eng.record_officer_decision(c, "demo-officer", "more_info_requested", sha12, "x", ["selfie"]))
refused("request with no items", lambda c=c12: eng.record_officer_decision(c, "demo-officer", "more_info_requested", sha12, "x", []))
st = eng.record_officer_decision(c12, "demo-officer", "more_info_requested", sha12,
                                 "Clearance names a different person.", ["barangay_clearance", "identity"])
evs = eng.events(c12)
msg = evs[-1].payload
dec["request sends a cited message"] = (
    evs[-2].kind == "officer_decision" and evs[-1].kind == "borrower_message" and evs[-1].actor == "solution"
    and evs[-1].source.startswith(case_engine.OFFICER_REQUEST_SOURCE)
    and set(msg["citations"]) == {"POL-AGRI-1.4", "POL-AGRI-1.1"} and "Clearance names" not in msg["text"]
    and not solution.check_message_text(msg["text"], [solution.MessageItem(**i) for i in msg["items"]])
    and st.open_request and st.open_request["message"] == msg and st.officer_decision == "pending"
    and st.visits[-1].message != msg)  # the agent's own visit message is kept separately
if not dec["request sends a cited message"]:
    fail("decision", f"request: {evs[-2].kind}/{evs[-1].kind} {msg.get('citations')}")
refused("second request while one is open", lambda c=c12: eng.record_officer_decision(c, "demo-officer", "more_info_requested", sha12, "x", ["identity"]),
        case_engine.CaseConflictError)
st = eng.submit_documents(c12, [str(S / "followups/C12/04_barangay_clearance_v2.png")])
dec["borrower return clears the request"] = st.open_request is None and len(st.visits) == 2 and st.status == "ready_for_review"
if not dec["borrower return clears the request"]:
    fail("decision", f"after return visit: open_request {st.open_request}, {st.status}")
refused("decide on the pre-visit file", lambda c=c12: eng.record_officer_decision(c, "demo-officer", "approved", sha12, underwriting_reviewed=True),
        case_engine.CaseConflictError)
sha12b = st.visits[-1].loan_file_sha256
refused("decide before opening the new file", lambda c=c12: eng.record_officer_decision(c, "demo-officer", "approved", sha12b, underwriting_reviewed=True))
eng.record_officer_view(c12, "demo-officer")
refused("approve without confirming Higala's underwriting review", lambda c=c12: eng.record_officer_decision(c, "demo-officer", "approved", sha12b))
st = eng.record_officer_decision(c12, "demo-officer", "approved", sha12b, underwriting_reviewed=True)  # ready_for_review: reason optional
dec["loop closes with a decision"] = (st.officer_decision == "approved" and
                                      [a["decision"] for a in st.officer_actions] == ["more_info_requested", "approved"])
if not dec["loop closes with a decision"]:
    fail("decision", f"loop end: {st.officer_decision} {[a['decision'] for a in st.officer_actions]}")
for c in (c12, c14):
    check_events(f"decision/{c}", eng, eng.get(c))
counts["decision"] = sum(dec.values())

# ---- replay from disk ----
eng2 = case_engine.CaseEngine(store)
replay_ok = all(eng2.get(c["case_id"]) == eng.get(c["case_id"]) for c in eng.list_cases())
if not replay_ok:
    fail("replay", "a fresh engine rebuilt a different state")
if len(eng2.list_cases()) != len(CASES) + len(FOLLOW) + 3:
    fail("replay", f"{len(eng2.list_cases())} cases listed")

# ---- append-only and tamper evidence ----
e0 = eng.events(cid)[0]
try:
    e0.kind = "flag"
    fail("immutability", "events are mutable")
except Exception:
    pass
public = {m for m in dir(case_engine.CaseEngine) if not m.startswith("_")}
for bad in ("delete", "update", "edit", "remove", "decide", "approve", "decline", "set_status", "record_decision"):
    if any(bad in m for m in public):
        fail("immutability", f"engine exposes {bad}-like method")
# the one decision entry point is the officer's, and it takes the officer's name
if {m for m in public if "decision" in m} != {"record_officer_decision"}:
    fail("immutability", f"decision methods: {sorted(m for m in public if 'decision' in m)}")
tamper = {}


def tampered_copy(fn):
    # copy the Case's timeline (from whichever store is in use) into a throwaway file store, tamper
    # with the files there, and verify: verify_chain reads any store the same way
    cid_ = opened["C13"]
    dst_root = Path(tempfile.mkdtemp(prefix="ruribot_tamper_"))
    copy = case_store.FileCaseStore(dst_root)
    copy.create(cid_, {})
    for ev in store.events(cid_):
        copy.append(cid_, ev, expected_prev_hash=ev["prev_hash"])
    e = case_engine.CaseEngine(copy)
    fn(dst_root / cid_)
    return e.verify(cid_)


def edit(d):
    lines = (d / "events.jsonl").read_text(encoding="utf-8").splitlines()
    lines[4] = lines[4].replace('"found":true', '"found":false', 1) if '"found":true' in lines[4] else lines[4].replace("lookup", "lookuq", 1)
    (d / "events.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")


def delete(d):
    lines = (d / "events.jsonl").read_text(encoding="utf-8").splitlines()
    del lines[6]
    (d / "events.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")


def truncate(d):
    lines = (d / "events.jsonl").read_text(encoding="utf-8").splitlines()
    (d / "events.jsonl").write_text("\n".join(lines[:-2]) + "\n", encoding="utf-8")


def rehead(d):
    h = json.loads((d / "head.json").read_text())
    h["seq"] -= 1
    (d / "head.json").write_text(json.dumps(h))


for name, fn in (("edit an event", edit), ("delete an event", delete), ("truncate the tail", truncate), ("alter the head", rehead)):
    ok, probs = tampered_copy(fn)
    tamper[name] = not ok
    if ok:
        fail("tamper", f"{name} not detected")
counts["tamper"] = sum(tamper.values())

# ---- no automated decisions ----
guard = {}
n_before = len(eng.events(cid))
attempts = {
    "decision event kind": lambda: eng._append(cid, 1, "system", "decision", "test", [], {"result": "x"}),
    "approved status": lambda: eng._append(cid, 1, "system", "status_changed", "test", ["POL-AGRI-1.1"], {"from": "flagged", "to": "approved"}),
    "decision wording": lambda: eng._append(cid, 1, "solution", "borrower_message", "test", ["POL-AGRI-1.1"], {"text": "Your loan is approved."}),
    "decision on officer event": lambda: eng._append(cid, 1, "officer", "officer_viewed", "test", [], {"officer": "x", "loan_file_sha256": "y", "status": "flagged", "decision": "ok"}),
    "non-pending loan file": lambda: eng._append(cid, 1, "solution", "loan_file_assembled", "test", ["POL-AGRI-1.1"], {"loan_file": {"officer_decision": "signed off"}, "loan_file_sha256": "x", "status": "flagged"}),
    "credit score in a payload": lambda: eng._append(cid, 1, "process", "check", "test", ["POL-AGRI-3.3"], {"note": "credit score 720"}),
    "agent writes an officer decision": lambda: eng._append(cid, 1, "solution", "officer_decision", "test", [], {
        "officer": "x", "decision": "approved", "reason": "", "items": [], "loan_file_sha256": "y", "status": "flagged",
        "underwriting_reviewed": False}),
    "officer decision with extra fields": lambda: eng._append(cid, 1, "officer", "officer_decision", "officer:x", [], {
        "officer": "x", "decision": "approved", "reason": "", "items": [], "loan_file_sha256": "y", "status": "flagged",
        "underwriting_reviewed": True, "score": 1}),
    "officer decision outside the set": lambda: eng._append(cid, 1, "officer", "officer_decision", "officer:x", [], {
        "officer": "x", "decision": "conditionally ok", "reason": "", "items": [], "loan_file_sha256": "y", "status": "flagged",
        "underwriting_reviewed": False}),
    "officer writes an agent event": lambda: eng._append(cid, 1, "officer", "flag", "officer:x", ["POL-AGRI-1.1"], {"note": "x"}),
}
for name, fn in attempts.items():
    try:
        fn()
        guard[name] = False
        fail("guard", f"{name} was written")
    except case_engine.DecisionGuardError:
        guard[name] = True
if len(eng.events(cid)) != n_before or not eng.verify(cid)[0]:
    fail("guard", "a refused event changed the log")
if solution.LoanFile.model_fields["officer_decision"].annotation.__args__ != ("pending",):
    fail("guard", "the agent's LoanFile.officer_decision can hold something other than 'pending'")
f = case_engine.CaseState.model_fields.get("officer_decision")
if not f or f.annotation.__args__ != ("pending", "approved", "declined") or f.default != "pending":
    fail("guard", "CaseState.officer_decision must default to 'pending' and hold only an officer's final decision")
if set(case_engine.CASE_STATUSES) & {"approved", "declined", "rejected", "accepted"}:
    fail("guard", "a decision status exists")
counts["guard"] = sum(guard.values())
total_events = sum(len(eng.events(c["case_id"])) for c in eng.list_cases())


# ================= Part B: HTTP, against a real offline server =================

def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


api_store = Path(tempfile.mkdtemp(prefix="ruribot_api_cases_"))
port = free_port()
env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
env.update(DEMO_OFFLINE="1", CASE_STORE_DIR=str(api_store))
# officer routes need a signed-in officer (ADR 0003): a throwaway account in this run's temp folder
import officers  # noqa: E402
OFFICER_PW = uuid.uuid4().hex
# its own folder: the Postgres run checks that nothing is written to the Case folder api_store
env["OFFICERS_FILE"] = str(Path(tempfile.mkdtemp(prefix="ruribot_api_officers_")) / "officers.json")
officers.FileOfficerStore(env["OFFICERS_FILE"]).add("check.officer", officers.hash_password(OFFICER_PW))
OPENER = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
api_pg = None
if os.environ.get("DATABASE_URL"):  # the server gets its own fresh schema on the same Postgres server
    api_pg = case_store.scratch_store(api_store, "checkapi")
    env["DATABASE_URL"] = api_pg.url
server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app:app", "--port", str(port), "--log-level", "warning"],
                          cwd=BASE, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
URL = f"http://127.0.0.1:{port}"


def call(method, path, obj=None, form=None, files=None):
    headers, body = {}, None
    if obj is not None:
        body, headers = json.dumps(obj).encode(), {"Content-Type": "application/json"}
    elif form is not None or files:
        b = uuid.uuid4().hex
        parts = [f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in (form or {}).items()]
        for name, data in files or []:
            parts.append(f'--{b}\r\nContent-Disposition: form-data; name="files"; filename="{name}"\r\n'
                         f"Content-Type: application/octet-stream\r\n\r\n".encode() + data + b"\r\n")
        body, headers = b"".join(parts) + f"--{b}--\r\n".encode(), {"Content-Type": f"multipart/form-data; boundary={b}"}
    r = urllib.request.Request(URL + path, data=body, method=method, headers=headers)
    try:
        with OPENER.open(r, timeout=60) as resp:
            raw = resp.read()
            return resp.status, json.loads(raw) if raw else None, raw.decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        raw = e.read()
        return e.code, (json.loads(raw) if raw[:1] in (b"{", b"[") else None), raw.decode("utf-8", "replace")


api = []
try:
    for _ in range(60):
        try:
            if call("GET", "/status")[0] == 200:
                break
        except Exception:
            time.sleep(0.25)
    login = urllib.parse.urlencode({"username": "check.officer", "password": OFFICER_PW}).encode()
    OPENER.open(urllib.request.Request(URL + "/login", data=login, method="POST"), timeout=60).read()
    api.append(("officer signed in", call("GET", "/v2/queue")[0] == 200))
    code, j, raw = call("POST", "/v2/engine/cases", {"sample_case": "C12"})
    api.append(("open C12", code == 201 and j["status"] == "incomplete" and j["audit"]["verified"]
                and j["rounds"][0]["message"] is not None))
    eid = j["engine_case_id"] if code == 201 else "missing"
    code, j, raw = call("POST", f"/v2/engine/cases/{eid}/documents", form={"use_samples": "1"})
    api.append(("return visit (samples)", code == 200 and j["status"] == "ready_for_review" and len(j["rounds"]) == 2
                and j["status_history"] == [[1, "open", "incomplete"], [2, "incomplete", "ready_for_review"]]))
    code, j, raw = call("POST", f"/v2/engine/cases/{eid}/officer-view", {"officer": "demo-officer"})
    api.append(("officer view logged", code == 200 and j["officer_views"][0]["officer"] == "demo-officer"
                and j["officer_decision"] == "pending" and j["status"] == "ready_for_review"))
    code, j, raw = call("GET", f"/v2/engine/cases/{eid}/events")
    kinds = {e["kind"] for e in j["events"]} if code == 200 else set()
    api.append(("events + verify", code == 200 and j["verified"] and {"lookup", "extraction", "check", "flag", "gap",
                "status_changed", "borrower_message", "loan_file_assembled", "officer_viewed"} <= kinds))
    code, j, raw = call("GET", f"/v2/engine/cases/{eid}/events?kind=flag")
    api.append(("filter by kind", code == 200 and j["events"] and all(e["kind"] == "flag" for e in j["events"])))
    code, j, raw = call("GET", f"/v2/engine/cases/{eid}")
    api.append(("get replays", code == 200 and j["status"] == "ready_for_review" and len(j["officer_views"]) == 1))
    code, j, raw = call("POST", "/v2/engine/cases", {"sample_case": "C17", "language": "taglish"})
    e17 = j["engine_case_id"] if code == 201 else "missing"
    img = (S / "followups/C17/04_barangay_clearance_v2.png").read_bytes()
    code, j, raw = call("POST", f"/v2/engine/cases/{e17}/documents", form={"synthetic_ack": "1"}, files=[("clearance.png", img)])
    api.append(("upload copy of a sample", code == 200 and j["status"] == "ready_for_review"
                and j["rounds"][1]["new_files"][0].startswith("visit2_")))
    code, j, raw = call("GET", "/v2/engine/cases")
    api.append(("list cases", code == 200 and {c["case_id"] for c in j["cases"]} == {eid, e17}
                and all(c["officer_decision"] == "pending" for c in j["cases"])))
    api.append(("unknown case 404", call("GET", "/v2/engine/cases/C12-deadbeef")[0] == 404))
    api.append(("unknown sample 404", call("POST", "/v2/engine/cases", {"sample_case": "C99"})[0] == 404))
    api.append(("bad language 422", call("POST", "/v2/engine/cases", {"sample_case": "C01", "language": "fr"})[0] == 422))
    api.append(("empty visit 400", call("POST", f"/v2/engine/cases/{e17}/documents", form={})[0] == 400))
    api.append(("no officer name 400", call("POST", f"/v2/engine/cases/{eid}/officer-view", {"officer": " "})[0] == 400))
    code, j, raw = call("POST", "/v2/engine/cases", {"sample_case": "C01"})
    api.append(("no sample follow-up 400", call("POST", f"/v2/engine/cases/{j['engine_case_id']}/documents", form={"use_samples": "1"})[0] == 400))
    api.append(("v1 + stateless v2 still up", call("GET", "/v2/queue")[0] == 200 and
                call("POST", "/v2/cases/C12/evaluate", {})[0] == 200))
    page = OPENER.open(URL + "/").read().decode()
    api.append(("UI has audit view", 'id="view-audit"' in page and "/v2/engine/cases" in page))
    if api_pg is None:
        api.append(("store is the temp dir", any(api_store.iterdir()) and (api_store / ".gitignore").is_file()))
    else:
        api.append(("store is the scratch Postgres schema", bool(api_pg.list_case_ids()) and not any(api_store.iterdir())))

    # officer decisions over HTTP. eid: C12 after its return visit, ready for review, opened by demo-officer
    code, j, raw = call("GET", f"/v2/engine/cases/{eid}")
    sha = j["rounds"][-1]["loan_file_sha256"]
    api.append(("decision: unopened by this officer 400", call("POST", f"/v2/engine/cases/{eid}/officer-decision", {
        "officer": "someone-else", "decision": "approved", "loan_file_sha256": sha})[0] == 400))
    api.append(("decision: approve without Higala confirmation 400", call("POST", f"/v2/engine/cases/{eid}/officer-decision", {
        "officer": "demo-officer", "decision": "approved", "loan_file_sha256": sha})[0] == 400))
    api.append(("decision: stale file 409", call("POST", f"/v2/engine/cases/{eid}/officer-decision", {
        "officer": "demo-officer", "decision": "approved", "loan_file_sha256": "0" * 64})[0] == 409))
    api.append(("decision: unknown value 422", call("POST", f"/v2/engine/cases/{eid}/officer-decision", {
        "officer": "demo-officer", "decision": "auto", "loan_file_sha256": sha})[0] == 422))
    code, j, raw = call("POST", f"/v2/engine/cases/{eid}/officer-decision", {
        "officer": "demo-officer", "decision": "approved", "loan_file_sha256": sha, "underwriting_reviewed": True})
    api.append(("decision: approve recorded", code == 200 and j["officer_decision"] == "approved"
                and j["officer_actions"][-1]["officer"] == "demo-officer" and j["status"] == "ready_for_review"
                and all(r["loan_file"]["officer_decision"] == "pending" for r in j["rounds"]) and j["audit"]["verified"]))
    api.append(("decision: closed case refuses visits 409",
                call("POST", f"/v2/engine/cases/{eid}/documents", form={"use_samples": "1"})[0] == 409))
    api.append(("decision: closed case refuses decisions 409", call("POST", f"/v2/engine/cases/{eid}/officer-decision", {
        "officer": "demo-officer", "decision": "declined", "loan_file_sha256": sha, "reason": "x",
        "underwriting_reviewed": True})[0] == 409))
    code, j, raw = call("POST", "/v2/engine/cases", {"sample_case": "C17", "language": "taglish"})
    e17b = j["engine_case_id"]
    j = call("POST", f"/v2/engine/cases/{e17b}/officer-view", {"officer": "demo-officer"})[1]
    code, j, raw = call("POST", f"/v2/engine/cases/{e17b}/officer-decision", {
        "officer": "demo-officer", "decision": "more_info_requested", "loan_file_sha256": j["rounds"][-1]["loan_file_sha256"],
        "reason": "Need a newer clearance.", "items": ["barangay_clearance"]})
    req_msg = (j or {}).get("open_request", {}) or {}
    api.append(("decision: request more info sends a cited message", code == 200 and j["officer_decision"] == "pending"
                and req_msg.get("message") and "[POL-AGRI-1.4]" in req_msg["message"]["text"]
                and req_msg["message"]["language_used"] == "taglish" and "newer clearance" not in req_msg["message"]["text"]))
    code, j, raw = call("GET", "/v2/engine/cases")
    rows = {c["case_id"]: c for c in j["cases"]} if code == 200 else {}
    api.append(("decision: list shows officer decisions", rows.get(eid, {}).get("officer_decision") == "approved"
                and rows.get(e17b, {}).get("more_info_requested") is True))
    code, j, raw = call("GET", f"/v2/engine/cases/{eid}/events?kind=officer_decision")
    api.append(("decision: in the audit log", code == 200 and j["verified"] and len(j["events"]) == 1
                and j["events"][0]["actor"] == "officer"))
    page = OPENER.open(URL + "/").read().decode()
    api.append(("UI has officer actions", 'id="actCard"' in page and "/officer-decision" in page))

    # borrower chat replies over HTTP (e17b: C17 with an open officer request for the clearance)
    code, j, raw = call("POST", f"/v2/engine/cases/{e17b}/replies", {"text": "Dadalhin ko po bukas ang bagong clearance.", "synthetic_ack": True})
    r = (j or {}).get("replies", [{}])[-1]
    api.append(("reply: read and answered", code == 200 and r.get("reply_id") == "R1"
                and [(l["item"], l["intent"]) for l in r["reading"]["links"]] == [("barangay_clearance", "will_bring")]
                and "POL-AGRI-1.4" in r["answer"]["citations"] and r["answer"]["language_used"] == "taglish"
                and j["status"] == "incomplete" and len(j["rounds"]) == 1))  # a reply changes no status or file
    code, j, raw = call("POST", f"/v2/engine/cases/{e17b}/replies", {"text": "Approved na po ba?", "synthetic_ack": True})
    api.append(("reply: borrower's own words returned, routed to officer", code == 200
                and j["replies"][-1]["text"] == "Approved na po ba?" and j["replies"][-1]["reading"]["needs_officer"]
                and j["replies_for_officer"] == 1))
    api.append(("reply: empty 400", call("POST", f"/v2/engine/cases/{e17b}/replies", {"text": "  ", "synthetic_ack": True})[0] == 400))
    api.append(("reply: bad channel 422", call("POST", f"/v2/engine/cases/{e17b}/replies", {"text": "hi", "channel": "fax", "synthetic_ack": True})[0] == 422))
    code, j, raw = call("GET", f"/v2/engine/cases/{e17b}/events?kind=borrower_reply")
    api.append(("reply: in the audit log", code == 200 and j["verified"] and len(j["events"]) == 2
                and all(e["actor"] == "borrower" for e in j["events"])))
    borrower_page = OPENER.open(URL + "/borrower").read().decode()
    api.append(("UI has the reply box", 'id="replyBox"' in borrower_page and "/replies" in borrower_page))
    code, j, raw = call("GET", f"/v2/engine/cases/{eid}")
    api.append(("plan: every iteration planned and followed", code == 200 and len(j["plans"]) == 2
                and [p["plan"]["trigger"] for p in j["plans"]] == ["case_opened", "documents_submitted"]
                and all(p["outcome"]["followed"] for p in j["plans"]) and j["loop"]["documents_reused"] > 0
                and 'id="loopCard"' in page))
    code, j, raw = call("GET", f"/v2/engine/cases/{eid}/metrics")
    api.append(("metrics: per case", code == 200 and j["complete_at_first_review"] is True
                and j["first_visit_items_resolved_in_one_return"] is True and j["officer_decision"] == "approved"
                and j["return_visits"] == 1 and j["evidence"]["seconds_to_complete"] and "definitions" in j))
    code, j, raw = call("GET", "/v2/metrics")
    listed = call("GET", "/v2/engine/cases")[1]["cases"]
    api.append(("metrics: pilot summary", code == 200 and j["summary"]["cases"] == len(listed) == len(j["cases"])
                and j["synthetic"] is True))
    with OPENER.open(URL + "/v2/metrics.csv") as resp:
        body = resp.read().decode()
        api.append(("metrics: CSV export", resp.headers["Content-Type"].startswith("text/csv")
                    and body.startswith("case_id,") and len(body.strip().splitlines()) == len(listed) + 1))
    api.append(("metrics: UI tab", 'id="view-metrics"' in page and "/v2/metrics" in page))

    # policy search
    code, j, raw = call("GET", "/v2/policy/search?q=tenant%20farmer%20without%20land%20title")
    api.append(("policy: search", code == 200 and j["found"] and j["hits"][0]["passage_id"] == "MAN-AGRI-S2.2"))
    code, j, raw = call("GET", "/v2/policy/search?q=basketball%20schedule")
    api.append(("policy: off-topic finds nothing", code == 200 and j["found"] is False and j["hits"] == []))
    api.append(("policy: empty query 400", call("GET", "/v2/policy/search?q=%20")[0] == 400))
    code, j, raw = call("GET", "/v2/policy/passages/MAN-AGRI-S5.4")
    api.append(("policy: passage", code == 200 and j["synthetic"] is True and "30 days" in j["text"]))
    api.append(("policy: unknown passage 404", call("GET", "/v2/policy/passages/MAN-AGRI-S9.9")[0] == 404))
    code, j, raw = call("GET", "/v2/policy/sources")
    api.append(("policy: sources", code == 200 and [d["doc_id"] for d in j["documents"]] == ["MAN-AGRI"]))
    code, j, raw = call("POST", f"/v2/engine/cases/{e17b}/policy-search", {"officer": "demo-officer", "q": "expired ID"})
    logged = call("GET", f"/v2/engine/cases/{e17b}/events?kind=officer_search")[1]
    api.append(("policy: officer search logged", code == 200 and j["hits"][0]["passage_id"] == "MAN-AGRI-S2.1"
                and logged["verified"] and len(logged["events"]) == 1 and logged["events"][0]["payload"]["query"] == "expired ID"))
    code, j, raw = call("GET", f"/v2/engine/cases/{e17b}")
    api.append(("policy: needs carry passage ids, no passage text", code == 200
                and any(n["references"] for n in j["open_needs"]) and "barangay hall" not in raw))
    api.append(("policy: UI card", 'id="polCard"' in page and "/v2/policy/" in page))
finally:
    if os.name == "nt":  # the venv python.exe is a launcher with a child process: stop the whole tree
        subprocess.run(["taskkill", "/PID", str(server.pid), "/T", "/F"], capture_output=True)
    else:
        server.terminate()
    server.wait(10)
for name, ok in api:
    if not ok:
        fail("api", name)


# ================= report =================

print(f"20 synthetic cases            {counts['cases']}/20 match expected_20.json, chain verified")
print(f"sample return visits          {counts['followups']}/{len(FOLLOW)} reach the expected status")
print(f"3-visit scenarios             {counts['multi']}/3")
for c, path, note in multi:
    print(f"  {c}: {path}  ({note})")
print(f"replay from disk              {'identical' if replay_ok else 'DIFFERENT'} for {len(eng.list_cases())} cases")
print(f"tampering detected            {counts['tamper']}/4  ({', '.join(k for k, v in tamper.items() if v)})")
print(f"officer decisions             {counts['decision']}/{len(dec)}  (approve, request more info -> return visit -> approve, refusals)")
print(f"automated decisions refused   {counts['guard']}/{len(attempts)}  ({', '.join(k for k, v in guard.items() if v)})")
print(f"audit events written          {total_events} across {len(eng.list_cases())} cases")
print(f"HTTP checks                   {sum(ok for _, ok in api)}/{len(api)}")
for k in (store_dir, tmpup, api_store):
    shutil.rmtree(k, ignore_errors=True)
if fails:
    print("\nFAIL:")
    for k, ms in fails.items():
        for m in ms[:6]:
            print(f"  {k}: {m}")
    sys.exit(1)
print("\nPASS: stateful cases, append-only audit log, no automated decisions")
