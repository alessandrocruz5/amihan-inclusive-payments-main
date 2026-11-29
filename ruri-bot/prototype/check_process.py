"""Validate the Process Layer (process.py) on all 20 cases in samples_20/, offline.

Always uses the offline sidecar reader, so it is deterministic and costs nothing, even when
ANTHROPIC_API_KEY is set. "Today" is the as_of date the dataset was generated for.

Per case, compared with expected_20.json:
  status, checklist statuses, gaps (item, status, file, reason code), unrecognised files,
  flags (check + subject), every expected evidence citation present, clause lists
Per case, compared with independent sources:
  completeness statuses == app.evaluate (the v1 checker)
  every flag/gap clause resolves in policy.yaml to the same rule
  every evidence citation resolves to a real document field or a real core-banking record
  no decision language; status is never a decision; a timeline event for every step
Across the set:
  altered-document recall must be 100%: every document whose sidecar carries tamper
  indicators (read straight from disk) gets a visual_alteration flag
  assembly accuracy (cases fully matching) must be 20/20 for this check to pass

    python check_process.py            # from ruri-bot/prototype, or with any path to it
"""
import json
import sys
import time
from datetime import date
from pathlib import Path

import _venv

_venv.ensure()

import app  # noqa: E402
import lookup  # noqa: E402
import process  # noqa: E402

BASE = Path(__file__).parent
S = BASE / "samples_20"
EXP = json.loads((S / "expected_20.json").read_text())
AS_OF = date.fromisoformat(EXP["as_of"])
CASES = json.loads((S / "cases.json").read_text())["cases"]
POL = lookup.policy()


def resolve(citation: str, case_files: dict, result) -> bool:
    """Does this citation point at something real and non-empty?"""
    target, _, field = citation.partition("#")
    if target in case_files:  # a document field
        doc = next(d for d in result.documents if d.file == target)
        value = process.get_field(doc, field)
        return value not in (None, "", [])
    if target == "cases.json":  # an intake field, e.g. cases.json#C11.borrower_id
        entry = next((c for c in CASES if c["case_id"] == field.split(".")[0]), None)
        return entry is not None and entry["case_id"] == result.case_id and field.split(".")[1] in entry
    rec = lookup.lookup_borrower_profile(target) if target.startswith("CIF-") else None
    if rec is not None:
        return rec.found and (not field or getattr(rec.record, field, None) is not None)
    if target.startswith("APP-"):
        a = lookup.lookup_application(target)
        return a.found and (not field or getattr(a.record, field, None) is not None)
    return target in result.record_citations  # deposit / loan IDs from this case's lookups


rows, failures, timings = [], {}, []
altered_total = altered_flagged = 0
flags_expected = flags_matched = 0

for case in CASES:
    cid = case["case_id"]
    exp = EXP["cases"][cid]
    intake = process.load_case(cid)
    tl = lookup.Timeline(cid)
    t0 = time.perf_counter()
    res = process.process_case(intake, as_of=AS_OF, reader="offline", timeline=tl)
    timings.append(time.perf_counter() - t0)
    errs = []

    # vs expected_20.json
    if res.status != exp["expected_status"]:
        errs.append(f"status {res.status} != {exp['expected_status']}")
    got_cl = {r.item: r.status for r in res.checklist}
    if got_cl != exp["checklist"]:
        errs.append(f"checklist {got_cl} != {exp['checklist']}")
    got_gaps = {(g.item, g.status, g.file, g.reason_code) for g in res.gaps}
    want_gaps = {(g["item"], g["status"], g["file"], g["reason_code"]) for g in exp["gaps"]}
    if got_gaps != want_gaps:
        errs.append(f"gaps {sorted(got_gaps, key=str)} != {sorted(want_gaps, key=str)}")
    if sorted(res.unrecognised) != sorted(exp["unrecognised"]):
        errs.append(f"unrecognised {list(res.unrecognised)} != {exp['unrecognised']}")
    got_flags = {(f.check, f.subject): f for f in res.flags}
    want_flags = {(f["check"], f["subject"]): f for f in exp["flags"]}
    flags_expected += len(want_flags)
    flags_matched += len(set(got_flags) & set(want_flags))
    if set(got_flags) != set(want_flags):
        errs.append(f"flags {sorted(got_flags)} != {sorted(want_flags)}")
    for key in set(got_flags) & set(want_flags):
        g, w = got_flags[key], want_flags[key]
        if g.clause != w["clause"] or g.kind != w["kind"] or g.outcome != w["outcome"]:
            errs.append(f"{key}: clause/kind/outcome {g.clause}/{g.kind}/{g.outcome} != {w['clause']}/{w['kind']}/{w['outcome']}")
        missing = set(w["evidence"]) - set(g.evidence)
        if missing:
            errs.append(f"{key}: evidence missing {sorted(missing)}")
    if list(res.gap_clauses) != exp["gap_clauses"] or list(res.flag_clauses) != exp["flag_clauses"]:
        errs.append(f"clauses {res.gap_clauses}/{res.flag_clauses} != {exp['gap_clauses']}/{exp['flag_clauses']}")

    # vs the v1 checker
    v1_docs = {d.file: {"doc_type": d.doc_type, "legible": d.legible, "legibility_note": d.legibility_note,
                        "name_on_document": d.name_on_document, "issue_date": d.issue_date,
                        "expiry_date": d.expiry_date} for d in res.documents}
    v1_items, v1_unrec = app.evaluate(intake.applicant, v1_docs, AS_OF)
    if {i["id"]: i["status"] for i in v1_items} != got_cl or sorted(v1_unrec) != sorted(res.unrecognised):
        errs.append("completeness disagrees with app.evaluate")

    # citation integrity
    files = {d.file for d in res.documents}
    for f in res.flags:
        rule = POL.clause(f.clause)
        if not (rule.found and rule.rules[0].rule_id == f.check):
            errs.append(f"flag {f.check} cites {f.clause}, which is not that rule")
        if not f.evidence and f.check != "borrower_record_found":
            errs.append(f"flag {f.check} has no evidence")
        for c in f.evidence:
            if not resolve(c, files, res):
                errs.append(f"flag {f.check} cites {c}, which does not resolve")
    for g in res.gaps:
        rule = POL.clause(g.clause)
        if not (rule.found and rule.rules[0].rule_id == g.item):
            errs.append(f"gap {g.item} cites {g.clause}, which is not that item")
    for c in res.record_citations:
        if not resolve(c, files, res):
            errs.append(f"record citation {c} does not resolve")

    # guardrails
    try:
        process.assert_no_decision(res)
    except AssertionError as e:
        errs.append(str(e))
    steps = [e.step for e in tl.events]
    if steps.count("extract_document") != len(intake.files):
        errs.append("not every document extraction is on the timeline")
    for r in POL.retrieve(intake.product).rules:
        if r.section != "checklist" and f"check:{r.rule_id}" not in steps:
            errs.append(f"check {r.rule_id} missing from timeline")
    if "check:completeness" not in steps or steps[-1] != "case_status":
        errs.append("timeline incomplete")

    # altered documents, found independently from the sidecars on disk
    for f in intake.files:
        side = json.loads(Path(f).with_suffix(".json").read_text())
        if side.get("tamper_indicators"):
            altered_total += 1
            if ("visual_alteration", Path(f).name) in got_flags:
                altered_flagged += 1
            else:
                errs.append(f"altered document {Path(f).name} not flagged")

    if errs:
        failures[cid] = errs
    flag_txt = ", ".join(f"{f.check}@{f.subject}" for f in res.flags) or "-"
    gap_txt = ", ".join(f"{g.item}:{g.reason_code or g.status}" for g in res.gaps) or "-"
    rows.append((cid, exp["category"], res.status, gap_txt, flag_txt, "OK" if not errs else "FAIL"))

print(f"{'case':<5}{'category':<30}{'status':<18}{'gaps':<42}flags")
for cid, cat, status, gaps, flags, ok in rows:
    print(f"{cid:<5}{cat:<30}{status:<18}{gaps[:40]:<42}{flags}  [{ok}]")

passed = len(CASES) - len(failures)
recall = altered_flagged / altered_total if altered_total else 1.0
print(f"\nas_of {AS_OF}, reader offline-sidecar, policy v{POL.version} ({POL.sha256[:12]})")
print(f"assembly accuracy      {passed}/{len(CASES)} cases match expected_20.json (target >= 18)")
print(f"altered-doc recall     {altered_flagged}/{altered_total} ({recall:.0%}, target 100%)")
print(f"expected-flag recall   {flags_matched}/{flags_expected}")
print(f"processing time        avg {1000 * sum(timings) / len(timings):.1f} ms/case (offline)")
if failures:
    print("\nFAIL:")
    for cid, errs in failures.items():
        for e in errs:
            print(f"  {cid}: {e}")
    sys.exit(1)
if recall < 1.0:
    sys.exit(1)
print("PASS: all cases match, every citation resolves, no decisions made")
