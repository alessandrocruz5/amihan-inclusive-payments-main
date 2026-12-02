---
type: prompt
plan: "[[2026-12-02-demo-hardening]]"
id: 03
unit:
status: todo
model: sonnet
effort: high
depends_on: [01, 02]
parallel_group: C
files:
  create: []
  modify: [ruri-bot/prototype/static/officer.html, ruri-bot/prototype/tests/test_demo_run.py]
  delete: []
---
# 03 · Demo run, labelled scenario switcher, and no dead ends on the officer screen

## Task
In `ruri-bot/prototype/static/officer.html`:

1. **Start a new demo run** (plan D1). Add a button "Start a new demo run" in the picker area (`officer.html:185-200`), plus a run line beside the Open cases heading: "Showing this demo run (since 10:42) · Show all Cases".
   - On click, use `ask()` (from `ruri.js`, prompt 02) with "Open the five standard demo Cases and show only this run's Cases? Nothing is deleted."
   - On OK, open the seed set **in order** through `getJSON('/v2/engine/cases', {method:'POST', …})`. Show progress beside the button ("Opening 2 of 5: C07…").
   - The seed set is `const DEMO_RUN = [['C01', '<the exact C01 application text from app.py DEMO_SEED>'], ['C07', null], ['C10', null], ['C13', null], ['C19', null]]`, with a comment: `// keep in step with app.py DEMO_SEED`. For C01 send `{sample_case:'C01', application_text:…}`; for the others `{sample_case}`.
   - Read the first response's Case id, then get its `opened_at` from the next `GET /v2/engine/cases` (the row whose `case_id` matches). Store it in `localStorage['ruri.demoRunSince']`, wrapped in try/catch: the page must work without storage, falling back to an in-memory variable.
   - Then `loadSessions()`.
   - If any open fails, stop, show the error beside the button, and keep the Cases already opened. Never retry automatically.
2. **Run filter** in `loadSessions` (`officer.html:609-627`).
   - When a run marker exists and "Show all" is off, show only rows whose `opened_at >= marker`. Compare with `Date.parse`, not as strings.
   - "Show all Cases" toggles the filter. Persist the toggle the same way as the marker.
   - Empty-state text when filtered: "No Cases in this demo run yet. Open a scenario above." Keep the existing empty state for the unfiltered list.
3. **Labelled scenario switcher** (plan D2). The `#case` select is filled from `/v2/cases`; find where the picker is filled, near `deepLink()` at `officer.html:506`.
   - Rebuild it with one `<optgroup>` per category, in this order and with these labels:
     - `clean` → "Clean file";
     - `missing_documents` → "Missing documents";
     - `cross_document_mismatch` → "Mismatch across documents";
     - `expired_unreadable_unrelated` → "Expired, unreadable or unrelated";
     - `alteration_plausibility` → "Altered or implausible".
   - Option text: `C19 · Corazon D. Mercado`. **Keep each option's `value` as the sample id** (e.g. `C19`), because deep links (`officer.html:506-531`) and the guided demo set `$('case').value = 'C10'`.
   - Show the selected scenario's `note` in a `<p class="note" id="caseNote">` under the select, updated on `change`. Cases with a null category go in a last group, "Other".
4. **Open new case with feedback.** In `startCase` (`officer.html:534-543`):
   - While it runs, the button reads "Opening C19…" and is disabled.
   - The error shows in a new `<p class="err" id="runErr" role="alert">` placed **directly beside the button**, not only in `#v2err` (which scrolls out of view). Keep writing `#v2err` too, since the guided demo reads `$('v2err').textContent`.
   - Ignore a second call while one is in flight: a module-level `opening` flag. Return early if set.
5. **Queue-row clicks never duplicate.** In `loadQueue` (`officer.html:979-992`), change only the row's `open` handler.
   - If the current Open cases data (cache the last `loadSessions` rows in a variable) has a Case with `sample_case === c.case_id` inside the current run (or any, when Show all is on), open the newest one with `loadEngineCase(id)`.
   - Otherwise call `startCase(c.case_id)`.
   - **Do not put this dedupe inside `startCase`**: the guided demo's step 1 (`officer.html:705`) must still open a new C10.
6. **Empty and error states:**
   - `loadQueue`: add an empty row ("No synthetic scenarios found.") and a catch that writes "Could not load the intake queue: …" into the table body. Today there is no catch, and the body stays on "Loading...".
   - Agent activity, `loadAgent` (`officer.html:448`): on failure, replace "Loading..." (`:355`) with "Could not load follow-ups: <message>. Press Refresh to try again."
7. **Projector layout:**
   - Give the Open cases table the full row instead of half of `.grid2`: wrap or move it so it spans both columns. Copy the chaser list's full-width treatment from commit `d86032d` ("Give the chaser list the full row"; see `git show d86032d -- ruri-bot/prototype/static/officer.html`).
   - Make sure the picker, the run line and the Open cases table are visible at 1280×720 without scrolling past the hero: shrink the hero tiles' vertical padding at heights of 800px and below with an `@media (max-height: 800px)` rule in the page's own `<style>`.
8. **Tests**: extend `ruri-bot/prototype/tests/test_demo_run.py` (eval case 29, part 2) with marker tests on the signed-in officer page (`GET /`):
   - It contains `Start a new demo run`, `ruri.demoRunSince`, `Show all Cases`, `id="caseNote"`, `id="runErr"` and `optgroup`.
   - Every sample id in `app.DEMO_SEED` appears in the page's `DEMO_RUN` block: import `app` and check `f"'{sid}'" in page` for each.
   - The page contains no `confirm(` in the code this prompt touched. Prompt 04 removes the rest, so don't assert the whole page yet.

## Context
- Repo root: `/Users/alessandrocruz/Code/talino-fintech-foundry/amihan-inclusive-payments-main`.
- Prompt 01 added `category` and `note` to each `/v2/cases` row, a top-level `categories`, and `opened_at` (PH-time ISO string) to each `GET /v2/engine/cases` row.
- Prompt 02 added these to `ruri.js`: `ask(text, ok, cancel) → Promise<boolean>`, `notice(text, kind, action)` and `watch(fn, ms)`.
- Existing helpers:
  - `ruri.js`: `getJSON`, `el(tag, text, cls)`, `cell`, `pill`, `$`.
  - `officer.html`: `smallBtn` (447), `goTab` (674).
  - The page's `window.fetch` wrapper (`officer.html:109-110`) redirects 401s to `/login`. Keep it.
- `show(j)` (`officer.html:965`) calls `logOfficerView()`, which records an `officer_viewed` event that gates decisions. Don't add new callers of `show()` beyond the existing open paths.
- `app.py:737-743` `DEMO_SEED` holds the seed set. Copy C01's Tagalog application text exactly from there.
- Opening synthetic samples costs no live calls (they use recorded readings). Opens are open to anyone (`POST /v2/engine/cases`), so the button is just a convenience on the officer screen; no new route.
- Design: the current Higala look is authoritative (plan D9). Use existing classes (`note`, `err`, `alt small`, `pill`) and CSS variables. No new hex colours.
- Hard rules: nothing new decides, scores or ranks. The scenario `note` describes the setup only; never show `expected_status`.

## Do not
- Touch files outside the `files` list. If you must, stop and report why.
- Change `startCase`'s contract for the guided demo, the deep-link parameters, `logOfficerView`, the decision card or `renderLoop` (prompts 04 and 05 own those).
- Add server routes, dependencies or config.
- Create or switch branches, commit, or push.

## Done when
```bash
cd ruri-bot/prototype
DEMO_OFFLINE=1 .venv/bin/python -m pytest -q tests/test_demo_run.py tests/test_screens.py
DEMO_OFFLINE=1 .venv/bin/python -m pytest -q
```
Then, in a browser at 1280×720, signed in to an offline local run:
- Start a new demo run: the list shows exactly five Cases, and Show all brings back the older ones.
- The picker shows five groups, and the note changes with the selection.
- A double click on a queue row opens one Case.
- The guided demo's first step still opens a new C10.
- With the server stopped, Agent activity and the queue show readable errors, not "Loading...".
