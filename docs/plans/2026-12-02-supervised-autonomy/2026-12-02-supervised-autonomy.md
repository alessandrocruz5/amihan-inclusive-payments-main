---
type: plan
kind: feature
status: in-progress
version: v1 (prompts 01–09); v2 = real SMS and the Borrower view for it (prompts 10–11)
repo: amihan-inclusive-payments-main
delivery: local
base: main
created: 2026-12-02
risk: high
prompts: 11
depends_on: ADR 0004 (proposed, PR #6)
tags: [plan, autonomy]
---
# L3 supervised autonomy: the agent sends borrower follow-ups on its own, under supervision

| Version | What it delivers | Prompts | Needs before it starts |
|---|---|---|---|
| **v1** | The whole feature against a **test outbox**: messages are decided, sent or held, logged, sampled and switchable, but no real borrower is contacted. Runs in the demo and the pilot evals. | 01–09 | Gate 0 |
| **v2** | A real SMS sender, allowlisted test numbers first, and the Borrower view changes a borrower needs once real messages go out: reminders in the chat, which messages were texted, how to stop them, and sending hours. | 10–11 | v1 done, compliance clears real borrower data, the pilot bank agrees to automated messages |

## Request
> create another branch and create a plan for this: L3 – Supervised Autonomy level in agentic banking

| # | Requirement |
|---|---|
| R1 | One action runs at supervised autonomy (level 3): **send a borrower follow-up**, meaning the gap-list message after a Visit, or a reminder for checklist items still open. No officer confirms each message. (ADR 0004) |
| R2 | The action runs only when code says so: approved cited template, Case open, no officer decision or open request, nothing waiting for an officer, message and reminder limits, PH quiet hours. Anything else is **held** for an officer, as it is today. |
| R3 | Officers supervise: an off switch per bank, branch and Case (off by default); every send on the Case timeline and in a daily list; a daily sample that officers mark right or wrong; one wrong mark turns the action off for that bank. |
| R4 | Nothing else changes level. Attaching documents, checklist changes and the loan packet stay officer-gated. Approve, decline and score still have no tool. |
| R5 | No real borrower is contacted until compliance clears real data and the pilot bank agrees (v2). In v1, messages go to a **test outbox** that records what would be sent. |
| R7 | **v2:** the Borrower view matches what reached the borrower's phone: every reminder appears in the chat, texted messages are marked, the borrower can see how to stop messages (and stop them from the page), and the sending hours are explained. It never shows why a message was held. |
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
- **D3 Test outbox only in v1.** The only sender built in v1 is `TestOutbox`, which records the message and never contacts anyone. The real SMS sender is v2 and needs its own go-ahead.
- **D4 Who is the actor.** A new actor `dispatcher` writes `message_queued`, `message_sent` and `message_held`, and writes nothing else. A person sending a held message is actor `officer`. This keeps "who did what" readable on the timeline (Hard rule 8, identity guardrail).
- **D5 Idempotency.** Each queued message has a key of (Case, Visit, items, kind, day). A retry never sends twice. (Guardrail: no duplicates.)
- **D6 Hold, don't drop.** When any check fails, the message is held with the failing checks listed, never discarded. An officer can send, edit (template only) or cancel it.
- **D7 Only template text sends on its own** *(audit F3)*. In live mode `solution.py` has Claude rewrite the borrower message (`rewrite_borrower_message`, `:341`). ADR 0004 allows only approved templates, so a message whose `generator` is not the template is held, or the template text is queued instead. Recommended: queue the template text and keep the rewrite for the Borrower view.
- **D8 The outbox governs the outbound channel only** *(audit F11)*. The Borrower view keeps showing every borrower message as it does today; it is the in-app channel and stays simulated. The outbox decides only what leaves the app (the test outbox in v1, SMS in v2). Existing Borrower view tests stay unchanged.

**Open questions for the team** (answer before Gate 0 passes):
1. The limits: one message per Case per day, three reminders per Visit, 08:00–19:00 PH time? Does the bank's compliance team have its own rules?
2. Sample rate: 10% a day, at least one? Who reviews: any officer, or a supervisor?
3. Who may switch autonomy on: any officer, or a supervisor role (not in `officers.py` yet)?
4. Opt-out: which words stop messages ("STOP", "TIGIL", "HUNONG")? Should they also hold every future message for that Case?
5. Is the rule "one wrong message turns it off" right, or should it be a rate over a window?
- **D9 v2 Borrower view shows only what was sent** *(added 2026-12-02)*. The page lists sent follow-ups from the outbox as bank messages. Held and cancelled messages, and every hold reason, stay off the page: reasons such as "flag open" are for officers only (the same rule that keeps flags off the Borrower view today). A held message appears only once it is sent.
- **D10 Stopping from the page is a borrower action** *(added 2026-12-02)*. A "Stop messages" button writes a `borrower_reply`-style event in the borrower's own words (actor `borrower`), so it goes through the same opt-out check as a texted STOP. Nothing else changes: the file, its checklist and the officer's view stay as they are, and the borrower can still reply or bring papers.

## Audit (2026-12-02)
Checked against `main` at `86a5f69`. **Result: PASS WITH CHANGES.** All fixes below are already applied in this plan.

| # | Finding | Severity | Fix |
|---|---|---|---|
| F1 | `Actor` is a fixed literal (`case_engine.py:115`); a new actor needs adding there as well as in the `_append` rules | FIX | Change list, prompt 02 |
| F2 | The decision-word scan (`_guard`, `app.py:515`) runs only on HTTP responses, not on anything sent out | FIX | The outbox runs its own scan (prompt 02); A10 |
| F3 | In live mode Claude rewrites borrower messages (`solution.py:341`), so they aren't only from templates as ADR 0004 assumes | FIX | D7; A15 |
| F4 | Local and demo runs have no Postgres (`case_store.store_kind`), so settings and reviews can't live only in migration 0004 | FIX | File store as well as Postgres, like `officers.py` |
| F5 | Retention deletes cases, events and extractions only (`pg_store.py:241`); reviews would outlive their Case | FIX | Purge extended (prompt 04); A16 |
| F6 | Officer accounts have no roles (`officers.py`), so "supervisors only" needs a schema change | NOTE | Conditional row in the change list, tied to open question 3 |
| F7 | The temporary Vercel demo store has no officer accounts (ADR 0003) | NOTE | Blast radius; verification runs locally |
| F8 | ID and account masking exists now (`masking.mask_numbers`, PR #5) | NOTE | Used by the outbox; A13 |
| F9 | Limits and quiet hours need a controllable clock | NOTE | `decide(..., now)` in PH time, like `purge_expired(now)` |
| F10 | CI runs migrations twice to prove they are repeatable | NOTE | 0004 uses `IF NOT EXISTS` |
| F11 | Unclear whether held messages disappear from the Borrower view | FIX | D8: the outbox governs only the outbound channel |

Event kinds are stored as plain text (`migrations/0001_case_store.sql:28`), so new kinds need no database change.

## Change list
`P/` = `ruri-bot/prototype/`. C = create, M = modify.

| File | Action | Why | Req | Prompt |
|---|---|---|---|---|
| `P/autonomy.yaml` | C | Per-action mode (`manual` / `supervised` / `off`) with limits, per bank and branch | R1, R2, D2 | 01 |
| `P/autonomy.py` | C | Load the policy; `decide(case_state, message, now) -> Send | Hold(reasons)`. Pure, no I/O | R2 | 01 |
| `P/tests/test_autonomy.py` | C | Every hold reason, every limit, quiet hours, defaults | R2, R6 | 01 |
| `P/case_engine.py` | M | Event kinds `message_queued` / `message_sent` / `message_held` / `message_cancelled`; add `dispatcher` to the `Actor` literal (`:115`) and to the rules in `_append` (`:492`); queue a follow-up after each Visit; outbox replay in `get()` | R1, R2, D4–D6 | 02 |
| `P/outbox.py` | C | `Sender` interface and `TestOutbox` (records only); dispatch loop that calls `autonomy.decide`, then its own decision-word scan (`solution.DECISION_WORDS`) and `masking.mask_numbers`, then the sender | R1, R5, D3, D7 | 02 |
| `P/tests/test_outbox.py` | C | Queue → send/hold; idempotency; the timeline verifies; nothing sent while mode is `manual` | R1, R2, D5 | 02 |
| `P/app.py`, `P/gate.py` | M | Officer-only routes: list held messages, send, cancel. Added to `OFFICER_CASE_RE` | R2, D6 | 03 |
| `P/tests/test_held_messages.py` | C | An officer sends a held message; a borrower or signed-out user can't; the model path can't | R2, Hard rule 3 | 03 |
| `P/migrations/0004_autonomy.sql` | C | `autonomy_settings` (scope, action, mode, changed_by, at) and `message_reviews` (case, message, officer, verdict, at), `IF NOT EXISTS` so CI's second migrate is a no-op | R3 | 04 |
| `P/supervision.py` | C | Off switch (set and read mode), daily sample selection, verdicts, "wrong → off" rule. A Postgres store **and** a file store, like `officers.py`, because local and demo runs have no database | R3 | 04 |
| `P/case_store.py`, `P/pg_store.py` | M | Retention: `purge_created_before` also deletes a purged Case's message reviews (and test-outbox records) | R3, DPA | 04 |
| `P/officers.py`, `P/migrations/0004_autonomy.sql` | M | **Only if** open question 3 says "supervisors only": a `role` on officer accounts | R3 | 04 |
| `P/tests/test_supervision.py` | C | Off switch changes behaviour at once; a wrong verdict turns the action off; every change is logged with the officer's name | R3 | 04 |
| `P/static/officer.html` | M | "Agent activity" panel: sent and held messages, today's sample with right/wrong buttons, the off switch | R3 | 05 |
| `P/tests/test_screens.py` | M | New officer-only markers; still none on the Borrower view | R3 | 05 |
| `P/chaser.py` | C | Plain script (no AI): queues reminders for Cases with open items, within limits. Run by cron later | R1, R2 | 06 |
| `P/digest.py` | C | Facts-only list of what was sent and held since the last digest. No ranking | R3 | 07 |
| `P/metrics.py` | M | Per-case and overall: sent automatically, held (by reason), sampled, marked wrong, off-switch changes, Visit-to-message time | R6 | 07 |
| `P/tests/test_autonomy_evals.py`, `evals.md` | C/M | Must-pass eval cases (below) over the 20 synthetic Cases | R6 | 08 |
| `CLAUDE.md`, `GLOSSARY.md`, `P/README.md` | M | The Hard rule 3 exception; terms *Supervised action*, *Held message*, *Off switch*; ops notes | Gate 0 | 09 |
| `P/outbox.py` (`SmsSender`) | M | **v2 only:** real SMS behind an env flag, allowlisted test numbers first | R5 | 10 |
| `P/static/borrower.html` | M | **v2 only:** sent reminders as bank bubbles in the chat; a "Sent to your phone" note on each texted message; a "Stop messages" button and a line on how to stop by text ("Reply STOP, TIGIL or HUNONG"); one line on sending hours (08:00–19:00). Strings in English, Tagalog and Cebuano | R7, D9 | 11 |
| `P/app.py` | M | **v2 only:** the Case read the Borrower view uses returns sent follow-ups only (text, kind, when, channel), never held messages or reasons; the full outbox stays on officer routes | R7, D9 | 11 |
| `P/case_engine.py` | M | **v2 only:** `stop_messages(case_id)`, a borrower action logged in their words; repeated taps are idempotent | R7, D10 | 11 |
| `P/tests/test_borrower_follow_ups.py`, `P/tests/test_screens.py` | C/M | **v2 only:** A17–A20, and that no hold reason or officer-only word reaches the Borrower view | R7 | 11 |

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
| A15 | Live mode, message rewritten by Claude | Template text queued, or held; the rewrite never leaves the app on its own (D7) |
| A16 | A Case purged by retention | Its reviews and outbox records are gone too |
| A17 | **v2:** a reminder is sent | It appears in the Borrower view chat as a bank message, marked "Sent to your phone" |
| A18 | **v2:** a message is held (e.g. a flag is open) | Nothing about it is on the Borrower view, not even the reason; it appears once an officer sends it |
| A19 | **v2:** the borrower taps "Stop messages", or texts STOP / TIGIL / HUNONG | Every later follow-up is held (opted out); the page says messages are stopped; the file and checklist are unchanged |
| A20 | **v2:** the Borrower view in each language | The sending-hours line and the stop instructions show in English, Tagalog and Cebuano |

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
| Retention purge | Reviews and outbox records keyed by Case | Personal data would outlive its Case | 04 extends the purge; A16 |
| Temporary demo store on Vercel | No officer accounts there (ADR 0003) | Supervision can't be shown on that deploy | Demo it locally or on a deploy with a database |

## Prompts
| # | Title | Model | Effort | Depends | Files |
|---|---|---|---|---|---|
| 01 | Autonomy policy and decision function (takes `now` in PH time, so limits and quiet hours are testable) | sonnet | high | Gate 0 | `autonomy.yaml`, `autonomy.py`, `tests/test_autonomy.py` |
| 02 | Outbox, new event kinds, dispatcher actor | **opus** | high | 01 | `case_engine.py`, `outbox.py`, `tests/test_outbox.py` |
| 03 | Held messages: officer send and cancel | **opus** | high | 02 | `app.py`, `gate.py`, `tests/test_held_messages.py` |
| 04 | Off switch, sampling, verdicts, retention | sonnet | high | 02 | `migrations/0004_autonomy.sql`, `supervision.py`, `case_store.py`, `pg_store.py`, `tests/test_supervision.py` |
| 05 | Officer "Agent activity" panel | sonnet | medium | 03, 04 | `static/officer.html`, `tests/test_screens.py` |
| 06 | Reminder script | sonnet | medium | 02 | `chaser.py` |
| 07 | Digest and metrics | sonnet | medium | 04, 06 | `digest.py`, `metrics.py` |
| 08 | Must-pass evals A1–A14 | sonnet | high | 01–07 | `tests/test_autonomy_evals.py`, `evals.md` |
| 09 | Docs, glossary, CLAUDE.md exception | haiku | low | 08, ADR accepted | `CLAUDE.md`, `GLOSSARY.md`, `README.md` |
| 10 | **v2:** real SMS sender | opus | high | v1 done, compliance, bank sign-off | `outbox.py` |
| 11 | **v2:** Borrower view for real messages (reminders, texted marks, stop, sending hours) | sonnet | medium | 10 | `static/borrower.html`, `app.py`, `case_engine.py`, `tests/test_borrower_follow_ups.py`, `tests/test_screens.py` |

Run sequentially: 02 and 03 share `case_engine.py` and the event rules, and every prompt shares the test run. Prompts 02 and 03 use opus because they change the audit trail and who may write what. People review prompts 02, 03 and 09 before merge (CLAUDE.md: decisions, records, audit trail).

## End-to-end verification
Run locally or against a database: the temporary Vercel demo store has no officer accounts.

1. `DEMO_OFFLINE=1 .venv/bin/python -m pytest -q`: the whole suite passes, including A1–A16.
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
- 2026-12-02: audited (PASS WITH CHANGES), 11 findings: 6 FIX, 5 NOTE, all applied. Split into v1 (prompts 01–09, test outbox) and v2 (prompt 10, real SMS).
- 2026-12-02: v1 (prompts 01-09) built on `feature/l3-supervised-autonomy` before ADR 0004 was accepted, at the user's request; kept off `main` until it is. Open questions answered with the plan's defaults (1 a day, 3 reminders per visit, 08:00-19:00, 10% sample with at least one, any signed-in officer may switch, opt-out words stop/tigil/hunong/ayaw na, one wrong turns it off). Changes from the plan:
  - **Reviews live on the Case timeline** (`message_reviewed` events), not a `message_reviews` table: they are logged with everything else and leave with the Case at retention, so the purge needed no change (F5 solved this way). Migration 0004 holds only `autonomy_settings`.
  - **Scope is all Cases or one Case.** The app has no bank or branch field yet; per-branch switches wait for it.
  - **Time-based holds are released by the reminder run** (sending hours and the daily limit); other holds wait for an officer.
  - **Reminders follow only a gap list the borrower got**, and never stack on a message still waiting.
  - **The officer acting is the signed-in account**, not a name typed into a field.
  - **CLAUDE.md is unchanged.** The Hard rule 3 exception is added when the ADR is accepted.
- 2026-12-02: v2 extended with prompt 11, the Borrower view changes needed once real messages go out (R7, D9, D10, evals A17–A20): reminders in the chat, "Sent to your phone" marks, a way to stop messages, and the sending hours. In v1 the Borrower view is unchanged (D8).
- 2026-12-02: on the fork, to stop waiting on the team (branch `feature/l3-v1-finish`):
  - **Officer restyle merged in** (PR #7's branch), so the Agent activity tab has the new look.
  - **Scheduled runs:** Vercel cron `/v2/cron/chaser` (08:05 and 14:00 PH) and `/v2/cron/digest` (07:00 PH), behind `CRON_SECRET` (fail closed). `autonomy.yaml` was added to the Vercel bundle; v1 had left it out.
  - **Pilot metrics:** follow-up figures on the metrics tab and in the Sheets export (the CSV already had them).
  - **Prompt 11 built against the test outbox:** reminders and "Sent to your phone (test)" notes, sending hours, and a Stop button that sends the borrower's own words through the opt-out check. The case view shows held messages only to a signed-in officer; everyone else gets the sent ones (D9).
  - **CLAUDE.md:** carries the Hard rule 3 and human-gate exception, marked proposed and fork-only.
  - **Engine clock:** case-log timestamps now come from it (real time by default), so the daily limits behave the same in tests on any date.
  - **Still not done:** real SMS (prompt 10: needs compliance and the bank), switches per bank or branch (no such field yet), a supervisor role (the default answer lets any officer switch), and the MCP tool.
- 2026-12-02: fitted to the team's chaser list (eval 16) on the fork (branch `feature/chaser-list-reminders`, eval 21; numbered 20 when built, moved when the team added its own case 17). The reminder run now reminds only Cases on the chaser list, with one threshold (`remind_after_silent_days: 3` in `autonomy.yaml`); before, it reminded every open Case daily. `/v2/chaser-list` gains a `follow_up` object per row and `reminder_silent_days`; without `silent_days` it uses the reminder threshold. The officer screen's chaser list shows each Case's follow-up state and a Send button for held messages. User approved the contract change and the two edited tests (`test_chaser_list.py` FACT_KEYS; the cron test moves the clock 3 days).
