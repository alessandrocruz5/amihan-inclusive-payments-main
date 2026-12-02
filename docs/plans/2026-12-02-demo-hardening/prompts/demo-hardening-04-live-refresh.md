---
type: prompt
plan: "[[2026-12-02-demo-hardening]]"
id: 04
unit:
status: todo
model: opus
effort: high
depends_on: [03]
parallel_group: D
files:
  create: [ruri-bot/prototype/tests/test_live_refresh.py]
  modify: [ruri-bot/prototype/static/officer.html]
  delete: []
---
# 04 · Officer screen refreshes on its own, never writes, and never decides on a stale file

## Task
In `ruri-bot/prototype/static/officer.html`, using `watch()` and `notice()` from `ruri.js` (prompt 02):

1. **Poll the open Case** every 5000 ms while a Case is open on the Cases tab.
   - Use `watch(async () => { … }, 5000)`. Call `GET /v2/engine/cases/{current.engine_case_id}` with `getJSON`.
   - Compare the response with `current`. It changed if `audit.events` differs, or the number of `rounds`, or `replies.length`, or `outbox.length` (if present).
   - **When it changed, do not call `show()` and do not call `logOfficerView()`** (plan D4).
     - Keep the response in a variable `pending`.
     - Call `notice('New activity on this Case', 'info', { label: 'Show it', onClick: () => show(pending) })`. Show it is a person's click, so `show()` may log an officer view, as it does today.
   - Stop the watcher (`stop()`) and start a new one whenever `current` changes to another Case.
   - Clear the notice when `show()` runs.
2. **Poll the Open cases list** every 15000 ms while the Cases tab is active, with `watch(loadSessions, 15000)`.
   - `loadSessions` is read-only (`GET /v2/engine/cases`), but it re-renders the table. Keep the officer's scroll position, and don't steal focus.
   - Stop it when another tab is active (tab switching: `officer.html:428-437`).
3. **Stale-file guard** (plan D5).
   - When a poll returns more `rounds` than `current` has, or the last round's `loan_file_sha256` differs from `current`'s, disable `#actSubmit`.
   - Set `#actErr` to "A newer Loan file arrived. Press Show it first."
   - `show()` re-enables it. Recompute in `renderAction` / `actHint` (`officer.html:1067-1078`), so the state can't drift.
   - In the submit handler (`officer.html:1117-1143`), also refuse to submit when a newer file is known (same message). Keep the server's 409 as the backstop, and when one arrives show "This Loan file changed. Press Show it, review it, then decide." instead of the raw text.
4. **Replace every native `confirm()`** with `await ask(…)` (plan D7):
   - `officer.html:469`: mark a sample message wrong. Same text; OK label "Mark wrong".
   - `officer.html:496`: switch follow-ups to supervised. Same text; OK label "Turn on".
   - `officer.html:1130`: the officer decision. **Exactly the same text**, built from `ACT[choice]`, the applicant, the Case id, and "This closes the case and is written to the Case timeline permanently." OK label: the decision word, e.g. "Approved".
   - Handlers become `async` where needed. Nothing else about these actions changes: same routes, same payloads, same order (`/officer-view` if needed, then `/officer-decision`).
5. **Tests**: create `ruri-bot/prototype/tests/test_live_refresh.py` (eval case 30). Copy the setup from `tests/test_screens.py:14-17` (the `gated` fixture) and `tests/conftest.py` (`sign_in_officer`).
   - **A refresh never writes.** Open a Case (`POST /v2/engine/cases {"sample_case":"C10"}`) and read its event count from `GET …/events` (`total`).
     - Call `GET /v2/engine/cases/{id}` five times and `GET /v2/engine/cases` five times, as the signed-in officer.
     - `total` is unchanged, and no `officer_viewed` event exists. This is the server-side half of D4: those GETs must stay writeless.
   - **A stale decision is refused by the server.** Record an officer view (`POST …/officer-view`), then submit a borrower visit (`POST …/documents` with the sample follow-up, as `tests/test_borrower_follow_ups.py` or `check_v2_api.py` does; find the existing helper).
     - Post `/officer-decision` with the **old** `loan_file_sha256`. It returns 409, and no `officer_decision` event is written.
     - If an existing test already covers this 409, reference it in a comment instead of duplicating it, and assert only the "no event written" part.
   - **Page markers** on `GET /` (signed in): `watch(`, `New activity on this Case`, `A newer Loan file arrived`, `ask(`.
     - The page contains **no** `confirm(` at all.
     - The poll code path does not call `logOfficerView`. Assert that the text between the `// poll: open Case` and `// end poll` comments you add contains no `logOfficerView` and no `show(` except inside the `onClick` arrow.

## Context
- Repo root: `/Users/alessandrocruz/Code/talino-fintech-foundry/amihan-inclusive-payments-main`.
- **Why this is high-stakes.**
  - `logOfficerView` (`officer.html:555-…`) posts `/officer-view`, which writes an `officer_viewed` event (actor officer).
  - The decision route requires the officer to have viewed that exact `loan_file_sha256` (`docs/features/2026-11-30-agent-loop-and-ui.md` §1).
  - It is keyed `case#round#replies` in the `viewed` Set, so a new round or reply re-logs on the next `show()`.
  - If a poll called `show()`, the timeline would claim the officer viewed a file they never looked at (Hard rule 3: only a person confirms).
- `show(j)` (`officer.html:965-978`) sets `current`, rewrites the URL, renders, then calls `logOfficerView()` and `loadSessions()` on the officer view, and `loadAudit()` on the audit tab.
- `startCase` and `loadEngineCase` (`officer.html:534-550`) are the open paths. The guided demo (`officer.html:684-760`) sets `demoHold`; leave it alone.
- `ruri.js` (prompt 02): `watch(fn, ms) → {stop, now}` runs only while the page is visible and backs off on errors; `notice(text, kind, {label, onClick})`; `ask(text, okLabel, cancelLabel) → Promise<boolean>`.
- 401 behaviour stays as is: the page's fetch wrapper redirects to `/login` (plan D8).
- Decision words: `approved`, `declined` and `more_info_requested` are shown as "Approved", "Declined" and "More info requested" (`GLOSSARY.md`).

## Do not
- Touch files outside the `files` list. If you must, stop and report why.
- Change any server route, the decision rules, or the `/officer-view` → `/officer-decision` order.
- Add automatic re-rendering of the open Case, or any automatic `POST`.
- Add dependencies, abstractions or config that aren't listed here.
- Create or switch branches, commit, or push.

## Done when
```bash
cd ruri-bot/prototype
DEMO_OFFLINE=1 .venv/bin/python -m pytest -q tests/test_live_refresh.py tests/test_screens.py tests/test_demo_run.py
DEMO_OFFLINE=1 .venv/bin/python -m pytest -q
```
Then in a browser, with an offline local run, open the officer screen and `/borrower?case=<id>` side by side:
- A borrower reply shows "New activity on this Case" within about 5 s.
- The Case timeline gains **no** `officer_viewed` until Show it is pressed, then exactly one.
- Record decision stays disabled until Show it is pressed.
- The decision confirmation is the in-page dialog with the same text.
