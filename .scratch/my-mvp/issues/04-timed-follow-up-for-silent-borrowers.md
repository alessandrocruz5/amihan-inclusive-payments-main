# 04: Timed follow-up for silent borrowers

Status: ready-for-agent
Created: 2026-11-30
Blocked by: 03

**What to build:** Today the agent acts only when a borrower replies or uploads, so a borrower who goes quiet is never chased. Add a timed follow-up: when a Case has open items and no borrower activity for a set period, the planner writes a plan that sends one cited gap message in the borrower's language. The officer decides the period and can switch it off. The agent still never decides anything; it only reminds.

**Source:** Known gap 1 in the feature doc ("the diagram's follow-up row expects it. Next item."); CLAUDE.md guardrails 2 and 5; `docs/adr/0001-deterministic-agent-loop.md`.

- [ ] A Case with open checklist items and no borrower event for N days (default set in `policy.yaml`, not in code) gets one follow-up plan on its next scheduled check
- [ ] The follow-up is a `borrower_message` that cites the open items and their clauses, in the borrower's language, and is never sent twice for the same gap
- [ ] The follow-up, its trigger and the time of each send are recorded on the Case timeline with the plan and outcome events
- [ ] Follow-ups stop once the Case is closed or every item is resolved
- [ ] Checks: `check_planner.py` covers a silent Case; `check_metrics.py` counts follow-ups in the return-visit measures
- [ ] A switch in `policy.yaml` turns follow-ups off, and the officer screen shows whether it is on
