"""Plan step of the agent loop: Plan -> Act -> Check -> Ask (or hand to the officer), repeated
until the file is complete.

Every time something reaches the case (it is opened, the borrower returns with documents, the
borrower replies in chat), the case engine asks this module for a Plan before it acts:

  needs   "what does this file still need?" Each need names its item, check or reply, the clauses
          behind it, and who can resolve it: the borrower (bring a document), the agent (verify
          something it has not read yet) or the officer (verify a flag, answer a question).
  steps   the exact tool calls for this iteration, in order, each with why and what it cites:
          exact lookups by ID, read_document only for files not read before, reuse_extraction for
          files already read (same bytes, same reader, hash-verified), every policy check, then
          the borrower message and the loan file.

After acting, review_*() checks the run against the plan (every planned call made, nothing
unplanned), works out which needs were resolved and which appeared, and picks the next move:
ask_borrower | hand_to_officer | wait_for_borrower.

The planner is deterministic on purpose. Which records, rules and documents a file needs is
decided by policy.yaml and the case data, never by a model, so every plan is reproducible and
testable. It never approves, declines or scores: "hand_to_officer" means the file is ready for a
person, nothing more.
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict

import lookup
import process
import solution

Trigger = Literal["case_opened", "documents_submitted", "borrower_reply"]
Owner = Literal["borrower", "agent", "officer"]
NeedKind = Literal["to_verify", "document_missing", "document_replace", "record_mismatch", "officer_request",
                   "officer_verification", "not_checked", "borrower_question"]
Tool = Literal["retrieve_policy", "lookup_borrower_profile", "lookup_financial_history", "lookup_application",
               "read_document", "reuse_extraction", "check", "compose_borrower_message", "assemble_loan_file",
               "interpret_reply", "answer_reply", "search_policy"]
Next = Literal["ask_borrower", "hand_to_officer", "wait_for_borrower"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Need(_Strict):
    key: str                  # checklist item id, "<field>_record", "<check>:<subject>", "not_checked:<rule>", reply id
    kind: NeedKind
    owner: Owner
    clauses: tuple[str, ...]
    detail: str
    references: tuple[str, ...] = ()   # manual / circular passage IDs found for it (policy_search)


class FileInfo(_Strict):
    path: str
    name: str
    sha256: str
    action: Literal["read", "reuse"]
    note: str                 # why: new upload, read at intake, reused from visit N, cache changed...
    from_visit: Optional[int] = None
    from_seq: Optional[int] = None


class PlanStep(_Strict):
    n: int
    tool: Tool
    target: str
    condition: Optional[str]  # a step that only runs if an earlier result allows it
    why: str
    citations: tuple[str, ...]


class Plan(_Strict):
    iteration: int
    trigger: Trigger
    needs: tuple[Need, ...]
    steps: tuple[PlanStep, ...]
    summary: str


class PlanOutcome(_Strict):
    iteration: int
    followed: bool
    deviations: tuple[str, ...]
    resolved: tuple[str, ...]     # need keys resolved in this iteration
    new: tuple[str, ...]          # need keys that appeared in this iteration
    open_needs: tuple[Need, ...]
    next: Next
    officer_attention: bool
    reads: int                    # documents read (API calls in live mode)
    reused: int                   # documents not read again
    elapsed_ms: int
    summary: str


# ---------- needs ----------

def _checklist() -> list[lookup.PolicyRule]:
    return list(lookup.policy().checklist(lookup.policy().product).rules)


def initial_needs() -> list[Need]:
    """A new case: every checklist item is still to be verified by the agent."""
    return [Need(key=r.rule_id, kind="to_verify", owner="agent", clauses=(r.clause_id,), detail=r.label)
            for r in _checklist()]


def needs_after(result: process.ProcessResult, message: Optional[solution.BorrowerMessage],
                pending_questions: list[str]) -> list[Need]:
    """What the file still needs once a visit has been checked."""
    needs: dict[str, Need] = {}
    kinds = {"missing": "document_missing", "replace": "document_replace", "bring": "record_mismatch"}
    for it in (message.items if message else ()):
        needs[it.key] = Need(key=it.key, kind=kinds[it.kind], owner="borrower", clauses=it.clauses,
                             detail=it.reason_code or "missing")
    for g in result.gaps:  # a gap is always in the message; this keeps the need if no message was sent
        needs.setdefault(g.item, Need(key=g.item, kind="document_missing" if g.status == "missing" else "document_replace",
                                      owner="borrower", clauses=(g.clause,), detail=g.reason_code or g.status))
    for f in result.flags:
        if f.check not in solution.BORROWER_CHECKS:
            k = f"{f.check}:{f.subject}"
            needs[k] = Need(key=k, kind="officer_verification", owner="officer", clauses=(f.clause,), detail=f.check)
    for n in result.not_checked:
        k = f"not_checked:{n.check}"
        needs[k] = Need(key=k, kind="not_checked", owner="officer", clauses=(n.clause,), detail=n.check)
    for rid in pending_questions:
        needs[rid] = Need(key=rid, kind="borrower_question", owner="officer", clauses=(rid,),
                          detail="borrower reply for a loan officer")
    return list(needs.values())


# ---------- policy search for open needs ----------

SEARCH_STEP = ("search_policy", "open needs",
               "find the manual or circular passages behind each need left open, for the officer to read", (),
               "for every need still open after the checks")
RECORD_QUERIES = {"name_record": "different surname name on documents marriage",
                  "address_record": "address differences moved current address",
                  "birth_date_record": "birth date differences"}


def _rule_label(rule_id: str) -> Optional[str]:
    r = lookup.policy().clause(rule_id)
    return r.rules[0].label if r.found else None


def search_query(need: Need, item_labels: tuple[str, ...] = ()) -> Optional[str]:
    """A fixed query per need, built from policy labels only, never from a borrower's own words."""
    if need.kind == "borrower_question":
        return " ".join(item_labels) if item_labels else "questions from the borrower about results or timing"
    key = need.key.split(":", 1)[1] if need.kind == "not_checked" else need.key.split(":", 1)[0]
    return RECORD_QUERIES.get(key) or _rule_label(key)


def attach_references(outcome: "PlanOutcome", timeline, reply_items: Optional[dict[str, tuple[str, ...]]] = None
                      ) -> "PlanOutcome":
    """Search the manual and circulars for each open need. Each distinct query is one logged lookup;
    a need keeps the passage IDs only (never the text), and none when nothing relevant is found."""
    import policy_search
    seen: dict[str, tuple[str, ...]] = {}
    needs = []
    for n in outcome.open_needs:
        q = search_query(n, (reply_items or {}).get(n.key, ()))
        if q and q not in seen:
            seen[q] = policy_search.search_policy(q, k=2, timeline=timeline).citations
        needs.append(n.model_copy(update={"references": seen.get(q, ()) if q else ()}))
    return outcome.model_copy(update={"open_needs": tuple(needs)})


# ---------- plans ----------

def plan_visit(iteration: int, trigger: Trigger, intake: process.CaseIntake, files: list[FileInfo],
               prior_needs: list[Need]) -> Plan:
    pol = lookup.policy()
    rules = pol.retrieve(intake.product).rules
    steps: list[PlanStep] = []

    def add(tool, target, why, citations=(), condition=None):
        steps.append(PlanStep(n=len(steps) + 1, tool=tool, target=target, condition=condition, why=why,
                              citations=tuple(dict.fromkeys(citations))))

    core = [r.clause_id for r in rules if r.section == "core_banking"]
    add("retrieve_policy", intake.product, f"the checklist and rules for {intake.product} (policy v{pol.version})",
        [intake.ref])
    # cite the intake fields that name the IDs: the plan is made before anything is looked up
    if intake.borrower_id:
        add("lookup_borrower_profile", intake.borrower_id, "exact lookup by ID: core-banking checks need the record",
            [f"{intake.ref}.borrower_id", *core])
        add("lookup_financial_history", intake.borrower_id, "deposits and past loans for the core-banking checks",
            [f"{intake.ref}.borrower_id", *core], condition="if the borrower record is found")
        if intake.application_id:
            add("lookup_application", intake.application_id, "the requested amount, for the loan amount check",
                [f"{intake.ref}.application_id"], condition="if the borrower record is found")
    for f in files:
        if f.action == "reuse":
            add("reuse_extraction", f.name, f.note, [f.name])
        else:
            add("read_document", f.name, f.note, [f.name])
    add("check", "completeness", "match the documents to every checklist item", [r.clause_id for r in rules
                                                                                  if r.section == "checklist"])
    for section in process.SECTION_ORDER:
        for r in (r for r in rules if r.section == section):
            deps = r.params.get("depends_on") or []
            cond = "if the borrower record is found" if section == "core_banking" and r.rule_id != "borrower_record_found" \
                else None
            add("check", r.rule_id, r.label + (f" (after {', '.join(deps)})" if deps else ""), [r.clause_id], cond)
    add("compose_borrower_message", intake.applicant, "one message for everything the borrower can fix",
        condition="if anything is left for the borrower")
    add("assemble_loan_file", intake.case_id, "a cited file for the loan officer, whatever its status")
    add(*SEARCH_STEP)
    reads = sum(1 for f in files if f.action == "read")
    owners = {o: sum(1 for n in prior_needs if n.owner == o) for o in ("agent", "borrower", "officer")}
    summary = (f"{len(prior_needs)} open need(s) (borrower {owners['borrower']}, agent {owners['agent']}, "
               f"officer {owners['officer']}); read {reads} document(s), reuse {len(files) - reads}; "
               f"{sum(1 for s in steps if s.tool == 'check')} check(s)")
    return Plan(iteration=iteration, trigger=trigger, needs=tuple(prior_needs), steps=tuple(steps), summary=summary)


def plan_reply(iteration: int, reply_id: str, prior_needs: list[Need]) -> Plan:
    steps = (
        PlanStep(n=1, tool="interpret_reply", target=reply_id, condition=None,
                 why="link each part of the reply to a checklist item and an intent", citations=(reply_id,)),
        PlanStep(n=2, tool="answer_reply", target=reply_id, condition=None,
                 why="answer from the current file, cited; a reply changes no document, so nothing is re-checked",
                 citations=(reply_id,)),
        PlanStep(n=3, tool=SEARCH_STEP[0], target=SEARCH_STEP[1], condition=SEARCH_STEP[4], why=SEARCH_STEP[2],
                 citations=()),
    )
    return Plan(iteration=iteration, trigger="borrower_reply", needs=tuple(prior_needs), steps=steps,
                summary=f"{len(prior_needs)} open need(s); read the reply and answer it, no document re-check")


# ---------- check the run against the plan ----------

def _diff(plan: Plan, open_needs: list[Need]) -> tuple[tuple[str, ...], tuple[str, ...]]:
    before, after = [n.key for n in plan.needs], {n.key for n in open_needs}
    return (tuple(k for k in before if k not in after),
            tuple(n.key for n in open_needs if n.key not in set(before)))


def _next(open_needs: list[Need]) -> tuple[Next, bool]:
    borrower = any(n.owner == "borrower" for n in open_needs)
    officer = any(n.owner == "officer" for n in open_needs)
    return ("ask_borrower" if borrower else "hand_to_officer"), officer


def review_visit(plan: Plan, timeline_events, result: process.ProcessResult,
                 message: Optional[solution.BorrowerMessage], pending_questions: list[str],
                 elapsed_ms: int) -> PlanOutcome:
    ran = [(e.step, e.inputs) for e in timeline_events]
    read = [i["file"] for s, i in ran if s == "extract_document"]
    reused = [i["file"] for s, i in ran if s == "reuse_extraction"]
    checks = {s.split(":", 1)[1] for s, _ in ran if s.startswith("check:")}
    deviations = []
    want_read = [s.target for s in plan.steps if s.tool == "read_document"]
    want_reuse = [s.target for s in plan.steps if s.tool == "reuse_extraction"]
    if sorted(read) != sorted(want_read):
        deviations.append(f"read {sorted(read)}, planned {sorted(want_read)}")
    if sorted(reused) != sorted(want_reuse):
        deviations.append(f"reused {sorted(reused)}, planned {sorted(want_reuse)}")
    missing = [s.target for s in plan.steps if s.tool == "check" and s.target not in checks]
    extra = sorted(checks - {s.target for s in plan.steps if s.tool == "check"})
    if missing:
        deviations.append(f"planned checks not run: {missing}")
    if extra:
        deviations.append(f"unplanned checks: {extra}")
    planned_tools = {s.tool for s in plan.steps}
    for s, _ in ran:  # lookup timeline steps are named after the tool
        if s in ("lookup_borrower_profile", "lookup_financial_history", "lookup_application") and s not in planned_tools:
            deviations.append(f"unplanned lookup: {s}")
    if "lookup_borrower_profile" in planned_tools and not any(s == "lookup_borrower_profile" for s, _ in ran):
        deviations.append("planned borrower lookup not run")
    open_needs = needs_after(result, message, pending_questions)
    nxt, officer = _next(open_needs)
    if nxt == "ask_borrower" and message is None:
        deviations.append("borrower needs remain but no message was composed")
    resolved, new = _diff(plan, open_needs)
    summary = (f"{len(resolved)} resolved, {len(new)} new, {len(open_needs)} open; "
               + ("asked the borrower" if nxt == "ask_borrower" else "file handed to the loan officer")
               + ("; officer attention needed" if officer and nxt == "ask_borrower" else ""))
    return PlanOutcome(iteration=plan.iteration, followed=not deviations, deviations=tuple(deviations),
                       resolved=resolved, new=new, open_needs=tuple(open_needs), next=nxt, officer_attention=officer,
                       reads=len(read), reused=len(reused), elapsed_ms=elapsed_ms, summary=summary)


def review_reply(plan: Plan, reply_id: str, needs_officer: bool, elapsed_ms: int) -> PlanOutcome:
    open_needs = list(plan.needs)
    if needs_officer and reply_id not in {n.key for n in open_needs}:
        open_needs.append(Need(key=reply_id, kind="borrower_question", owner="officer", clauses=(reply_id,),
                               detail="borrower reply for a loan officer"))
    borrower = any(n.owner == "borrower" for n in open_needs)
    nxt: Next = "wait_for_borrower" if borrower else "hand_to_officer"
    officer = any(n.owner == "officer" for n in open_needs)
    resolved, new = _diff(plan, open_needs)
    return PlanOutcome(iteration=plan.iteration, followed=True, deviations=(), resolved=resolved, new=new,
                       open_needs=tuple(open_needs), next=nxt, officer_attention=officer, reads=0, reused=0,
                       elapsed_ms=elapsed_ms,
                       summary=("answered; " + ("waiting for the borrower's documents" if borrower else
                                                "nothing left for the borrower")
                                + ("; passed to a loan officer" if needs_officer else "")))
