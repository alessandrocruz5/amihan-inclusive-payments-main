"""Validation of the Plan step (planner.py) inside the case engine's loop, offline.

  first plan     all 20 cases: the plan lists every checklist need for the agent, reads every
                 file once, plans every policy check and the lookups the intake names; the run
                 follows it; the next move is "ask the borrower" exactly when a message was sent;
                 the open needs match the message items, officer flags and unchecked rules
  return visits  the 7 sample follow-ups: only the new files are read, every kept file is reused
                 (hash-verified), the plan is followed, and the borrower's needs resolve
  read savings   C10 over a reply and two return visits reads each file once
  cache tamper   a changed stored reading is not reused: the file is read again, plan followed
  deviations     a run that differs from its plan is reported, never silently accepted
  determinism    the same case planned twice gives the same plan
  guards         only actor "planner" writes plan events, and it writes nothing else
  citations      every plan and outcome citation resolves to a clause, intake field, file or reply

    python check_planner.py
"""
import json
import shutil
import sys
import tempfile
from datetime import date
from pathlib import Path

import _venv

_venv.ensure()

import case_engine  # noqa: E402
import case_store  # noqa: E402
import lookup  # noqa: E402
import planner  # noqa: E402
import process  # noqa: E402
import solution  # noqa: E402
from lookup import Timeline  # noqa: E402

BASE = Path(__file__).parent
S = BASE / "samples_20"
CASES = {c["case_id"]: c for c in json.loads((S / "cases.json").read_text())["cases"]}
FOLLOW = json.loads((S / "followups" / "followups.json").read_text())["cases"]
POL = lookup.policy()
RULES = POL.retrieve(POL.product).rules
CHECKLIST = [r.rule_id for r in RULES if r.section == "checklist"]
store_dir = Path(tempfile.mkdtemp(prefix="ruribot_plans_"))
store = case_store.scratch_store(store_dir)  # a fresh Postgres schema when DATABASE_URL is set, else files in store_dir
eng = case_engine.CaseEngine(store)
fails: list[str] = []
counts = {}


def fail(m):
    fails.append(m)


def resolves(c: str, st) -> bool:
    if solution.CLAUSE_RE.fullmatch(c):
        return POL.clause(c).found
    if c.startswith("cases.json#"):
        return c.split("#", 1)[1].split(".")[0] == st.sample_case
    if c in {r["reply_id"] for r in st.replies}:
        return True
    return c in {Path(f).name for v in st.visits for f in v.files} | {Path(f).name for f in st.files}


def check_citations(st):
    for e in eng.events(st.case_id):
        if e.kind in ("plan", "plan_outcome"):
            if not e.citations:
                fail(f"{st.sample_case}: {e.kind} event {e.seq} has no citations")
            for c in e.citations:
                if not resolves(c, st):
                    fail(f"{st.sample_case}: {e.kind} event {e.seq} cites {c}, which does not resolve")


# ---------- first plan, all 20 cases ----------
first_ok = 0
for cid, c in CASES.items():
    st = eng.open_case(cid)
    p, o = st.plans[0]["plan"], st.plans[0]["outcome"]
    tools = [(s["tool"], s["target"]) for s in p["steps"]]
    want_checks = ["completeness"] + [r.rule_id for sec in process.SECTION_ORDER for r in RULES if r.section == sec]
    lookups = [t for t, _ in tools if t.startswith("lookup_")]
    want_lookups = (["lookup_borrower_profile", "lookup_financial_history"] if c["borrower_id"] else []) + \
                   (["lookup_application"] if c["borrower_id"] and c["application_id"] else [])
    msg = st.visits[0].message
    v = st.visits[0]
    officer_flags = {f"{f['check']}:{f['subject']}" for f in v.loan_file["flags"] if f["check"] not in solution.BORROWER_CHECKS}
    nc = {"not_checked:" + e.source.split("check:", 1)[1] for e in eng.events(st.case_id)
          if e.kind == "check" and e.payload.get("result") == "not_checked"}
    got = {n["key"] for n in o["open_needs"]}
    want = ({i["key"] for i in msg["items"]} if msg else set()) | officer_flags | nc
    problems = []
    if p["trigger"] != "case_opened" or [n["key"] for n in p["needs"]] != CHECKLIST \
            or any(n["owner"] != "agent" for n in p["needs"]):
        problems.append("first plan needs are not the checklist, to verify")
    if [t for t, _ in tools if t in ("read_document", "reuse_extraction")] != ["read_document"] * len(c["files"]):
        problems.append("first plan does not read every file once")
    if [tg for t, tg in tools if t == "check"] != want_checks:
        problems.append("planned checks differ from policy")
    if lookups != want_lookups:
        problems.append(f"lookups {lookups} != {want_lookups}")
    if not o["followed"] or o["deviations"]:
        problems.append(f"plan not followed: {o['deviations']}")
    if o["next"] != ("ask_borrower" if msg else "hand_to_officer"):
        problems.append(f"next {o['next']} but message={bool(msg)}")
    if got != want:
        problems.append(f"open needs {sorted(got)} != {sorted(want)}")
    if o["reads"] != len(c["files"]) or o["reused"]:
        problems.append(f"reads {o['reads']}, reused {o['reused']}")
    check_citations(st)
    if problems:
        fail(f"{cid}: " + "; ".join(problems))
    else:
        first_ok += 1
counts["first"] = first_ok

# ---------- return visits ----------
fu_ok = 0
for cid, fu in FOLLOW.items():
    st = eng.open_case(cid)
    asked = {n["key"] for n in st.open_needs if n["owner"] == "borrower"}
    st = eng.submit_documents(st.case_id, [str(S / f) for f in fu["files"]])
    p, o = st.plans[-1]["plan"], st.plans[-1]["outcome"]
    reads = [s["target"] for s in p["steps"] if s["tool"] == "read_document"]
    reuse = [s["target"] for s in p["steps"] if s["tool"] == "reuse_extraction"]
    new = [Path(f).name for f in fu["files"]]
    kept = [n for n in st.visits[-1].files if n not in new]
    problems = []
    if p["trigger"] != "documents_submitted" or sorted(reads) != sorted(new) or sorted(reuse) != sorted(kept):
        problems.append(f"read {reads} reuse {reuse}")
    if not o["followed"]:
        problems.append(f"deviations {o['deviations']}")
    if not asked <= set(o["resolved"]) or o["next"] != "hand_to_officer" and st.status == "ready_for_review":
        problems.append(f"asked {sorted(asked)} resolved {o['resolved']} next {o['next']}")
    check_citations(st)
    if problems:
        fail(f"{cid}/visit2: " + "; ".join(problems))
    else:
        fu_ok += 1
counts["followups"] = fu_ok

# ---------- read savings: C10, reply + two return visits ----------
st = eng.open_case("C10")
st = eng.record_borrower_reply(st.case_id, "Dadalhin ko po bukas ang GCash statement.")
st = eng.submit_documents(st.case_id, [str(S / "followups/C10/05_gcash_statement_v2.png")])
st = eng.submit_documents(st.case_id, [str(S / "followups/C10/06_loan_application_v2.png")])
m = st.loop
naive = 4 + (1 + 5) + (1 + 6)  # before: every visit re-read every file, after reading new ones to classify them
savings_ok = (m["documents_read"] == 6 and m["documents_reused"] == 9 and m["iterations"] == 4
              and m["plans_not_followed"] == 0 and m["borrower_items_asked"] == m["borrower_items_resolved"] == 2
              and m["first_handed_to_officer_iteration"] == 4
              and [p["plan"]["trigger"] for p in st.plans] == ["case_opened", "borrower_reply", "documents_submitted",
                                                              "documents_submitted"])
if not savings_ok:
    fail(f"C10 loop metrics {m}")
check_citations(st)

# ---------- cache tamper: a changed stored reading is read again ----------
st = eng.open_case("C12")
# change one stored reading behind the engine's back, through the store's extraction cache
ext = next(e.payload for e in eng.events(st.case_id) if e.kind == "extraction" and e.payload.get("extraction_sha256"))
key = f"{ext['file_sha256']}_{ext['read_mode']}"
store.save_extraction(st.case_id, key, store.load_extraction(st.case_id, key).replace('"legible":true', '"legible":false', 1))
st = eng.submit_documents(st.case_id, [str(S / "followups/C12/04_barangay_clearance_v2.png")])
p, o = st.plans[-1]["plan"], st.plans[-1]["outcome"]
reread = [s for s in p["steps"] if s["tool"] == "read_document" and "changed" in s["why"]]
tamper_ok = len(reread) == 1 and o["followed"] and st.status == "ready_for_review" and eng.verify(st.case_id)[0]
if not tamper_ok:
    fail(f"cache tamper: reread {[s['target'] for s in reread]}, followed {o['followed']}, status {st.status}")

# ---------- deviations are reported ----------
intake = process.load_case("C03")
as_of = date.fromisoformat(json.loads((S / "cases.json").read_text())["as_of"])
files = [planner.FileInfo(path=f, name=Path(f).name, sha256="x", action="read", note="t") for f in intake.files]
plan = planner.plan_visit(1, "case_opened", intake, files, planner.initial_needs())
tl = Timeline("C03")
out = solution.run_case(intake, as_of, timeline=tl, known={intake.files[0]: process.read_document(Path(intake.files[0]), "offline")},
                        reused={intake.files[0]: {"reused_from_seq": 1, "reused_from_visit": 1}})
o = planner.review_visit(plan, tl.events, out.result, out.message, [], 0)
dev_ok = not o.followed and any("reused" in d for d in o.deviations) and any("read" in d for d in o.deviations)
bad_plan = plan.model_copy(update={"steps": plan.steps + (planner.PlanStep(n=99, tool="check", target="made_up_rule",
                                                                           condition=None, why="t", citations=()),)})
o2 = planner.review_visit(bad_plan, tl.events, out.result, out.message, [], 0)
dev_ok = dev_ok and any("made_up_rule" in d for d in o2.deviations)
if not dev_ok:
    fail(f"deviations not reported: {o.deviations} / {o2.deviations}")

# ---------- determinism ----------
a, b = eng.open_case("C15"), eng.open_case("C15")
det_ok = a.plans[0]["plan"] == b.plans[0]["plan"]
if not det_ok:
    fail("the same case gave two different plans")

# ---------- guards ----------
guard = {}
cid = a.case_id
n = len(eng.events(cid))
for name, fn in {
    "process writes a plan": lambda: eng._append(cid, 1, "process", "plan", "x", ["POL-AGRI-1.1"], {"x": 1}),
    "solution writes an outcome": lambda: eng._append(cid, 1, "solution", "plan_outcome", "x", ["POL-AGRI-1.1"], {"x": 1}),
    "planner writes a flag": lambda: eng._append(cid, 1, "planner", "flag", "x", ["POL-AGRI-1.1"], {"x": 1}),
    "planner writes a decision": lambda: eng._append(cid, 1, "planner", "officer_decision", "x", [], {
        "officer": "x", "decision": "approved", "reason": "", "items": [], "loan_file_sha256": "y", "status": "flagged"}),
    "decision wording in a plan": lambda: eng._append(cid, 1, "planner", "plan", "x", ["POL-AGRI-1.1"],
                                                      {"summary": "file approved"}),
}.items():
    try:
        fn()
        guard[name] = False
        fail(f"guard: {name} was written")
    except case_engine.DecisionGuardError:
        guard[name] = True
if len(eng.events(cid)) != n:
    fail("guard: a refused event changed the log")

# ---------- replay ----------
eng2 = case_engine.CaseEngine(store)
replay_ok = all(eng2.get(c["case_id"]) == eng.get(c["case_id"]) for c in eng.list_cases())
if not replay_ok:
    fail("replay gave a different state")

print(f"first plans                   {counts['first']}/{len(CASES)}  (needs, reads, lookups, checks, next move, open needs)")
print(f"return-visit plans            {counts['followups']}/{len(FOLLOW)}  (only new files read, kept files reused)")
print(f"C10 loop                      read {m['documents_read']}, reused {m['documents_reused']} (was {naive} reads); "
      f"{m['iterations']} iterations, borrower items {m['borrower_items_resolved']}/{m['borrower_items_asked']} resolved")
print(f"changed stored reading        {'re-read' if tamper_ok else 'NOT re-read'}")
print(f"deviations reported           {'yes' if dev_ok else 'NO'}")
print(f"plans deterministic           {'yes' if det_ok else 'NO'}")
print(f"planner guards                {sum(guard.values())}/{len(guard)}")
print(f"replay from disk              {'identical' if replay_ok else 'DIFFERENT'}")
shutil.rmtree(store_dir, ignore_errors=True)
if fails:
    print("\nFAIL:")
    for m in fails[:30]:
        print("  " + m)
    sys.exit(1)
print("\nPASS: every iteration is planned, followed, checked and logged")
