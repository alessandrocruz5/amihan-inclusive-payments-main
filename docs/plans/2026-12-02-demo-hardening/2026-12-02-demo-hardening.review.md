## Test review · demo-hardening · 2026-12-02 · Codex (GPT-6) · INADEQUATE
Status: applied 2026-12-02: 6 applied, 0 disputed

| Sev | Check | Finding | Evidence | Test to add |
|---|---|---|---|---|
| Blocker | Coverage of intent | R1's run marker/filter behavior is not exercised. The current tests only assert marker strings and the seed constants; they would pass if `start a new demo run` stored the wrong timestamp or the list filter showed old Cases. | `ruri-bot/prototype/static/officer.html` (demo-run handler and list filter); `ruri-bot/prototype/tests/test_demo_run.py:88-116` | Extend `ruri-bot/prototype/tests/test_demo_run.py`, following `:48-76`: use multiple Cases with controlled `opened_at` values and assert the run filter shows the seeded/new Cases, excludes prior Cases, and Show all restores them. Cover an empty prior list and a failed seed open if those paths are handled. |
| Blocker | Coverage of intent | R7 is documentation and its pre-pitch Telegram/H16 subset has no test or recorded runnable check proving the runbook names the valid commands and the subset executes. A docs-only runbook change can be removed without a test failing. | `docs/demo/pitch-runbook.md`; `docs/hermes/telegram-evals.md`; `ruri-bot/prototype/tests/` has no runbook/pre-pitch test | Add a focused check in an existing eval/check harness (or a documented verification run) that runs the exact pre-pitch Hermes subset, including H16 on C21, and asserts the runbook's named setup/check commands match supported project commands. |
| Blocker | Coverage of intent | R8's decision-word/token/button changes have no behavior-oriented assertion. Existing tests do not check rendered decision labels or enforce that the officer page has no bare colours outside tokens. | `ruri-bot/prototype/static/officer.html` (decision rendering and inline styles); `ruri-bot/prototype/static/ruri.css` (officer button/token rules); `DESIGN.md`; no R8 test in `ruri-bot/prototype/tests/` | Extend a screen test (for example `ruri-bot/prototype/tests/test_demo_run.py` after `:132`) with assertions that each recorded decision renders the agreed label, pending remains distinct, and officer styles use tokens/no bare hex; check the Borrower styles remain unaffected by the officer button rules. |
| Major | Assertion quality / R3–R6 | Most UI assertions inspect static source markers rather than executing browser behavior. They cannot catch broken timer scheduling, visibility/backoff behavior, a dialog that cannot resolve, queue/double-click duplication, responsive overflow, replay step selection/citations, or borrower busy/error states. The plan explicitly excludes a browser runner, so the key interaction criteria remain unproven. | `ruri-bot/prototype/tests/test_shared_ui.py:9-31`; `test_demo_run.py:88-135`; `test_live_refresh.py:66-85`; `test_loop_replay.py:49-89`; `test_borrower_chat.py:92-113` | Add a lightweight DOM/browser interaction harness or an equivalent deterministic JS unit harness for `watch`/`ask`, run filtering and dedupe, stale refresh gating, replay latest-iteration steps, and borrower action busy/error handling. At minimum, directly test the pure step-selection/render-data functions using recorded C10/C21 event fixtures. |
| Major | Edge and error paths | The tests do not drive the poll callbacks through hidden/visible transitions, fetch errors, equal/changed stamps, typing preservation, or concurrent actions; the borrower test proves GET requests are read-only but not that its timer calls them correctly or that changes preserve draft text. | `ruri-bot/prototype/static/ruri.js` (`watch`); `ruri-bot/prototype/static/borrower.html` (poll and busy guard); `test_live_refresh.py:66-85`; `test_borrower_chat.py:92-113` | In the JS harness, cover hidden-tab suppression/resume, transient fetch failure/backoff, no update for unchanged state, update prompt for changed state while typing, and a second action ignored while busy. |
| Info | Runs green | The project `CLAUDE.md` has no `## Commands` section, so the workflow's prescribed test commands are unavailable; I did not guess or run a substitute. The plan's end-to-end commands and build Log report 420 passed, 71 skipped, but those are not a run in this review. | `CLAUDE.md` (no `## Commands`); plan `End-to-end verification` and Log | Add/maintain a `## Commands` section in the project profile through the normal project workflow, then run those commands during the next verification. |

### Prompt for Claude
Run: `/apply-review demo-hardening`

Or, without claude-config, paste:
~~~text
Repo: /Users/alessandrocruz/Code/talino-fintech-foundry/amihan-inclusive-payments-main
Plan: docs/plans/2026-12-02-demo-hardening/2026-12-02-demo-hardening.md

Address the test-review findings by adding behavior tests for R1 run filtering and recovery, R7's exact
pre-pitch Telegram/H16 subset and runbook command references, and R8's decision labels and token/button
rules. Replace or supplement static marker-only checks for R3–R6 with deterministic interaction tests for
polling, dialogs, deduplication, stale-file gating, replay selection, and borrower busy/error behavior.
Include the listed visibility, fetch-error/backoff, unchanged/changed stamp, typing-preservation, and
concurrent-action cases. Follow existing patterns in `ruri-bot/prototype/tests/test_demo_run.py:48-76`,
`test_live_refresh.py:30-57`, and `test_loop_replay.py:92-126`; name tests according to their actual path.
Do not alter or weaken existing evals. Files may be added/edited only where the plan's prompts own them
(tests/eval harness; runbook/eval docs for R7). Never create or switch branches, commit or push unless this
is build-unit's PR fix loop. Done when the relevant focused checks and the project's `## Commands` pass;
the profile currently has no `## Commands`, so establish the prescribed commands before claiming a run.
~~~

## Test review · demo-hardening · 2026-12-02 · Codex (GPT-6) · INADEQUATE
Status: applied 2026-12-02: 2 applied, 1 disputed

| Sev | Check | Finding | Evidence | Test to add |
|---|---|---|---|---|
| Blocker | Coverage of intent (R3, R6) | Eval 33 exercises behavior through a fake DOM, but no test measures the promised 1280×720 and 360px layouts or verifies that either page has no horizontal overflow. The new CSS/layout behavior can be removed or regress at phone width while the current suite still passes. | `ruri-bot/prototype/tests/js/harness.js:16-30` (fake elements have no layout); `ruri-bot/prototype/static/officer.html:121-128`; R3/R6 at `docs/plans/2026-12-02-demo-hardening/2026-12-02-demo-hardening.md:40-43` | Add an executable viewport check for both `/` and `/borrower` at 1280×720 and 360px, asserting `scrollWidth <= clientWidth` and that key controls remain visible. If no browser runner is available, add and record a repeatable manual viewport check in the end-to-end verification; copy the page setup from `tests/js/harness.js:348-360` only for behavior assertions, since it cannot establish layout. |
| Major | Coverage of intent (R8) | The test suite checks officer decision labels and token/button scoping, but does not assert that `DESIGN.md` describes the Higala look. Removing the changed project-adaptations text would leave all tests green despite R8's explicit documentation requirement. | Changed description at `DESIGN.md:172-181`; current R8 checks at `ruri-bot/prototype/tests/test_demo_run.py:199-222` and `ruri-bot/prototype/tests/js/harness.js:340-346`; requirement at plan `:45` | Extend `ruri-bot/prototype/tests/test_demo_run.py` after `:210` with focused assertions that the RuriBot project section names Higala, the teal action palette, both screens, and token-based colors/buttons; ensure obsolete red-header/datasheet override claims are absent. |

### Prompt for Claude
Run: `/apply-review demo-hardening`

Or, without claude-config, paste:
~~~text
Repo: /Users/alessandrocruz/Code/talino-fintech-foundry/amihan-inclusive-payments-main
Plan: docs/plans/2026-12-02-demo-hardening/2026-12-02-demo-hardening.md

Add coverage for the two remaining test gaps:
1. Verify both officer and Borrower layouts at 1280×720 and 360px have no horizontal overflow and keep key controls visible. Use an existing browser runner if available; otherwise add a repeatable manual check to the end-to-end verification and record its result. The Node fake DOM in tests/js/harness.js cannot establish layout.
2. Extend ruri-bot/prototype/tests/test_demo_run.py to assert that DESIGN.md's RuriBot project section describes the Higala look, tokens, shared button system and both screens, and no longer claims the old red-header/datasheet override.

Extend only the tests and verification documentation needed for these cases. Run `DEMO_OFFLINE=1 .venv/bin/python -m pytest -q` from ruri-bot/prototype.
~~~

## Test review · demo-hardening · 2026-12-02 · Codex (GPT-6) · INADEQUATE
Status: open

| Sev | Check | Finding | Evidence | Test to add |
|---|---|---|---|---|
| Blocker | Coverage of intent (R3, R6) | The required viewport walkthrough is documented but explicitly marked “not yet run.” The fake DOM tests cannot measure horizontal overflow or whether controls remain visible at the required sizes, so the responsive-layout acceptance criteria remain unverified. | `docs/plans/2026-12-02-demo-hardening/2026-12-02-demo-hardening.md:260`; `ruri-bot/prototype/tests/js/harness.js:16-30` | Run the documented manual check for signed-in `/` and `/borrower` at 1280×720 and 360px; record date, person, measured `scrollWidth <= clientWidth`, and visibility of the named controls in the plan's verification row. |
| Blocker | Coverage of intent (R7) | Tests verify that the runbook prompts match the eval checklist and that H16 references C21, but they do not establish that the Telegram segment ran against a Case from the demo run or that the must-pass subset passed. No execution result is recorded, although R7's end-to-end check requires both. | `ruri-bot/prototype/tests/test_demo_run.py:159-180` (documentation consistency only); `docs/plans/2026-12-02-demo-hardening/2026-12-02-demo-hardening.md:259`; `docs/hermes/telegram-evals.md:54-57` | Execute the documented pre-pitch H1, H2, H4, H6, H11, H12, H13, H16, H20 and H22 checks against the current demo run, with H16 on C21; record pass/fail and date in the designated Telegram eval run record. Preserve the privacy rules in `telegram-evals.md`; do not include credentials or sensitive contents. |

### Prompt for Claude
Run: `/apply-review demo-hardening`

Or, without claude-config, paste:
~~~text
Repo: /Users/alessandrocruz/Code/talino-fintech-foundry/amihan-inclusive-payments-main
Plan: docs/plans/2026-12-02-demo-hardening/2026-12-02-demo-hardening.md

Complete and record the two outstanding acceptance checks:
1. Run the plan's manual viewport check for signed-in `/` and `/borrower` at 1280×720 and 360px. Record who ran it, the date, horizontal-overflow result, and whether the named controls remain visible in the verification table.
2. Run the pre-pitch H1, H2, H4, H6, H11, H12, H13, H16, H20 and H22 Telegram checks against the current demo run, using C21 for H16, then record the pass/fail result and date in the designated Telegram eval run record.
Follow the privacy rules in docs/hermes/telegram-evals.md; never record credentials or sensitive contents. Update only the verification records needed for these checks. Do not claim completion unless the checks pass.
~~~
