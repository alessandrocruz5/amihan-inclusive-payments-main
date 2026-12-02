---
type: plan
kind: feature
status: done
version: v1 = a safe presenter-led pitch (prompts 01–07); v2 = visual consistency (prompt 08)
repo: amihan-inclusive-payments-main
delivery: local
base: main
sprint:
epic:
created: 2026-12-02
risk: medium
prompts: 8
graph_built: none
tags: [plan, demo, ui, officer-screen, borrower-view, hermes]
---
# Demo hardening: a presenter-led pitch with no dead ends, and the agent's loop on screen

| Version | What it delivers | Prompts | Needs before it starts |
|---|---|---|---|
| **v1** | A presenter can start a clean **demo run**, open any of the 21 synthetic scenarios by name, watch both screens update on their own, **replay the agent's loop** step by step with who did each step (code, a reading, a person), and follow a written runbook that includes the Telegram segment and a fallback for every failure. | 01–07 | Nothing outside the team. The two additive API fields (D3) were approved by the user on 2026-12-02; tell the team in the PR. |
| **v2** | The officer screen speaks with one visual voice: tokens only, one button system, the officer decision and status words from `GLOSSARY.md`, and DESIGN.md describing the look the app really has. | 08 | v1 |

## Request
> demo hardening with ui/ux, agentic solutions, etc.

Clarified on 2026-12-02 (two rounds of questions):
- **Demo format:** a live pitch, driven by a presenter.
- **UI scope:** the officer screen, borrower-view polish (leftovers only, no new borrower features), and the Telegram (Hermes) officer flow.
- **"Agentic solutions":** make the agent loop visible, and a scenario switcher. No new agent powers, no MCP write tools.
- **Timeline:** no fixed date, so the plan is split into versions.
- **Demo reset:** a new demo run with no deletes.
- **Contracts:** both additive fields approved.
- **Design authority:** the current Higala look.

| # | Requirement |
|---|---|
| R1 | **Clean start, no deletes.** One action starts a new demo run: it opens the standard seeded Cases and the Open cases list shows only this run's Cases (with "Show all"). Nothing is deleted; the Case timelines stay intact. |
| R2 | **Scenario switcher.** The presenter picks any of the 21 synthetic scenarios by what it shows (for example "Altered document: clearance date overwritten"), grouped by category, and opens it in one click with visible progress. The expected result is never shown. |
| R3 | **No dead ends on the officer screen.** Every load has a loading state, an empty state and a readable error placed next to the control that failed; a double click never opens two Cases; no native `confirm()` dialogs; it works at projector size (1280×720 and up) and at phone width (360px) without the page scrolling sideways. |
| R4 | **Both screens stay current on their own.** The open Case, the Open cases list and the Borrower view refresh while visible. A refresh never writes anything; in particular it never records an officer view. An officer can't record a decision on a Loan file that is older than the server's. |
| R5 | **The agent's loop is visible.** On the Loan file, a "Replay the loop" view steps through the latest loop iteration from the recorded Case timeline (Plan, Look up, Read, Check, Ask or Hand to the officer). Each step shows its citations and who produced it: code, a recorded reading, a Claude reading, or a person. It is labelled as a replay of the record, never as live thinking. |
| R6 | **Borrower view polish.** No raw script errors, a busy state on every action, the officer's request or decision appears without a reload, no native `confirm()`, no sideways scroll at 360px. No new borrower features. |
| R7 | **Telegram segment and runbook.** A presenter runbook with the pitch beats, the setup checklist, the Telegram (Hermes) segment with safe questions, and a fallback for each failure. The Hermes must-pass checks are re-run before a pitch, including H16 on C21. |
| R8 | **v2: one visual voice.** Officer screen colours from tokens only, one button system, decision words "Approved / Declined / More info requested" everywhere a recorded decision is shown, and DESIGN.md's project section rewritten to describe the Higala look. |
| R9 | **No Hard rule weakens.** Nothing new decides, scores or ranks; a refresh writes nothing; the Borrower view never carries officer-only content; synthetic data only. |

## Context used
- `CLAUDE.md` Hard rules 1–11, "When Unsure, Stop and Ask" (contract changes), "Before You Say Done", Coding conventions (keep the 6-document demo working; write the eval case first).
- `SUMMARY.md` "Status (2026-12-02)" and the known gaps: the open Borrower view, no timed follow-up beyond the chaser list.
- `docs/plans/_index.md` and the two in-flight plans:
  - `2026-12-02-borrower-chat-voice`: v1 and v2 are built and own the Borrower view's features. This plan only polishes them (R6).
  - `2026-12-02-supervised-autonomy`: v1 is built and owns the Agent activity tab. This plan only replaces its `confirm()` dialogs and adds its empty and error states.
- `docs/hermes/telegram-evals.md` (H1–H22) and `telegram-eval-runs.md`: the first run left H16 pending for want of an instruction-carrying Case. C21 now exists (eval case 26).
- **Read-only UX audit of `static/officer.html`, `static/borrower.html`, `static/ruri.js` and `static/ruri.css`**, delegated in this session and spot-checked:
  - Neither screen polls (no `setInterval` anywhere: verified).
  - A queue-row click always calls `startCase`, which opens a new Case (`officer.html:989`: verified).
  - The guided demo is hard-coded to C10 (`officer.html:692-720`: verified).
  - `statusBanner` ignores `r.ok` (`ruri.js:37`).
  - There are native `confirm()` calls at `officer.html:469, 496, 1130` and `borrower.html:646` (verified).
  - `names.length` is read without a guard at `borrower.html:482` (verified).
  - The Open cases table has 7 columns in a half-width `.grid2` cell (`ruri.css:94`).
  - Agent activity stays on "Loading..." if `/v2/autonomy` fails (`officer.html:450, 355`).
  - Colours are hard-coded outside the tokens (`officer.html:23-28, 75-100`; `ruri.css:171`).
  - Decision words are inconsistent (`officer.html:259-261, 618, 988, 848, 1064, 1083`).
- Code:
  - `P/app.py:603-610` `v2_cases`: the picker's source; open route. `P/app.py:505` `_cases_file`.
  - `P/samples_20/expected_20.json`: each case's `category` and `note`, plus top-level `categories` (5 ids with counts).
  - `P/app.py:737-757` `DEMO_SEED` and `_seed_demo_cases`: the five standard Cases (C01 opened by chat, C07, C10, C13, C19).
  - `P/app.py:884-898` `engine_open`: `POST /v2/engine/cases` is open to borrowers. Synthetic samples use recorded readings even in live mode, and live caps (`P/caps.py`) apply only to live calls, so opening scenarios costs nothing.
  - `P/app.py:1015-1018` `engine_list` and `P/case_engine.py:1539-1553` `list_cases`: the Open cases list. It has no time field today and replays every Case on each call.
  - `P/case_engine.py:141` `Actor`: `system`, `borrower`, `officer`, `lookup`, `process`, `solution`, `planner`, `dispatcher`. `:98` `EVENT_KINDS`. `:173` `CaseState` (strict, frozen). `:1368-1454` `get()` replays events; `evs[0]` is always `case_opened`.
  - `P/case_engine.py:900` writes extraction events with source `process.<tool>[<reader>]` (the reader is `offline`/sidecar or `live`). Checks, gaps and flags come from actor `process` (`:907-914`), lookups from actor `lookup` (`:739-743`), plans from actor `planner`.
  - `P/app.py:820-835` `_engine_view`: the single-Case payload, also read by the MCP `get_case` tool. **Not changed by this plan.**
  - `P/static/officer.html:534-560` `startCase`, `loadEngineCase` and `logOfficerView`, where `viewed` holds `case#round#replies` keys. `:965-978` `show()` calls `logOfficerView()`. `:1117-1143` is the decision submit: it posts `/officer-view` when the officer hasn't viewed `last`, then `/officer-decision` with `last.loan_file_sha256`; the server answers 409 on a newer file. `:866-912` `renderLoop`.
  - `P/static/officer.html:109-110` and `P/static/borrower.html:13-14`: a `window.fetch` wrapper sends any 401 to `/login`.
  - `P/static/ruri.js:14-25` `getJSON` (handles non-JSON and maps 413/429/503 to text); `:36` `statusBanner`.
  - `P/gate.py:43-58` `needs_officer`: `/v2/cases` and `GET /v2/engine/cases/{id}` are open; `GET /v2/engine/cases` and `…/events` are officer-only.
  - `P/tests/test_screens.py:33-36` scans `borrower.html` and `ruri.js` for officer-only words. These are matched in lower case: `/officer-decision`, `/officer-view`, `/policy-search`, `name="act"`, `approve`, `decline`, `record decision`, `flags`, `flags for officer`, `reason`, `case timeline`, `/events`, `/v2/metrics`. `:78` checks `getJSON`'s 413/429/503 text.
  - Consumers of `list_cases()`: `app.py:750, 1018`, `case_engine.py:1474`, and the check scripts. Replay equality `eng2.get(id) == eng.get(id)` is asserted in `check_case_engine.py:326`, `check_planner.py:218` and `check_replies.py:154`.
  - MCP server routes (`ruri-bot/mcp-server/appclient.go:31-36`): it never calls `/v2/cases` or `GET /v2/engine/cases`.
- Git: `31154ca` ("Give the officer screen Higala's look") is the current visual intent. DESIGN.md's project section (red officer band, square corners) predates it.
- Graph: none (`graphify-out/` absent). Blast radius by grep.

## Options
How the presenter gets a clean state:

| Option | Cost | Time | Risk | Maintenance | Compliance |
|---|---|---|---|---|---|
| A. **New demo run, no deletes**: open a fresh seeded set and filter the list by run start | One additive field, front-end only otherwise | Small | Low; the list grows per rehearsal (mitigated by retention on a demo deployment) | Low | Keeps every timeline (Hard rule 8) |
| B. Wipe and reseed through an officer-only route | A new destructive route | Small | High: deletes audit records; cannot run on the Neon live site | Medium: a delete path to guard forever | Fights Hard rule 8 |
| C. A separate `DEMO_EPHEMERAL_STORE` deployment | Config only | Small | High: officers can't sign in there, and per-instance temp stores split the phone from the laptop | Low | Fine |

**Recommendation:** A. It keeps the audit trail and works on the store the live site uses. **Chosen:** A (2026-12-02).

## Decisions
- **D1 A demo run is a time marker, not a store.** "Start a new demo run":
  - It opens the standard seed set (the same five Cases as `app.py` `DEMO_SEED`, with C01 opened by chat) through the existing `POST /v2/engine/cases`.
  - It stores the first new Case's `opened_at` (server time) in the presenter's browser.
  - The Open cases list then shows only Cases opened at or after that time, including ones a borrower opens from a phone.
  - "Show all Cases" removes the filter. Nothing is deleted, and nothing new is stored on the server.
- **D2 The scenario switcher is the existing picker, made legible.**
  - The `#case` select groups the 21 scenarios by category, with each option labelled by its applicant and note, and the selected scenario's note shown under the select.
  - "Open new case" shows progress beside the button and its error beside it too.
  - The expected result (`expected_status`, checklist, gaps, flags) never leaves the server, so the demo shows the agent's result, not the answer key.
- **D3 Two additive fields, approved by the user (2026-12-02).**
  - `GET /v2/cases`: each case gains `category` and `note` from `expected_20.json`, and the response gains `categories` (category id → count).
  - `GET /v2/engine/cases`: each row gains `opened_at` (the `at` of its `case_opened` event).
  - Nothing is renamed or removed. `_engine_view` (the single-Case payload the MCP server reads) is unchanged. Tell the team in the PR description (CLAUDE.md, Contracts).
- **D4 Refreshing never writes.**
  - Polls are reads only (`GET /v2/engine/cases/{id}`, `GET /v2/engine/cases`), and run only while the page is visible.
  - When the open Case changed, the officer screen shows a bar ("New activity on this Case: Show it") instead of re-rendering. The officer's click calls `show()`, which may log an officer view, as today.
  - **A poll never calls `logOfficerView`**, because `officer_viewed` gates decisions (Hard rule 3: only a person's action counts).
  - The Borrower view re-renders on change, since it writes nothing on render.
- **D5 No decision on a stale file.** While the server has a newer Loan file round than the one on screen, Record decision is disabled with "A newer Loan file arrived. Press Show it first." The server's 409 stays as the backstop.
- **D6 The replay is labelled as a replay.**
  - "Replay the loop" reads the officer-only `…/events` for the open Case and steps through the latest iteration's recorded events, one at a time (auto-advance or Next).
  - Each step carries a badge from its actor and source:
    - `planner` → "Plan (code)";
    - `lookup` → "Look up by ID (code)";
    - `process` extraction with a `[live]` source → "Read by Claude";
    - other extractions → "Recorded reading";
    - `process` check, gap or flag → "Check (code)";
    - `solution` `borrower_message` → "Ask the borrower" (template, or "Claude rewrite, validated" when the payload says so);
    - `borrower` or `officer` → "Person".
  - The heading says "Replay of the recorded Case timeline". It invents nothing and shows each event's citations.
- **D7 `ask()` replaces native `confirm()`.**
  - It is a shared `<dialog>`-based confirmation in `ruri.js`, keyboard-accessible, and returns a Promise of true or false.
  - The officer decision confirm keeps its exact wording ("This closes the case and is written to the Case timeline permanently.").
  - The Stop-messages confirm on the Borrower view keeps its translated `t('stopConfirm')` text.
- **D8 Polls keep the existing 401 behaviour** (a redirect to `/login`). The officer session lasts a working day, so the runbook says to sign in fresh right before the pitch. This avoids changing both pages' fetch wrappers.
- **D9 The Higala look is authoritative** (user, 2026-12-02). v2 rewrites DESIGN.md's project section to match `31154ca`, not the other way round.
- **D10 Telegram is docs only.** Hermes runs on its own EC2 box. This plan adds the presenter's Telegram segment and a pre-pitch subset of H1–H22 (with H16 on C21). It changes no MCP tool, no SOUL.md and no allowlist (CLAUDE.md: widening who can reach the agent needs a stop-and-ask).
- **D11 Eval cases 29–32** (rows written in prompt 07; tests written in each prompt):
  - 29: scenario labels and the run filter.
  - 30: a refresh never writes, and there is no decision on a stale file.
  - 31: the loop replay invents nothing, and the Borrower view stays free of officer words.
  - 32: Borrower view refresh and polish.
- **D12 Audit fixes (Codex audit, 2026-12-02, PASS-WITH-CHANGES):**
  - Prompt 01 runs on opus/high. It touches `CaseState`, the case engine's replay and `app.py`. This repo's CLAUDE.md has no `## High-stakes paths`, so this follows workflow §1's fallback (auth and shared code). The audit had cited the sibling repo's profile.
  - End-to-end verification adds `compileall`. It isn't a listed project command here, but it's cheap and it passes on the current tree.

**Assumptions:**
- Polling every 5 s for the open Case and every 15 s for the Open cases list is light enough on Vercel and Neon for one presenter and one phone. Each poll replays the Case and verifies its chain (`_engine_view` calls `verify`). Safe for a pitch; the audit should challenge it for a shared demo URL.
- `CASE_RETENTION_DAYS=1` is set only on a **dedicated demo deployment with its own Neon branch**, never on the team's shared live database without the team's agreement. It keeps the list short across rehearsals.
- The guided demo (C10) keeps working unchanged: its step 1 still opens a new C10 inside the current run, which is fine.
- Front-end behaviour is verified by marker tests on the served pages (the `test_screens.py` pattern) plus a browser check at 1280×720 and 360px. The repo has no browser test runner, and adding one is out of scope.

**Non-goals:**
- New agent powers, or MCP write tools (`attach_document`, `update_checklist`, `draft_loan_packet`, `queue_borrower_sms`).
- Any change to the officer decision rules, the decision endpoint, `_engine_view` or the MCP server.
- New Borrower view features (voice, translation, the chat layout); those belong to `borrower-chat-voice`.
- Changes to Agent activity's behaviour (that belongs to `supervised-autonomy`), other than its dialogs and its empty and error states.
- Showing expected results or scoring the agent live.
- Server push (SSE or WebSocket), a cheaper "has it changed" endpoint, a demo-only store, deleting Cases, and Hermes configuration changes.

## Change list
`P` = `ruri-bot/prototype`.

| File | Action | Why | Req | Prompt |
|---|---|---|---|---|
| `P/app.py` | M | `/v2/cases` gains `category` and `note` per case and `categories` (D3) | R2 | 01 |
| `P/case_engine.py` | M | `CaseState.opened_at`, set in `get()` from `case_opened`; `list_cases` rows gain `opened_at` (D3) | R1 | 01 |
| `P/tests/test_demo_run.py` | C | Eval 29: the scenario fields, no answer key, `opened_at` matches the timeline | R1, R2 | 01, 03 |
| `P/static/ruri.js` | M | `watch()` poller, `ask()` dialog, `notice()`, and `statusBanner` checks `r.ok` | R3, R4, R6 | 02 |
| `P/static/ruri.css` | M | Dialog, notice and stale-bar styles; tables scroll inside their wrapper; projector widths | R3, R6 | 02 |
| `P/tests/test_shared_ui.py` | C | Markers for `watch`, `ask` and `statusBanner`; `ruri.js` stays free of officer words | R3, R4 | 02 |
| `P/static/officer.html` | M | Demo run, labelled switcher, queue dedupe, loading, empty and error states, full-width Open cases | R1, R2, R3 | 03 |
| `P/static/officer.html` | M | Polling with the "New activity" bar, the stale-file guard, `ask()` replacing `confirm()` (D4, D5, D7) | R3, R4 | 04 |
| `P/tests/test_live_refresh.py` | C | Eval 30: a GET of the Case and the list writes no event; markers for the bar and the guard; no `confirm(` | R4 | 04 |
| `P/static/officer.html` | M | "Replay the loop" panel on the Agent loop card (D6) | R5 | 05 |
| `P/tests/test_loop_replay.py` | C | Eval 31: the actor-to-badge vocabulary on the officer page only; every badge maps to a real actor | R5, R9 | 05 |
| `P/static/borrower.html` | M | Polling, guards, busy states, `ask()`, 360px | R6 | 06 |
| `P/tests/test_borrower_chat.py` | M | Eval 32: markers for the polling and no `confirm(`; the officer-word scan still passes | R6 | 06 |
| `docs/demo/pitch-runbook.md` | C | Presenter runbook: setup, beats, the Telegram segment, fallbacks | R7 | 07 |
| `evals.md` | M | Rows 29–32 | R1–R6 | 07 |
| `docs/hermes/telegram-evals.md` | M | "Before a pitch" subset, with H16 on C21 | R7 | 07 |
| `SUMMARY.md` | M | Status line: the demo run, the replay, the runbook | R7 | 07 |
| `P/static/officer.html` | M | v2: tokens, one button system, decision words | R8 | 08 |
| `P/static/ruri.css` | M | v2: shared button classes, tokens for stray colours | R8 | 08 |
| `DESIGN.md` | M | v2: rewrite "Project adaptations" to describe the Higala look | R8 | 08 |

## Blast radius
**Risk:** medium.
- `case_engine.py` is the audit-trail module and a hub (the change is one derived read field).
- `officer.html` holds the decision card and the officer-view logging that gates decisions.
- No write path, decision rule, or MCP contract changes.

| Affected | Kind | Via | Breaks? | Mitigation |
|---|---|---|---|---|
| `CaseState` (strict, frozen) | Direct | New optional field `opened_at` | No: defaulted. Built only in `get()` (`case_engine.py:1454`) | — |
| Replay equality in `check_case_engine.py:326`, `check_planner.py:218`, `check_replies.py:154` | Non-graph | `eng2.get == eng.get` | No: `opened_at` comes from the stored event, so it is deterministic | Run the check scripts (01 Done when) |
| `list_cases()` consumers (`app.py:750, 1018`, `case_engine.py:1474`, the check scripts) | Direct | Dict rows gain a key | No: additive; nothing compares key sets | — |
| `GET /v2/engine/cases` (officer-only) | Non-graph contract | +`opened_at` | No: the only consumer is `officer.html`; the MCP server doesn't call it | Team note in the PR |
| `GET /v2/cases` (open) | Non-graph contract | +`category`, `note` per case; +`categories` | No: `officer.html`, `borrower.html` (`applyWho`) and `check_v2_api.py:146` read ids only | The test asserts no `expected_status`, `checklist`, `gaps` or `flags` leak |
| `_engine_view` and MCP `get_case` | Non-graph contract | — | Not touched | Non-goal |
| `officer_viewed` semantics (decision guard) | Known risk | Polling | **Would break** if a poll called `show()` or `logOfficerView()` | D4: the bar plus a click; eval 30 |
| Decision submit (`officer.html:1117-1143`) | Direct | Stale `current` after a poll | **Would** produce a 409 or a decision on an unseen file | D5 guard; the server 409 stays |
| Guided demo (`officer.html:684-760`) | Direct | `startCase`, the queue dedupe, `show()` | No if the dedupe lives in the queue-row handler, not in `startCase` | Prompt 03 says so explicitly |
| Deep links (`officer.html:506-531`) | Direct | The picker rebuild | No if the `#case` value stays the sample id | Prompt 03 keeps the values |
| `test_screens.py:33` officer-word scan | Non-graph | New text in `ruri.js` and `borrower.html` | Would break if new strings say "reason", "approve", "flags"… | Each prompt lists the banned words |
| `test_screens.py:19` borrower markers and `SIGN_IN_ON_401` | Non-graph | `borrower.html` edits | No if the ids and the 401 wrapper are kept | Prompt 06 lists them |
| `test_screens.py:78` `getJSON` 413/429/503 | Non-graph | `ruri.js` edits | No: `getJSON` is not changed | Prompt 02: do not touch `getJSON` |
| Agent activity (supervised-autonomy) | Direct | `confirm()` → `ask()`, empty and error states | No behaviour change | Same routes, same payloads |
| Vercel and Neon load | Non-graph | Polls replay and verify a Case | Low for one presenter | Assumption; visibility-gated, backoff to 60 s |
| `CASE_RETENTION_DAYS` | Non-graph env | Runbook advice | Would purge team Cases if set on the shared DB | The runbook restricts it to a dedicated demo deployment |
| 6-document v1 demo (`/check`, `run()` `officer.html:1166`) | Regression baseline | — | Not touched | Full pytest run |

**Known risks in the touched area:**
- The Borrower view is open to anyone with the link (SUMMARY known gaps), so new borrower-side text must stay free of officer content.
- `list_cases` replays every Case on each call, so the list slows as Cases accumulate. The run filter is client-side and doesn't reduce server work; this is why the retention advice exists.
- The live site's Neon holds the team's Cases. Rehearsals add Cases there unless a demo deployment is used.

## Prompts
| # | Title | Version | Model | Effort | Depends | Group | Files |
|---|---|---|---|---|---|---|---|
| 01 | Scenario labels and `opened_at` | v1 | opus | high | — | A | app.py, case_engine.py, tests/test_demo_run.py |
| 02 | Shared poller, dialog and notice | v1 | sonnet | medium | — | B | ruri.js, ruri.css, tests/test_shared_ui.py |
| 03 | Demo run, scenario switcher, no dead ends | v1 | sonnet | high | 01, 02 | C | officer.html, tests/test_demo_run.py |
| 04 | Live refresh without writes; stale-file guard | v1 | opus | high | 03 | D | officer.html, tests/test_live_refresh.py |
| 05 | Replay the loop | v1 | sonnet | high | 04 | E | officer.html, tests/test_loop_replay.py |
| 06 | Borrower view polish | v1 | sonnet | medium | 02 | D′ | borrower.html, tests/test_borrower_chat.py |
| 07 | Pitch runbook, eval rows, Telegram pre-pitch checks | v1 | sonnet | medium | 03, 04, 05, 06 | F | docs/demo/pitch-runbook.md, evals.md, docs/hermes/telegram-evals.md, SUMMARY.md |
| 08 | v2: one visual voice | v2 | sonnet | medium | 07 | G | officer.html, ruri.css, DESIGN.md |

Groups:
- 01 and 02 can run in parallel (disjoint files: Python vs static).
- 06 (group D′) runs after 02 and may run beside 04, since they touch different files. Each prompt runs the full pytest suite, so run them one after the other if the working tree is shared.
- 03 → 04 → 05 → 08 are serial because they share `officer.html`.

**Why opus:**
- 01 changes `CaseState` and `CaseEngine.get()` in `case_engine.py`, which the timeline replay and chain checks depend on, and it edits `app.py`, which holds the officer session gate. (Audit 2026-12-02 FIX.)
- 04 changes how the officer screen refreshes around `logOfficerView` and the decision submit. `officer_viewed` gates decisions (Hard rule 3), so a subtle mistake there records a view or a decision no person made.

## End-to-end verification
```bash
cd ruri-bot/prototype
DEMO_OFFLINE=1 .venv/bin/python -m pytest -q
.venv/bin/python -m compileall -q -x '\.venv' .
for f in check_lookup check_process check_case_engine check_planner check_policy_search \
         check_replies check_solution check_metrics check_recommendations check_application check_sheets; do DEMO_OFFLINE=1 .venv/bin/python $f.py; done
# the new eval cases
DEMO_OFFLINE=1 .venv/bin/python -m pytest -q tests/test_demo_run.py tests/test_shared_ui.py tests/test_live_refresh.py tests/test_loop_replay.py tests/test_borrower_chat.py tests/test_screens.py
# server checks
DEMO_OFFLINE=1 .venv/bin/python -m uvicorn app:app --port 8000 &
.venv/bin/python check_samples.py http://127.0.0.1:8080
OFFICER_PASSWORD=... .venv/bin/python check_v2_api.py http://127.0.0.1:8080 --officer demo.officer
```
Browser walkthrough (the runbook's dress rehearsal, at 1280×720 and on a 360px phone):

| Req | Check |
|---|---|
| R1 | "Start a new demo run" leaves exactly the five seed Cases in Open cases; "Show all" brings back the earlier ones. |
| R2 | The picker shows five category groups with notes; opening C19 shows progress, then its Loan file; a double click opens one Case. |
| R3 | With the network throttled offline, each tab shows a readable error beside its control, never "Loading..." forever. |
| R4 | A borrower reply sent from the phone shows "New activity" on the officer screen within about 5 s. Clicking Show it adds one `officer_viewed` (Case timeline); waiting adds none. Record decision is disabled until Show it. |
| R5 | "Replay the loop" on C21 steps through Plan → Look up → Read → Check (with the instruction flag) → Ask, each step with a badge and citations. |
| R6 | The officer's "More info requested" appears on the phone without a reload, and Stop messages uses the in-page dialog. |
| R7 | The runbook's Telegram segment is run against a demo-run Case, and the pre-pitch H-subset passes. |
| R3, R6 layout | Repeatable viewport check, for `/` (officer, signed in) and `/borrower`, at 1280×720 and at 360px (browser devtools device mode): the page has no sideways scroll (`document.documentElement.scrollWidth <= clientWidth`, run in the console), and the key controls stay visible without scrolling sideways: the officer picker and Open cases table, the Record decision buttons, the Borrower reply box and Send. Result: **not yet run** (no browser runner here; record the date and who ran it). |
| R8 (v2) | No hard-coded colour outside `:root` tokens in `officer.html`; recorded decisions read "Approved / Declined / More info requested". |

## Rollback
- Each prompt is a separate local change: revert its files with `git checkout -- <files>` before commit, or `git revert` after.
- 01 is additive (two fields); removing it breaks 03's run filter and labels, so revert 03 with it.
- 02–06 are front end and tests only.
- 07 and 08 are docs and CSS.
- Nothing migrates data, and nothing is deleted.

## Log
- 2026-12-02: planned. Two clarify rounds:
  - format: presenter-led;
  - scope: officer screen, borrower polish, Telegram;
  - agentic: visible loop and scenario switcher;
  - timeline: none (versions);
  - reset: option A;
  - contracts: approved;
  - design: Higala look.
- 2026-12-02: audited (Codex, PASS-WITH-CHANGES), 2 fixes applied: prompt 01 to opus, compileall added to the end-to-end check.
- 2026-12-02: applied Codex audit (2 applied, 0 disputed)
- 2026-12-02: build started; rollback point b87d72910d48c88b4f5e3f25ca3459d8f698f0b4.
- 2026-12-02: 01 done (opus, 0 retries): `/v2/cases` gains category, note and categories; `CaseState.opened_at` and `list_cases` rows carry it; eval 29 part 1 in tests/test_demo_run.py (4 tests). Full suite 376 passed, 71 skipped (Postgres: pgserver has no wheel on this Mac).
- 2026-12-02: 02 done (sonnet, 0 retries): ruri.js gains watch, ask, notice; statusBanner checks r.ok and shows an offline message; dialog/notice CSS; tests/test_shared_ui.py (4 tests). Full suite 380 passed, 71 skipped. Not browser-tested (no runner).
- 2026-12-02: 03 done (sonnet, 0 retries): officer.html gains Start a new demo run (marker in localStorage with in-memory fallback), run filter and Show all Cases, grouped scenario picker with note, startCase progress, #runErr and a one-at-a-time guard, queue rows reuse the newest open Case, readable queue and Agent activity errors, full-row Open cases and queue, short-screen hero rule; eval 29 part 2 (6 tests in tests/test_demo_run.py). Full suite 386 passed, 71 skipped (one unrelated test_officer_notices failure on the first run, not reproduced in two reruns). JS syntax checked with node; not browser-tested (no runner). Deviation: the Synthetic intake queue also spans the full row, so the Open cases table does not leave an empty half beside it.
- 2026-12-02: 04 done (opus, 0 retries): officer.html polls the open Case every 5 s (reads only; a change shows "New activity on this Case · Show it", never show() or logOfficerView), polls Open cases every 15 s on the Cases tab (scroll and row focus kept), stale-file guard in actHint and the submit handler, the server's stale 409 shown as "This Loan file changed…", all three confirm() replaced by ask() (decision text unchanged); eval 30 in tests/test_live_refresh.py (8 tests). Full suite 394 passed, 71 skipped. JS syntax checked with node; not browser-tested (no runner). Addition beyond the prompt: the submit handler no longer adopts the /officer-view answer as `current` when it carries a newer file than the one on screen; it stops with the Show it bar, so a second click can't decide on an unseen file. Known: an officer's own policy search or chaser Send on the open Case also raises "New activity" (the timeline did change).
- 2026-12-02: 05 done (sonnet, 0 retries): officer.html Agent loop card gains Replay the loop: one GET of `…/events`, the latest plan..plan_outcome iteration plus its visit's borrower_message, steps shown every 1200 ms with Pause/Play, Next, Show all (no auto-advance under prefers-reduced-motion), closed on show(), tab change and a second click; eval 31 in tests/test_loop_replay.py (16 tests). Full suite 418 passed, 71 skipped. JS syntax checked with node and the step mapping run on the real C10 and C21 events; not browser-tested (no runner). Deviations from the prompt, from real payloads: the live reader label is `[live:<model>]`, so the page matches `\[live(:…)?\]`; the outcome is `payload.next` (not `payload.outcome.next`); the plan has no summary, so it shows the step count; a gap event is one item, so each shows its item and status; `lookup.search_policy` gets its own badge "Policy search (code)" because it is a search, not an exact lookup (Hard rule 11). The flagged text is never shown. Known: the open-Case poll (04) is unaffected; a replay never calls show().
- 2026-12-02: 06 done (sonnet, 0 retries): borrower.html polls the open Case every 5 s with watch() (reads only; skipped while a send is in flight; shows the change unless the reply box is both filled and focused, then a "Show it" notice), `(x || [])` guards on rounds, files, replies, officer_actions, `failWith` shows `somethingWrong` for a TypeError and logs the detail, `isBusy` guard on every action, Stop messages uses ask() with stopYes/stopNo; new keys in en, tl and ceb; wrap rule on the case line and the papers list for 360px; eval 32 (2 tests in tests/test_borrower_chat.py). Full suite 420 passed, 71 skipped. JS syntax checked with node; not browser-tested (no runner). Known: `last = j.rounds[…]` in show still assumes at least one round (a Case always has one).
- 2026-12-02: 07 done (sonnet, 0 retries): created docs/demo/pitch-runbook.md (setup, ten-minutes-before, 8 beats, Telegram segment, failure table); evals.md rows 29–32; telegram-evals.md "Before a pitch"; SUMMARY.md status line and path row. Every UI label the runbook names was grepped in officer.html. Full suite 420 passed, 71 skipped. Docs only. Deviation: the runbook's demo run list names C01, C07, C10, C13, C19 (the `DEMO_RUN` set in officer.html).
- 2026-12-02: 08 done (sonnet, 0 retries): officer.html has no bare hex (amber/red edge, on-dark tints and `--on-accent` tokens; the undefined `--line` is now `--hair`); `ruri.css` gains 8 `:root` tokens and the officer button family under `body.officer` (`.alt`, `.small`, band button), so the Borrower view is unchanged; recorded decisions read Approved / Declined / More info requested / Pending through `decisionWord` and `ACT`; 'synthetic sample' and 'needs officer' are neutral pills; DESIGN.md project section rewritten. Full suite 420 passed, 71 skipped. JS syntax checked with node; not browser-tested (no runner). Deviation: the prompt allowed one new token; eight were added because the three amber/red edge colours and four on-dark tints each had a distinct value.
- 2026-12-02: applied Codex test review (6 applied, 0 disputed; the user approved the node harness and ## Commands despite the plan's no-browser-runner call): tests/js/harness.js + tests/test_js_behaviour.py (node, fake DOM and timers, recorded C10/C21 events) cover poller, dialog, run filter, demo-run handler, replay, open-Case poll and Borrower poll/busy; tests/test_demo_run.py part 3 covers runbook/eval-doc consistency and officer tokens; evals.md case 33; CLAUDE.md gains ## Commands. Fix found by the harness: officer.html Start a new demo run now holds its guard from the first click (two clicks during the dialog opened ten Cases).
- 2026-12-02: applied Codex test review, second section (2 applied, 1 disputed part): added a repeatable 1280×720 / 360px viewport check to the end-to-end table (result not yet run, no browser runner); tests/test_demo_run.py gains `test_design_md_project_section_describes_the_higala_look`. Disputed: the literal absence check for the red-header/datasheet text, because DESIGN.md names them legitimately as what the section overrides; the test asserts they appear only as overridden, never as the app's look.
