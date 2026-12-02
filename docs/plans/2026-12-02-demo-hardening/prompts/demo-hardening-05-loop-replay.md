---
type: prompt
plan: "[[2026-12-02-demo-hardening]]"
id: 05
unit:
status: done
model: sonnet
effort: high
depends_on: [04]
parallel_group: E
files:
  create: [ruri-bot/prototype/tests/test_loop_replay.py]
  modify: [ruri-bot/prototype/static/officer.html]
  delete: []
---
# 05 · "Replay the loop": the agent's Plan → Act → Check → Ask, step by step, from the record

## Task
On the Loan file's Agent loop card (`ruri-bot/prototype/static/officer.html:296-302`, rendered by `renderLoop` at `:866-912`), add a **Replay the loop** button and a replay panel (plan D6).

1. **Data.**
   - On click, fetch `GET /v2/engine/cases/{current.engine_case_id}/events` (officer-only; the response is `{events: [...]}`). Each event has `seq`, `at`, `visit`, `actor`, `kind`, `source`, `citations` and `payload`.
   - Take the **latest loop iteration**: the events from the last `plan` event (actor `planner`) up to and including its `plan_outcome`, plus any `borrower_message` that follows it in the same visit.
   - The replay is a read. Never `POST` anything, and never call `show()` or `logOfficerView()`.
2. **Steps.** Turn each event into one step with a badge, a one-line description and its citations (use `chips()` from `ruri.js`). Badges come from `actor`, `kind` and `source`:

   | Event | Badge | Description |
   |---|---|---|
   | `planner` / `plan` | Plan (code) | `payload.plan.summary`, or the payload's summary field if the shape differs; read the real payload first. Shows the step count. |
   | `lookup` / `lookup` | Look up by ID (code) | `source` minus the `lookup.` prefix, and whether something was found (`payload.found`) |
   | `process` / `extraction` with `source` ending `[live]` | Read by Claude | the document's file name or type from the payload |
   | `process` / `extraction`, any other reader | Recorded reading | same |
   | `process` / `check` | Check (code) | `source` minus `process.`, and the result field from the payload |
   | `process` / `gap` | Check (code): gap list | the number of items |
   | `process` / `flag` | Check (code): flag for the officer | the flag kind; for C21's instruction flag, the flagged text is **not** shown, only that it was flagged |
   | `solution` / `borrower_message` | Ask the borrower | the language; "template", or "Claude rewrite, validated" if the payload says the message mode was live |
   | `planner` / `plan_outcome` | Next step (code) | `NEXT[payload.outcome.next]` (map at `officer.html:864`), or the equivalent field |
   | `borrower`, `officer` | Person | the kind in words |
   | any other | Recorded event | the kind with `_` replaced by spaces |

   **Look at real payloads before writing the descriptions.** Open C10 and C21 offline and `GET …/events`. Use only fields that exist, and when a field is absent show nothing rather than guess (Hard rule 6). Never show full ID or account numbers: payloads are already masked; don't un-mask or concatenate.
3. **Panel.**
   - The heading is exactly "Replay of the recorded Case timeline", with a sub-line: "Iteration N · visit V · each step as it was logged. Code checks; readings are inputs; a person decides."
   - Steps appear one at a time: auto-advance every 1200 ms, with Pause/Play, Next and "Show all" controls. The current step is highlighted; finished steps stay visible.
   - A badge legend ("code", "reading", "person") is visible.
   - At the end, show the outcome line from the existing `renderLoop` data (`current.plans` last entry `outcome.summary`) and "The officer decides on the Loan file below".
   - Respect `prefers-reduced-motion`: no auto-advance, show all.
   - Use `setTimeout`, cleared when the panel closes, another Case opens or the tab changes.
4. **Styling**: the page's own `<style>`, with existing CSS variables only (no new hex colours) and the existing `pill` and `chip` classes for badges. The panel must fit 360px without sideways scroll.
5. **Tests**: create `ruri-bot/prototype/tests/test_loop_replay.py` (eval case 31).
   - The signed-in officer page contains `Replay of the recorded Case timeline`, every badge label above, and `prefers-reduced-motion`.
   - **The Borrower view stays clean**: `GET /borrower` + `/static/ruri.js` contain none of `Replay of the recorded`, `Recorded reading` or `Read by Claude`. The existing scan in `tests/test_screens.py:33` must still pass.
   - **The badges match reality**: open C21 offline (`POST /v2/engine/cases {"sample_case":"C21"}`) and read `…/events`.
     - Every event's `actor` is in the set the page maps (`planner`, `lookup`, `process`, `solution`, `borrower`, `officer`), or is handled by the "Recorded event" fallback.
     - There is at least one `flag` event.
     - Every `extraction` event's `source` ends in `[offline]` or another non-live reader. This pins the "Recorded reading" badge for the demo.
   - **A replay reads only**: the events `total` before and after two `GET …/events` calls is equal.

## Context
- Repo root: `/Users/alessandrocruz/Code/talino-fintech-foundry/amihan-inclusive-payments-main`.
- Actors (`ruri-bot/prototype/case_engine.py:141`): `system`, `borrower`, `officer`, `lookup`, `process`, `solution`, `planner`, `dispatcher`.
- Who writes what:
  - Extraction events: `case_engine.py:900`, with source `process.<tool>[<reader>]`.
  - Checks, gaps and flags: `:907-914` (actor `process`).
  - Lookups: `:739-743` (actor `lookup`, payload `query`, `found`, `data_source`).
  - Plans: actor `planner`, kinds `plan` and `plan_outcome`.
  - Plan models: `ruri-bot/prototype/planner.py:67-98` (`PlanStep`: `n`, `tool`, `target`, `why`, `citations`; `PlanOutcome`: `next`, `resolved`, `new`, `summary`, …).
- `officer.html` already has `OWNER`, `NEXT` and `TRIGGER` (`:863-865`), `renderLoop` (`:866`), `chips`/`el`/`cell` (`ruri.js:2-6`), `getJSON`, and the event-kind list at `:638-639`.
- Prompt 04 added polling that must not re-render; the replay must not interfere with it (it doesn't call `show()`).
- **Why it exists**: in a pitch, the audience sees that the model only reads, code decides every fact (Hard rule 1), every step is cited (Hard rule 5), and the officer decides (Hard rule 2). It must never look like live AI thinking or a recommendation; the label says "replay of the recorded timeline".

## Do not
- Touch files outside the `files` list. If you must, stop and report why.
- Show any score, ranking, "suggested decision" or expected result.
- Add server routes, dependencies or config.
- Create or switch branches, commit, or push.

## Done when
```bash
cd ruri-bot/prototype
DEMO_OFFLINE=1 .venv/bin/python -m pytest -q tests/test_loop_replay.py tests/test_screens.py tests/test_live_refresh.py
DEMO_OFFLINE=1 .venv/bin/python -m pytest -q
```
- In a browser (offline local run), Replay the loop on C21 steps through Plan → Look up → Recorded reading(s) → Check (including "flag for the officer") → Ask the borrower or Next step, each with citations. At 360px the panel has no sideways scroll, and the Case timeline count is unchanged.
