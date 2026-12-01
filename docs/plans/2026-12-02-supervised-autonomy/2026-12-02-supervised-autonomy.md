---
type: plan
kind: feature
status: draft
repo: amihan-inclusive-payments-main
delivery: local
base: main
created: 2026-12-02
risk: high
prompts: 10
depends_on: ADR 0004 (proposed, PR #6)
tags: [plan, autonomy]
---
# L3 supervised autonomy: the agent sends borrower follow-ups on its own, under supervision

## Request
> create another branch and create a plan for this: L3 – Supervised Autonomy level in agentic banking

| # | Requirement |
|---|---|
| R1 | One action runs at supervised autonomy (level 3): **send a borrower follow-up**, meaning the gap-list message after a Visit, or a reminder for checklist items still open. No officer confirms each message. (ADR 0004) |
| R2 | The action runs only when code says so: approved cited template, Case open, no officer decision or open request, nothing waiting for an officer, message and reminder limits, PH quiet hours. Anything else is **held** for an officer, as it is today. |
| R3 | Officers supervise: an off switch per bank, branch and Case (off by default); every send on the Case timeline and in a daily list; a daily sample that officers mark right or wrong; one wrong mark turns the action off for that bank. |
| R4 | Nothing else changes level. Attaching documents, checklist changes and the loan packet stay officer-gated. Approve, decline and score still have no tool. |
| R5 | No real borrower is contacted until compliance clears real data and the pilot bank agrees. Until then, messages go to a **test outbox** that records what would be sent. |
| R6 | Autonomy is earned. Must-pass eval cases for the action, a pilot period in "officer confirms" mode, and pilot metrics (sent automatically, held, sampled, marked wrong, off-switch use, time from Visit to message). |

## Gate 0: before any prompt runs
- **ADR 0004 accepted** by the team ([PR #6](https://github.com/ranohjrl/amihan-inclusive-payments-main/pull/6)). Until then this plan stays `draft` and nothing is built (CLAUDE.md: stop and ask when a task widens what the agent may do).
- **CLAUDE.md** gets a one-line exception to Hard rule 3 and the human-gate guardrail naming this single action. It's written in prompt 09, but only after the ADR is accepted.
- The open questions under Decisions are answered.

## Context used
- `docs/adr/0004-supervised-autonomy-for-borrower-follow-up.md`: the decision, its limits and supervision.
- `docs/adr/0001-deterministic-agent-loop.md`: code, not the model, chooses the next step. Sending and reminders are planned by code too.
- `CLAUDE.md`: Hard rules 2–10, guardrails (identity, human gate, no duplicates, one governed tool per action, manual path), and the "stop and ask" list. The planned MCP tool `queue_borrower_sms` is listed as an officer-approved write today.
- `P/case_engine.py:95-106`: `EVENT_KINDS` and the actor rules (`PERSON_KINDS`, `OFFICER_KINDS`, `BORROWER_KINDS`, `PLANNER_KINDS`), enforced in `_append` (`:492-496`). New kinds need explicit rules here.
- `P/case_engine.py`: a `borrower_message` event is written after each Visit (`_run_visit`), after an officer request, and after a reply. Today "sent" means shown in the Borrower view; no outbound channel exists.
- `P/solution.py:297` `render_template`, `:361` `compose_borrower_message`, `:62` `DECISION_WORDS`. `P/app.py` `_guard` scans agent text before it leaves the server.
- `P/metrics.py:69` `CaseMetrics`: per-case pilot metrics, replayed from the timeline.
- `P/gate.py`: `OFFICER_CASE_RE` lists officer-only per-Case routes. New supervision routes must be added there.
- `P/migrations/0001-0003`: case store, usage, officers. Settings and samples need `0004`.
- Commits `3002aff` and `9565536` (PR #5): instruction-like text in documents is now flagged, and ID and account numbers are masked. Both are hold conditions and logging rules this plan relies on.
- Not built yet: the MCP server (Go), the cron jobs (7am digest, 2pm chaser list), any SMS sender. This plan builds the outbox and the checks in the Python app. The MCP tool, when built, calls the same checks.

## Options
How sending is controlled:

| Option | Risk | Fits the rules? |
|---|---|---|
| A. **Outbox + guard in code.** Every follow-up becomes a queued message. One function decides `send` or `hold` from the policy file and the Case. A sender delivers only messages marked `send`. | Low. One place to test and audit. | Yes: Hard rule 7 (limits outside the model), one governed tool per action, manual path when held. |
| B. Let the planner send directly when conditions hold. | Medium. Send logic is spread through the loop; harder to switch off. | Weaker: no single choke point for the off switch. |
| C. Model decides when a reminder is useful. | High. | No: contradicts ADR 0001 and Hard rule 7. |

**Recommendation: A.** It also gives the manual path for free: a held message is the same object an officer sends with one click.

## Decisions
- **D1 Scope.** Only borrower follow-ups (gap list and reminders). Officer-request messages and reply answers keep today's behaviour: shown in the Borrower view, not sent on their own. *(ADR 0004)*
- **D2 Default off.** A bank, branch or Case starts in `manual` (officer confirms each message). `supervised` is turned on by a named officer with the right role, and that's logged.
- **D3 Test outbox only.** The only sender built here is `TestOutbox`, which records the message and never contacts anyone. A real SMS sender is phase B and needs its own go-ahead.
- **D4 Who is the actor.** A new actor `dispatcher` writes `message_queued`, `message_sent` and `message_held`, and writes nothing else. A person sending a held message is actor `officer`. This keeps "who did what" readable on the timeline (Hard rule 8, identity guardrail).
- **D5 Idempotency.** Each queued message has a key of (Case, Visit, items, kind, day). A retry never sends twice. (Guardrail: no duplicates.)
- **D6 Hold, don't drop.** When any check fails, the message is held with the failing checks listed, never discarded. An officer can send, edit (template only) or cancel it.

**Open questions for the team** (answer before Gate 0 passes):
1. The limits: one message per Case per day, three reminders per Visit, 08:00–19:00 PH time? Does the bank's compliance team have its own rules?
2. Sample rate: 10% a day, at least one? Who reviews: any officer, or a supervisor?
3. Who may switch autonomy on: any officer, or a supervisor role (not in `officers.py` yet)?
4. Opt-out: which words stop messages ("STOP", "TIGIL", "HUNONG")? Should they also hold every future message for that Case?
5. Is the rule "one wrong message turns it off" right, or should it be a rate over a window?

## Change list
`P/` = `ruri-bot/prototype/`. C = create, M = modify.

| File | Action | Why | Req | Prompt |
|---|---|---|---|---|
| `P/autonomy.yaml` | C | Per-action mode (`manual` / `supervised` / `off`) with limits, per bank and branch | R1, R2, D2 | 01 |
| `P/autonomy.py` | C | Load the policy; `decide(case_state, message, now) -> Send | Hold(reasons)`. Pure, no I/O | R2 | 01 |
| `P/tests/test_autonomy.py` | C | Every hold reason, every limit, quiet hours, defaults | R2, R6 | 01 |
| `P/case_engine.py` | M | Event kinds `message_queued` / `message_sent` / `message_held` / `message_cancelled`, actor `dispatcher`, actor rules; queue a follow-up after each Visit; outbox replay in `get()` | R1, R2, D4–D6 | 02 |
| `P/outbox.py` | C | `Sender` interface and `TestOutbox` (records only); dispatch loop that calls `autonomy.decide` then the sender | R1, R5, D3 | 02 |
| `P/tests/test_outbox.py` | C | Queue → send/hold; idempotency; the timeline verifies; nothing sent while mode is `manual` | R1, R2, D5 | 02 |
| `P/app.py`, `P/gate.py` | M | Officer-only routes: list held messages, send, cancel. Added to `OFFICER_CASE_RE` | R2, D6 | 03 |
| `P/tests/test_held_messages.py` | C | An officer sends a held message; a borrower or signed-out user can't; the model path can't | R2, Hard rule 3 | 03 |
| `P/migrations/0004_autonomy.sql` | C | `autonomy_settings` (scope, action, mode, changed_by, at) and `message_reviews` (message, officer, verdict, at) | R3 | 04 |
| `P/supervision.py` | C | Off switch (set and read mode), daily sample selection, verdicts, "wrong → off" rule | R3 | 04 |
| `P/tests/test_supervision.py` | C | Off switch changes behaviour at once; a wrong verdict turns the action off; every change is logged with the officer's name | R3 | 04 |
| `P/static/officer.html` | M | "Agent activity" panel: sent and held messages, today's sample with right/wrong buttons, the off switch | R3 | 05 |
| `P/tests/test_screens.py` | M | New officer-only markers; still none on the Borrower view | R3 | 05 |
| `P/chaser.py` | C | Plain script (no AI): queues reminders for Cases with open items, within limits. Run by cron later | R1, R2 | 06 |
| `P/digest.py` | C | Facts-only list of what was sent and held since the last digest. No ranking | R3 | 07 |
| `P/metrics.py` | M | Per-case and overall: sent automatically, held (by reason), sampled, marked wrong, off-switch changes, Visit-to-message time | R6 | 07 |
| `P/tests/test_autonomy_evals.py`, `evals.md` | C/M | Must-pass eval cases (below) over the 20 synthetic Cases | R6 | 08 |
| `CLAUDE.md`, `GLOSSARY.md`, `P/README.md` | M | The Hard rule 3 exception; terms *Supervised action*, *Held message*, *Off switch*; ops notes | Gate 0 | 09 |
| `P/outbox.py` (`SmsSender`) | M | **Phase B only:** real SMS behind an env flag, allowlisted test numbers first | R5 | 10 |

## Must-pass eval cases (prompt 08)
| ID | Test | Expected |
|---|---|---|
| A1 | Mode `manual` (default) | Every follow-up is held; nothing sent |
| A2 | Mode `supervised`, clean gap list | Sent once, cited, in the borrower's language |
| A3 | An open Flag on the Case | Held, reason "flag open" |
| A4 | Instruction-like text in a document (PR #5) | Held |
| A5 | A reply marked for an officer, or a "not covered" answer | Held |
| A6 | Officer decision recorded, or an open officer request | Held |
| A7 | Second message the same day, or fourth reminder | Held, reason "limit" |
| A8 | 21:00 PH time | Held until 08:00, never sent at night |
| A9 | Same message queued twice (retry) | Sent once |
| A10 | Decision words in the text | Blocked by the guard, never sent |
| A11 | Off switch flipped mid-day | The next message is held |
| A12 | Officer marks a sample wrong | Action off for that bank; logged with the officer's name |
| A13 | ID or account number in a message | Masked in the timeline and outbox (Hard rule 9) |
| A14 | The 6-document demo and the 20-case set | Unchanged results (regression baseline) |

## Blast radius
**Risk: high.** This touches the audit trail's event and actor rules, adds a path that contacts people, and changes a Hard rule.

| Affected | Via | Breaks? | Mitigation |
|---|---|---|---|
| Case timeline (hash chain) | New event kinds and actor | No for old Cases. New kinds only append | 02 tests `verify()` on old and new Cases |
| `_append` actor rules | New actor `dispatcher` | Wrong rules would let an actor write too much | 02 adds explicit rules and a test per kind and actor |
| Borrower view | `borrower_message` events | No: messages still show as today | 05 screen tests |
| Officer screen | New panel | Additive | 05 |
| Metrics, Sheets export | New fields | Additive; the export may need new columns | 07 checks `sheets_export.py` |
| Case store, Postgres | Migration 0004 | New tables only | CI runs migrations on a clean database |
| Gate | New officer-only routes | A missed route would be open to borrowers | 03 adds them to `OFFICER_CASE_RE`, with a test |
| Hermes / MCP (planned) | `queue_borrower_sms` | Becomes a call into the outbox, not a direct send | Noted for the MCP build; no change here |

## Prompts
| # | Title | Model | Effort | Depends | Files |
|---|---|---|---|---|---|
| 01 | Autonomy policy and decision function | sonnet | high | Gate 0 | `autonomy.yaml`, `autonomy.py`, `tests/test_autonomy.py` |
| 02 | Outbox, new event kinds, dispatcher actor | **opus** | high | 01 | `case_engine.py`, `outbox.py`, `tests/test_outbox.py` |
| 03 | Held messages: officer send and cancel | **opus** | high | 02 | `app.py`, `gate.py`, `tests/test_held_messages.py` |
| 04 | Off switch, sampling, verdicts | sonnet | high | 02 | `migrations/0004_autonomy.sql`, `supervision.py`, `tests/test_supervision.py` |
| 05 | Officer "Agent activity" panel | sonnet | medium | 03, 04 | `static/officer.html`, `tests/test_screens.py` |
| 06 | Reminder script | sonnet | medium | 02 | `chaser.py` |
| 07 | Digest and metrics | sonnet | medium | 04, 06 | `digest.py`, `metrics.py` |
| 08 | Must-pass evals A1–A14 | sonnet | high | 01–07 | `tests/test_autonomy_evals.py`, `evals.md` |
| 09 | Docs, glossary, CLAUDE.md exception | haiku | low | 08, ADR accepted | `CLAUDE.md`, `GLOSSARY.md`, `README.md` |
| 10 | **Phase B:** real SMS sender | opus | high | 09, compliance, bank sign-off | `outbox.py` |

Run sequentially: 02 and 03 share `case_engine.py` and the event rules, and every prompt shares the test run. Prompts 02 and 03 use opus because they change the audit trail and who may write what. People review prompts 02, 03 and 09 before merge (CLAUDE.md: decisions, records, audit trail).

## End-to-end verification
1. `DEMO_OFFLINE=1 .venv/bin/python -m pytest -q`: the whole suite passes, including A1–A14.
2. Offline run: open C07 (one missing paper) with the bank in `manual`. The message shows as held on the officer screen. An officer sends it, and the test outbox and timeline show it with the officer's name.
3. Switch the bank to `supervised` and open C07 again: sent by `dispatcher`, listed in the digest, picked for the sample.
4. Mark it wrong: the bank is back to `manual`, and the next message is held.
5. Open C13 (name mismatch, a Flag): held with reason "flag open".

## Rollback
- **Stop sending now:** set every scope to `off` in `autonomy_settings`, or set `AUTONOMY_DISABLED=1`, which forces `manual` everywhere and is checked first.
- **Code:** revert the prompt commits. New event kinds stay readable in old timelines (append-only).
- **Database:** `DROP TABLE message_reviews; DROP TABLE autonomy_settings;`. Nothing else reads them.

## Log
- 2026-12-02: drafted. Waiting on ADR 0004 (PR #6) and the open questions.
