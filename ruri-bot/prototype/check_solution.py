"""Validate the Solution Layer (solution.py) on all 20 cases in samples_20/, offline.

Never calls the API: messages use the offline templates, and the live-rewrite guard is tested
with stand-in rewrites (good, missing a clause, decision wording, officer-only leak, crash).

Checks
  borrower message  one message iff the borrower has something to bring; every gap and every
                    borrower-fixable mismatch from expected_20.json is listed once, with its
                    clause; no officer-only clause (POL-AGRI-3.x/4.x) or wording; no decision
                    wording; right language (ilo/hil fall back to Tagalog, marked for review);
                    same items and clauses in en / tl / ceb / taglish
  loan file         status, document matrix and flags match expected_20.json; every statement
                    is cited and every citation resolves to a record, document field, intake
                    field or policy clause; cash-flow note cites exactly the borrower's deposit
                    window and loans; officer_decision is "pending"; no decision wording anywhere
  follow-up loop    7 incomplete cases: message -> second upload -> reprocess. Earlier uploads
                    for the same item are replaced, the expected status is reached in ONE
                    visit, nothing is left for the borrower, and the timeline shows each step

    python check_solution.py
"""
import json
import re
import sys
from datetime import date
from pathlib import Path

import _venv

_venv.ensure()

import lookup  # noqa: E402
import process  # noqa: E402
import solution  # noqa: E402

BASE = Path(__file__).parent
S = BASE / "samples_20"
EXP = json.loads((S / "expected_20.json").read_text())
AS_OF = date.fromisoformat(EXP["as_of"])
CASES = {c["case_id"]: c for c in json.loads((S / "cases.json").read_text())["cases"]}
FOLLOW = json.loads((S / "followups" / "followups.json").read_text())["cases"]
POL = lookup.policy()
failures: dict[str, list[str]] = {}


def fail(cid, msg):
    failures.setdefault(cid, []).append(msg)


def resolves(c: str, out: solution.CaseOutput) -> bool:
    """A citation must point at a real clause, record, document field or intake field."""
    if solution.CLAUSE_RE.fullmatch(c):
        return POL.clause(c).found
    target, _, field = c.partition("#")
    docs = {d.file: d for d in out.result.documents}
    if target in docs:
        return process.get_field(docs[target], field) not in (None, "", [])
    if target == "cases.json":
        cid, _, key = field.partition(".")
        return cid == out.intake.case_id and key in CASES[cid]
    bid = out.intake.borrower_id
    if target.startswith("CIF-"):
        b = lookup.lookup_borrower_profile(target)
        return b.found and target == bid and (not field or getattr(b.record, field, None) is not None)
    if target.startswith("APP-"):
        a = lookup.lookup_application(target)
        return a.found and a.record.borrower_id == bid and getattr(a.record, field, None) is not None
    if bid and (target.startswith("DEP-") or target.startswith("LN-")):
        h = lookup.lookup_financial_history(bid)
        recs = {d.deposit_id: d for d in h.deposits} | {l.loan_id: l for l in h.loans}
        return target in recs and (not field or getattr(recs[target], field, None) is not None)
    return False


def expected_message_clauses(exp) -> tuple[int, set]:
    gap_files = {g["file"] for g in exp["gaps"] if g["file"]}
    n, clauses = len(exp["gaps"]), {g["clause"] for g in exp["gaps"]}
    for f in exp["flags"]:
        if f["check"] in solution.BORROWER_CHECKS:
            clauses.add(f["clause"])
            if f["subject"] not in gap_files:
                n += 1
    return n, clauses


# ---------- all 20 cases ----------

rows = []
for cid, case in CASES.items():
    exp = EXP["cases"][cid]
    intake = process.load_case(cid)
    tl = lookup.Timeline(cid)
    out = solution.run_case(intake, AS_OF, reader="offline", mode="offline", timeline=tl)
    msg, lf = out.message, out.loan_file

    # borrower message
    n_items, want_clauses = expected_message_clauses(exp)
    if (msg is None) != (n_items == 0):
        fail(cid, f"message {'missing' if msg is None else 'sent'} but {n_items} borrower item(s) expected")
    if msg:
        if len(msg.items) != n_items:
            fail(cid, f"{len(msg.items)} message items, expected {n_items}")
        if set(msg.citations) != want_clauses:
            fail(cid, f"message clauses {sorted(msg.citations)} != {sorted(want_clauses)}")
        pref = case["preferred_language"]
        want_lang = pref if pref in solution.OFFLINE_LANGS else solution.FALLBACK[pref]
        if (msg.language_requested, msg.language_used, msg.needs_translation_review) != (pref, want_lang, pref != want_lang):
            fail(cid, f"language {msg.language_requested}->{msg.language_used} (review={msg.needs_translation_review})")
        t = solution.T[msg.language_used]
        if t["marker"] not in msg.text:
            fail(cid, "one-visit phrase missing")
        for it in msg.items:
            if t["items"].get(it.key, "\0") not in msg.text:
                fail(cid, f"localized label for {it.key} missing")
        for p in solution.check_message_text(msg.text, list(msg.items)):
            fail(cid, f"message: {p}")
        if any(re.match(r"POL-AGRI-[34]\.", c) for c in msg.citations):
            fail(cid, "officer-only clause in borrower message")
        # same items in every offline language
        texts = {}
        for lang in solution.OFFLINE_LANGS:
            m = solution.compose_borrower_message(out.result, intake, language=lang, mode="offline")
            texts[lang] = m.text
            if m.citations != msg.citations or len(m.items) != len(msg.items) or m.language_used != lang:
                fail(cid, f"{lang} version differs in items/clauses")
            for p in solution.check_message_text(m.text, list(m.items)):
                fail(cid, f"{lang}: {p}")
            if solution.T[lang]["marker"] not in m.text:
                fail(cid, f"{lang}: one-visit phrase missing")
        if len(set(texts.values())) != len(texts):
            fail(cid, "two languages produced identical text")

    # loan file
    if lf.officer_decision != "pending" or lf.prepared_for != "loan_officer_review":
        fail(cid, "loan file carries a decision")
    if lf.status != exp["expected_status"]:
        fail(cid, f"status {lf.status} != {exp['expected_status']}")
    if {r.item: r.status for r in lf.document_matrix} != exp["checklist"]:
        fail(cid, "document matrix differs from expected checklist")
    if {(f.check, f.subject) for f in lf.flags} != {(f["check"], f["subject"]) for f in exp["flags"]}:
        fail(cid, "flags differ from expected")
    if any(f.outcome != "needs_officer_verification" for f in lf.flags):
        fail(cid, "flag outcome is not needs_officer_verification")
    statements = lf.applicant_summary + lf.cash_flow_note + lf.not_checked
    for s in statements:
        if not s.citations:
            fail(cid, f"uncited statement: {s.text}")
        for c in s.citations:
            if not resolves(c, out):
                fail(cid, f"citation {c} does not resolve ({s.text[:50]})")
    for f in lf.flags:
        for c in f.evidence:
            if not resolves(c, out):
                fail(cid, f"flag evidence {c} does not resolve")
    cited = {r.clause for r in lf.cited_rules}
    need = set(exp["gap_clauses"]) | set(exp["flag_clauses"]) | {r.clause for r in lf.document_matrix}
    if not need <= cited:
        fail(cid, f"cited rules missing {sorted(need - cited)}")
    for r in lf.cited_rules:
        p = POL.clause(r.clause)
        if not (p.found and p.rules[0].label == r.label and p.rules[0].rule_id == r.rule_id):
            fail(cid, f"cited rule {r.clause} does not match policy.yaml")
    if intake.borrower_id:
        h = lookup.lookup_financial_history(intake.borrower_id)
        window = {d.deposit_id for d in h.deposits[-6:]}
        note_deps = {c for s in lf.cash_flow_note for c in s.citations if c.startswith("DEP-")}
        note_loans = {c.split("#")[0] for s in lf.cash_flow_note for c in s.citations if c.startswith("LN-")}
        if note_deps != window:
            fail(cid, "cash-flow note does not cite exactly the deposit window")
        if note_loans != {l.loan_id for l in h.loans}:
            fail(cid, "cash-flow note does not cite every loan")
    md = solution.to_markdown(lf)
    blob = md + json.dumps(lf.model_dump(mode="json")) + (msg.text if msg else "")
    if solution.DECISION_WORDS.search(blob):
        fail(cid, f"decision wording: {solution.DECISION_WORDS.search(blob).group(0)!r}")
    for r in lf.cited_rules:
        if r.clause not in md:
            fail(cid, f"markdown lacks {r.clause}")
    steps = [e.step for e in tl.events]
    if "borrower_message" not in steps or steps[-1] != "assemble_loan_file":
        fail(cid, "solution steps missing from timeline")
    rows.append((cid, case["preferred_language"], msg.language_used if msg else "-", len(msg.items) if msg else 0,
                 lf.status, len(statements), sum(len(s.citations) for s in statements)))

schema_keys = json.dumps(solution.LoanFile.model_json_schema())
if re.search(r'"(approv\w*|declin\w*|score\w*|recommend\w*)"', schema_keys, re.I):
    fail("schema", "LoanFile has a decision/score field")


# ---------- live-rewrite guard (stand-in rewrites, no API) ----------

intake = process.load_case("C12")
res = process.process_case(intake, as_of=AS_OF, reader="offline")
tpl = solution.compose_borrower_message(res, intake, language="tl", mode="offline").text
cases = {
    "good":       (lambda d, l: d.replace("Magandang araw po", "Naimbag nga aldaw"), True),
    "no_clause":  (lambda d, l: solution.CLAUSE_RE.sub("", d, count=1), False),  # drops one citation
    "decision":   (lambda d, l: d + "\nSiguradong aprubado po ito.", False),
    "leak":       (lambda d, l: d + "\nMay atraso po kayo sa deposit.", False),
    "extra_item": (lambda d, l: d + "\n2. Pakidala: cedula [POL-AGRI-1.4]", False),
    "crash":      (lambda d, l: (_ for _ in ()).throw(TimeoutError()), False),
}
guard = []
for name, (fn, accept) in cases.items():
    m = solution.compose_borrower_message(res, intake, language="ilo", generate=fn)
    used_live = m.generator == "live:test"
    ok = used_live == accept and (m.language_used == ("ilo" if accept else "tl"))
    ok = ok and not solution.check_message_text(m.text, list(m.items))
    guard.append((name, "accepted" if used_live else "fell back to template", "OK" if ok else "FAIL"))
    if not ok:
        fail("live-guard", f"{name}: generator={m.generator} lang={m.language_used} note={m.generator_note}")


# ---------- follow-up loop ----------

loop = []
for cid, fu in FOLLOW.items():
    intake = process.load_case(cid)
    tl = lookup.Timeline(cid)
    first = solution.run_case(intake, AS_OF, timeline=tl)
    if first.message is None:
        fail(cid, "follow-up case has no first message")
        continue
    new_files = [str(S / f) for f in fu["files"]]
    intake2 = solution.resubmit(intake, first.result, new_files, timeline=tl)
    second = solution.run_case(intake2, AS_OF, timeline=tl)
    if second.result.status != fu["expected_status_after"]:
        fail(cid, f"after follow-up: {second.result.status} != {fu['expected_status_after']}")
    if any(r.status != "present" for r in second.result.checklist):
        fail(cid, "checklist still has gaps after the follow-up")
    if second.message is not None:
        fail(cid, f"still asks the borrower for: {[i.key for i in second.message.items]}")
    if second.loan_file.borrower_follow_up is not None:
        fail(cid, "loan file still lists a pending borrower follow-up")
    replaced = [Path(f).name for f in intake.files if f not in intake2.files]
    for f in second.result.flags:  # anything left must be officer-only
        if f.check in solution.BORROWER_CHECKS:
            fail(cid, f"borrower-fixable flag {f.check} left after follow-up")
    steps = [e.step for e in tl.events]
    if steps.count("borrower_message") != 2 or "resubmission" not in steps or steps.count("assemble_loan_file") != 2:
        fail(cid, "timeline does not show message -> resubmission -> reprocess")
    loop.append((cid, first.message.language_used, len(first.message.items), ", ".join(replaced) or "-",
                 first.result.status, second.result.status, ", ".join(f.check for f in second.result.flags) or "-"))


# ---------- report ----------

print(f"{'case':<5}{'lang':<9}{'msg lang':<10}{'items':>5}  {'status':<17}{'statements':>10}{'citations':>10}")
for r in rows:
    print(f"{r[0]:<5}{r[1]:<9}{r[2]:<10}{r[3]:>5}  {r[4]:<17}{r[5]:>10}{r[6]:>10}")
print("\nlive-rewrite guard (stand-in rewrites):")
for name, what, ok in guard:
    print(f"  {name:<11} {what:<24} [{ok}]")
print("\nfollow-up loop (one return visit):")
print(f"  {'case':<5}{'lang':<9}{'asked':>5}  {'replaced':<34}{'before':<12}{'after':<18}remaining flags")
for r in loop:
    print(f"  {r[0]:<5}{r[1]:<9}{r[2]:>5}  {r[3]:<34}{r[4]:<12}{r[5]:<18}{r[6]}")
complete = sum(1 for r in loop if not [k for k, v in failures.items() if k == r[0]])
print(f"\nmessages sent: {sum(1 for r in rows if r[3])}/{len(CASES)} cases; follow-ups resolved in one visit: {complete}/{len(FOLLOW)}")
print(f"statements: {sum(r[5] for r in rows)}, all cited; citations checked: {sum(r[6] for r in rows)}")
if failures:
    print("\nFAIL:")
    for k, errs in failures.items():
        for e in errs:
            print(f"  {k}: {e}")
    sys.exit(1)
print("PASS: messages localized and cited, loan files fully cited, no decisions, follow-up loop closes")
