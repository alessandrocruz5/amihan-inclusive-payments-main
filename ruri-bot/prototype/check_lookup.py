"""Check the Lookup Layer (lookup.py) against samples_20/, offline. No server, no API key.

For every case in samples_20/cases.json:
  - borrower / application / financial-history lookups return EXACTLY the rows in
    core_banking.json (loaded here independently with plain json): same IDs, same field
    values, no extra fields, nothing for a borrower that is not on file
  - every citation is a real record ID belonging to that borrower
  - the record IDs that expected_20.json cites as evidence are what the lookups return
  - each lookup appends one timeline event
Plus policy checks: every clause in expected_20.json resolves, the checklist matches app.py,
keyword search finds the right clauses, and unknown IDs / products return nothing.

    .venv/Scripts/python check_lookup.py
"""
import json
import sys
from pathlib import Path

import _venv

_venv.ensure()

import yaml  # noqa: E402

import lookup  # noqa: E402

BASE = Path(__file__).parent
S = BASE / "samples_20"
RAW = json.loads((S / "core_banking.json").read_text())
CASES = json.loads((S / "cases.json").read_text())["cases"]
EXPECTED = json.loads((S / "expected_20.json").read_text())["cases"]
POLICY_RAW = yaml.safe_load((BASE / "policy.yaml").read_text())
PRODUCT = "agri_production_loan"

failures = []


def check(cond, what):
    if not cond:
        failures.append(what)
    return cond


def same_row(model, raw_row):
    """A returned record must equal its source row: same keys, same values."""
    dumped = model.model_dump(mode="json")
    return set(dumped) == set(raw_row) and all(dumped[k] == raw_row[k] for k in raw_row)


raw_by = {
    "borrowers": {r["borrower_id"]: r for r in RAW["borrowers"]},
    "applications": {r["application_id"]: r for r in RAW["applications"]},
    "deposits": {r["deposit_id"]: r for r in RAW["deposits"]},
    "loans": {r["loan_id"]: r for r in RAW["loans"]},
}
all_ids = set().union(*(set(v) for v in raw_by.values()))


# ---------- per-case core-banking lookups ----------

print(f"{'case':<5}{'borrower':<11}{'found':<7}{'deps':>5}{'loans':>6}{'avg inflow':>12}  application     events  result")
for case in CASES:
    cid, bid, aid = case["case_id"], case["borrower_id"], case["application_id"]
    exp = EXPECTED[cid]
    before = len(failures)
    t = lookup.Timeline(cid)

    if bid is None:  # walk-in: the expected flag is borrower_record_found, and lookups must not invent one
        check(any(f["check"] == "borrower_record_found" for f in exp["flags"]),
              f"{cid}: no borrower_id but no borrower_record_found flag expected")
        probe = lookup.lookup_borrower_profile(f"CIF-100{cid[1:]}", t)  # the ID it WOULD have had
        check(not probe.found and probe.record is None and probe.citations == (),
              f"{cid}: walk-in lookup returned data")
        fh = lookup.lookup_financial_history(f"CIF-100{cid[1:]}", timeline=t)
        check(not fh.found and fh.deposits == () and fh.loans == () and fh.summary is None,
              f"{cid}: walk-in financial history returned data")
        check(aid is None, f"{cid}: walk-in has an application_id")
        print(f"{cid:<5}{'(walk-in)':<11}{'no':<7}{0:>5}{0:>6}{'-':>12}  {'-':<16}{len(t.events):>6}  "
              f"{'OK' if len(failures) == before else 'FAIL'}")
        check(len(t.events) == 2, f"{cid}: expected 2 timeline events, got {len(t.events)}")
        continue

    b = lookup.lookup_borrower_profile(bid, t)
    check(b.found and b.citations == (bid,), f"{cid}: borrower {bid} not found / bad citation")
    check(b.found and same_row(b.record, raw_by["borrowers"][bid]), f"{cid}: borrower record differs from source")

    fh = lookup.lookup_financial_history(bid, timeline=t)
    raw_deps = sorted((r for r in RAW["deposits"] if r["borrower_id"] == bid), key=lambda r: r["month"])
    raw_loans = [r for r in RAW["loans"] if r["borrower_id"] == bid]
    check([d.deposit_id for d in fh.deposits] == [r["deposit_id"] for r in raw_deps], f"{cid}: deposit IDs differ")
    check({l.loan_id for l in fh.loans} == {r["loan_id"] for r in raw_loans}, f"{cid}: loan IDs differ")
    check(all(same_row(d, raw_by["deposits"][d.deposit_id]) for d in fh.deposits), f"{cid}: deposit row differs")
    check(all(same_row(l, raw_by["loans"][l.loan_id]) for l in fh.loans), f"{cid}: loan row differs")
    for c in fh.citations + fh.summary.citations:
        check(c in all_ids, f"{cid}: citation {c} is not a record ID")
        rec = next((v[c] for v in raw_by.values() if c in v), None)
        check(rec is not None and rec.get("borrower_id") == bid, f"{cid}: citation {c} belongs to another borrower")
    win = raw_deps[-6:]
    if win:
        check(fh.summary.avg_monthly_inflow == round(sum(r["inflow"] for r in win) / len(win), 2),
              f"{cid}: avg inflow differs from source")
    check(fh.summary.max_current_days_past_due ==
          max((r["current_days_past_due"] for r in raw_loans if r["status"] == "active"), default=0),
          f"{cid}: days past due differs from source")

    a = lookup.lookup_application(aid, t)
    check(a.found and same_row(a.record, raw_by["applications"][aid]) and a.record.borrower_id == bid,
          f"{cid}: application {aid} differs / wrong borrower")

    # The evidence IDs in the ground truth must be exactly what the lookups return.
    for f in exp["flags"]:
        ev = {e.split("#")[0] for e in f["evidence"]}
        if f["check"] in ("deposit_history", "income_plausibility"):
            deps = {e for e in ev if e.startswith("DEP-")}
            check(deps == {c for c in fh.summary.citations if c.startswith("DEP-")},
                  f"{cid}: {f['check']} evidence {sorted(deps)} != lookup window")
        if f["check"] == "no_past_due":
            check(ev == {l.loan_id for l in fh.loans if l.status == "active" and l.current_days_past_due > 30},
                  f"{cid}: no_past_due evidence differs from lookup")
        if f["check"] == "loan_amount_consistency":
            check(aid in ev, f"{cid}: loan_amount evidence does not cite {aid}")
        if f["check"] in ("membership_tenure", "name_consistency") and f["subject"].startswith("CIF-"):
            check(f["subject"] == bid, f"{cid}: flag cites {f['subject']}, lookup returned {bid}")

    check(len(t.events) == 3 and [e.seq for e in t.events] == [1, 2, 3]
          and all(e.case_id == cid and e.actor == "lookup" for e in t.events),
          f"{cid}: timeline events wrong")
    s = fh.summary
    print(f"{cid:<5}{bid:<11}{'yes':<7}{len(fh.deposits):>5}{len(fh.loans):>6}"
          f"{s.avg_monthly_inflow if s.avg_monthly_inflow is not None else '-':>12}  {aid:<16}{len(t.events):>6}  "
          f"{'OK' if len(failures) == before else 'FAIL'}")


# ---------- exact-match semantics ----------

for bad in ("cif-10001", " CIF-10001", "CIF-10001 ", "CIF-1000", "CIF-99999", "Ana Lim Santos"):
    r = lookup.lookup_borrower_profile(bad)
    check(not r.found and r.record is None and r.citations == (), f"non-exact borrower id {bad!r} matched")
check(not lookup.lookup_application("APP-2026-9999").found, "unknown application matched")
for bad in (None, "", 10001):
    try:
        lookup.lookup_borrower_profile(bad)
        failures.append(f"borrower_id {bad!r} accepted")
    except ValueError:
        pass
r = lookup.lookup_borrower_profile("CIF-10001")
try:
    r.record.full_name = "changed"  # results are frozen: callers cannot alter records
    failures.append("borrower record is mutable")
except Exception:
    pass
check(lookup.lookup_borrower_profile("CIF-10001").record.full_name == raw_by["borrowers"]["CIF-10001"]["full_name"],
      "record changed between lookups")


# ---------- policy ----------

pol_clauses = {r["clause"] for k in ("items", "cross_document_checks", "tamper_checks", "core_banking_checks")
               for r in POLICY_RAW[k]}
cited = set()
for cid, exp in EXPECTED.items():
    cited |= set(exp["gap_clauses"]) | set(exp["flag_clauses"])
    for f in exp["flags"]:
        r = lookup.lookup_policy_clause(f["clause"])
        check(r.found and r.rules[0].rule_id == f["check"], f"{cid}: clause {f['clause']} is not rule {f['check']}")
    for g in exp["gaps"]:
        r = lookup.lookup_policy_clause(g["clause"])
        check(r.found and r.rules[0].rule_id == g["item"] and r.rules[0].section == "checklist",
              f"{cid}: clause {g['clause']} is not checklist item {g['item']}")
check(cited <= pol_clauses, f"expected_20 cites unknown clauses {sorted(cited - pol_clauses)}")

all_rules = lookup.retrieve_policy_clauses(PRODUCT)
check({r.clause_id for r in all_rules.rules} == pol_clauses, "retrieve(no topics) does not return every clause")
check(set(all_rules.citations) == pol_clauses, "policy citations differ from clause IDs")

import app  # noqa: E402  (the v1 checker; imported only to compare its checklist)
cl = lookup.retrieve_checklist(PRODUCT)
check([(r.rule_id, r.clause_id) for r in cl.rules] == [(i["id"], i["clause"]) for i in app.POLICY],
      "checklist differs from app.py's POLICY")
check(all(r.params["accepts"] == i["accepts"] for r, i in zip(cl.rules, app.POLICY)), "checklist accepts differ")

searches = {
    "barangay clearance": "POL-AGRI-1.4",
    "address": "POL-AGRI-2.2",
    "loan amount": "POL-AGRI-2.4",
    "alteration editing": "POL-AGRI-3.1",
    "declared income deposits": "POL-AGRI-3.3",
    "past due": "POL-AGRI-4.4",
    "membership": "POL-AGRI-4.2",
}
for q, want in searches.items():
    r = lookup.retrieve_policy_clauses(PRODUCT, q)
    check(r.found and r.rules[0].clause_id == want,
          f"search {q!r}: top hit {r.rules[0].clause_id if r.found else None}, want {want}")
check(not lookup.retrieve_policy_clauses(PRODUCT, "crypto staking").found, "nonsense search matched a rule")
check(not lookup.retrieve_policy_clauses("housing_loan").found, "another product borrowed agri rules")
check(not lookup.retrieve_checklist("housing_loan").found, "another product got the agri checklist")
check(not lookup.lookup_policy_clause("POL-AGRI-9.9").found, "unknown clause matched")
t = lookup.Timeline("policy")
lookup.retrieve_policy_clauses(PRODUCT, ["expired id"], timeline=t)
check(len(t.events) == 1 and t.events[0].outputs["citations"], "policy lookup not logged with citations")

print(f"\npolicy v{all_rules.policy_version} sha256 {all_rules.policy_sha256[:12]}: {len(pol_clauses)} clauses, "
      f"{len(cited)} cited by expected_20.json; {len(searches)} keyword searches")
if failures:
    print(f"\nFAIL ({len(failures)}):")
    for f in failures:
        print("  " + f)
    sys.exit(1)
print(f"PASS: {len(CASES)} cases, every returned record and citation traces to core_banking.json / policy.yaml")
