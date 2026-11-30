"""Validation of the review recommendations, offline.

  income rule   the income comparison reads as a prompt with a review threshold, never a "policy
                maximum"; `enabled: false` in policy.yaml switches it off (reported as not checked,
                no flag) without touching the cash-flow evidence note
  Higala        approve and decline need the officer's confirmation that they reviewed Higala's
                underwriting result; a refusal writes nothing; the confirmation is in the audit log;
                RuriBot output carries no score
  guided demo   the officer screen's guided demo (static/officer.html) uses the same case, reply and sample files
                as this script, and every claim its step captions make holds when the steps run

    python check_recommendations.py
"""
import json
import re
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
import process  # noqa: E402
import solution  # noqa: E402

BASE = Path(__file__).parent
S = BASE / "samples_20"
AS_OF = date.fromisoformat(json.loads((S / "cases.json").read_text())["as_of"])
fails: list[str] = []
results = {}


def check(name, ok, detail=""):
    results[name] = bool(ok)
    if not ok:
        fails.append(f"{name}{': ' + detail if detail else ''}")


# ---------- income rule: wording and switch ----------
res = process.process_case(process.load_case("C20"), as_of=AS_OF, reader="offline")
f = [x for x in res.flags if x.check == "income_plausibility"]
check("income flag worded as a prompt", f and "review threshold" in f[0].detail and "policy maximum" not in f[0].detail
      and "not a score" in f[0].detail and "ask how the borrower is paid" in f[0].detail, f[0].detail if f else "no flag")
rule = lookup.policy().clause("income_plausibility").rules[0]
check("income rule awaits policy-owner sign-off", rule.params.get("enabled") is True and rule.params.get("signoff") == "pending")

tmp = Path(tempfile.mkdtemp(prefix="ruribot_policy_"))
pol_off = tmp / "policy.yaml"
pol_off.write_text((BASE / "policy.yaml").read_text(encoding="utf-8").replace("    enabled: true\n", "    enabled: false\n", 1),
                   encoding="utf-8")
saved = lookup._policy
try:
    lookup._policy = lookup.Policy(pol_off)
    off = process.process_case(process.load_case("C20"), as_of=AS_OF, reader="offline")
    lf = solution.assemble_loan_file(off, process.load_case("C20"))
finally:
    lookup._policy = saved
    shutil.rmtree(tmp, ignore_errors=True)
nc = [n for n in off.not_checked if n.check == "income_plausibility"]
check("enabled: false switches the check off", not any(x.check == "income_plausibility" for x in off.flags)
      and nc and "switched off" in nc[0].reason)
check("switching it off keeps the cash-flow evidence note", len(lf.cash_flow_note) > 0)

# ---------- Higala handoff ----------
store_dir = Path(tempfile.mkdtemp(prefix="ruribot_reco_"))
store = case_store.scratch_store(store_dir)  # a fresh Postgres schema when DATABASE_URL is set, else files in store_dir
eng = case_engine.CaseEngine(store)
st = eng.open_case("C03")
eng.record_officer_view(st.case_id, "demo-officer")
sha = eng.get(st.case_id).visits[-1].loan_file_sha256
n = len(eng.events(st.case_id))
for dec, reason in (("approved", ""), ("declined", "x")):
    try:
        eng.record_officer_decision(st.case_id, "demo-officer", dec, sha, reason)
        fails.append(f"{dec} without the Higala confirmation was accepted")
    except ValueError as e:
        check(f"{dec} needs the Higala confirmation", "Higala" in str(e))
check("a refused decision writes nothing", len(eng.events(st.case_id)) == n)
st2 = eng.open_case("C12")
eng.record_officer_view(st2.case_id, "demo-officer")
st2 = eng.record_officer_decision(st2.case_id, "demo-officer", "more_info_requested",
                                  eng.get(st2.case_id).visits[-1].loan_file_sha256, "x", ["identity"])
check("a request for more info needs no Higala confirmation", st2.officer_actions[-1]["underwriting_reviewed"] is False)
st = eng.record_officer_decision(st.case_id, "demo-officer", "approved", sha, underwriting_reviewed=True)
ev = eng.events(st.case_id)[-1]
check("the confirmation is in the audit log", ev.kind == "officer_decision" and ev.payload["underwriting_reviewed"] is True
      and st.officer_decision == "approved" and eng.verify(st.case_id)[0])
lf_text = json.dumps(st.visits[-1].loan_file)
check("RuriBot's loan file carries no score", st.visits[-1].loan_file["officer_decision"] == "pending"
      and not re.search(r"\b(credit ?score|underwriting score|risk score|rating|grade)\b", lf_text, re.I))

# ---------- guided demo: same inputs as the UI, every caption claim holds ----------
html = (BASE / "static" / "officer.html").read_text(encoding="utf-8")
reply = re.search(r"const DEMO_REPLY = '([^']+)'", html).group(1)
uploads = re.findall(r"demoUpload\('C10', '([^']+)'\)", html)
check("demo uses C10's follow-up samples", uploads == ["05_gcash_statement_v2.png", "06_loan_application_v2.png"]
      and all((S / "followups" / "C10" / u).is_file() for u in uploads), str(uploads))

d = eng.open_case("C10", language="tl")
step1 = d.visits[-1].message
check("step 1: asks in Tagalog for the two missing items",
      step1 and step1["language_used"] == "tl" and [i["key"] for i in step1["items"]] == ["income_evidence", "application_form"]
      and d.plans[0]["plan"]["needs"].__len__() == 6 and d.plans[0]["outcome"]["reads"] == 4)
d = eng.record_borrower_reply(d.case_id, reply)
rd = d.replies[-1]["reading"]
check("step 2: income item linked, question passed to an officer",
      ("income_evidence", "will_bring") in {(l["item"], l["intent"]) for l in rd["links"]} and rd["needs_officer"]
      and not solution.DECISION_WORDS.search(d.replies[-1]["answer"]["text"]))
tmpup = Path(tempfile.mkdtemp(prefix="ruribot_demo_up_"))
p1 = tmpup / uploads[0]
shutil.copyfile(S / "followups" / "C10" / uploads[0], p1)  # an upload, as the browser sends it
d = eng.submit_documents(d.case_id, [str(p1)], upload_names=[uploads[0]])
o = d.plans[-1]["outcome"]
check("step 3: reuses four readings, reads one, asks again only for the form",
      o["reused"] == 4 and o["reads"] == 1 and "income_evidence" in o["resolved"]
      and [i["key"] for i in d.visits[-1].message["items"]] == ["application_form"])
p2 = tmpup / uploads[1]
shutil.copyfile(S / "followups" / "C10" / uploads[1], p2)
d = eng.submit_documents(d.case_id, [str(p2)], upload_names=[uploads[1]])
o = d.plans[-1]["outcome"]
officer_needs = {n["key"]: n for n in d.open_needs if n["owner"] == "officer"}
check("step 4: nothing left for the borrower; past-due flag and the question go to the officer",
      o["next"] == "hand_to_officer" and d.visits[-1].message is None
      and "no_past_due:LN-10010-02" in officer_needs and "R1" in officer_needs, str(list(officer_needs)))
check("step 5: the past-due flag points to manual passage MAN-AGRI-S5.4",
      officer_needs.get("no_past_due:LN-10010-02", {}).get("references", [None])[0] == "MAN-AGRI-S5.4")
eng.record_officer_view(d.case_id, "demo-officer")
sha = eng.get(d.case_id).visits[-1].loan_file_sha256
d = eng.record_officer_decision(d.case_id, "demo-officer", "approved", sha,
                                "Past-due loan restructured after the typhoon; agreement checked.", underwriting_reviewed=True)
m = eng.metrics(d.case_id)
check("step 6-8: decision closes the case; audit verifies; metrics replay",
      d.officer_decision == "approved" and eng.verify(d.case_id)[0] and m.return_visits == 2
      and m.items_asked == m.items_resolved == 2 and m.documents_reused == 9 and m.complete_at_first_review is True)
shutil.rmtree(tmpup, ignore_errors=True)
shutil.rmtree(store_dir, ignore_errors=True)

for k, v in results.items():
    print(f"{'ok ' if v else 'FAIL'}  {k}")
if fails:
    print("\nFAIL:")
    for m_ in fails:
        print("  " + m_)
    sys.exit(1)
print("\nPASS: income rule reframed and switchable, Higala handoff enforced, guided demo claims hold")
