---
type: prompt
plan: "[[2026-12-02-demo-hardening]]"
id: 08
unit:
status: todo
model: sonnet
effort: medium
depends_on: [07]
parallel_group: G
files:
  create: []
  modify: [ruri-bot/prototype/static/officer.html, ruri-bot/prototype/static/ruri.css, DESIGN.md]
  delete: []
---
# 08 · v2: one visual voice on the officer screen, and DESIGN.md describing it

## Task
The current Higala look (commit `31154ca`, `static/higala-base.css`) is authoritative (plan D9). Make the officer screen consistent with it, and make DESIGN.md describe it.

1. **Tokens only** in `ruri-bot/prototype/static/officer.html`'s `<style>`:
   - Replace hard-coded colours with existing CSS variables from `higala-base.css`, `higala.css` or `ruri.css`. Known spots: `officer.html:23, 25, 27, 28` (`#f0d29a`, `#f3b8b2`), `:75-77` and `:96` (rgba white), and `:100` (`var(--line, #e3e6e4)`, where `--line` is undefined; use the defined border token).
   - In `ruri.css:171` (`#e9c896`, `#5e3300`), use the amber status tokens.
   - If no token fits, add **one** named variable to `ruri.css`'s `:root` and use it. Never leave a bare hex outside `:root`.
2. **One button system.**
   - Button styles are redefined three ways (`officer.html:76, 78, 80`), and small links are styled inline (`:366`).
   - Move them to shared classes in `ruri.css`: the existing `button`, `.alt` and `.small`, so the Borrower view keeps working. Replace inline `style=` on buttons with those classes.
   - Leave `borrower.html` itself untouched; only check that it still looks the same.
3. **Words** (`GLOSSARY.md`):
   - Wherever a **recorded** officer decision is shown, use "Approved", "Declined" or "More info requested", never the raw `officer_decision` value or underscores. Places:
     - the Open cases status cell (`officer.html:618`, which shows `pending` / `more info requested`);
     - the queue column (`:988`);
     - pilot metrics (`:848`);
     - the lowercased note (`:1083`).
   - `pending` is shown as "Pending". Use the existing `ACT` map (`:1064`), extended with `pending`.
   - The decision radio labels (`:259-261`) are verbs for a choice, so they stay "Approve / Decline / Request more info".
   - Status pills: stop reusing the amber `more_info_requested` pill for "synthetic sample" (`:754`) and "needs officer" (`:928`). Give them a neutral `pill` variant, keeping the status inks only for statuses.
4. **`DESIGN.md`**: rewrite the section "## Project adaptations: RuriBot (Talino Fintech Foundry)" (`DESIGN.md:172` to the end) to describe what the app actually does:
   - the Higala teal accent and the tokens in `higala-base.css`;
   - the corner radii and shadows it uses;
   - the ink band on both screens, with the "Borrower view (simulated)" stamp distinguishing them;
   - the status inks;
   - the officer decision words;
   - the in-page dialog and notice (`ruri.js` `ask`, `notice`);
   - "Replay of the recorded Case timeline" badges.

   Keep the "Weak connections first" (CSP, no web fonts), "Operate scale" and "Light only" points if they're still true; check the CSS. Say plainly that this section overrides the datasheet rules above for this project.

## Context
- Repo root: `/Users/alessandrocruz/Code/talino-fintech-foundry/amihan-inclusive-payments-main`.
- `ruri.css` is also used by the Borrower view. Its markers and officer-word scan (`tests/test_screens.py:19-36`) must still pass. Don't put officer words into `ruri.css` comments the test reads; the test reads `borrower.html` and `ruri.js` only, but stay safe.
- Prompts 03–05 added the demo run, the scenario switcher, polling, the stale-file guard, the dialogs and Replay the loop. Keep every id and label those prompts' tests assert:
  - `tests/test_demo_run.py`, `tests/test_live_refresh.py`, `tests/test_loop_replay.py`;
  - `Start a new demo run`, `Show all Cases`, `id="caseNote"`, `id="runErr"`, `New activity on this Case`, `A newer Loan file arrived`, `Replay of the recorded Case timeline`, the badge labels.
- Visual changes only: no behaviour, route or payload changes.

## Do not
- Touch files outside the `files` list. If you must, stop and report why.
- Change behaviour, ids, routes or test-asserted labels.
- Add dependencies, web fonts or external stylesheets (CSP is `'self'` only).
- Create or switch branches, commit, or push.

## Done when
```bash
cd ruri-bot/prototype
DEMO_OFFLINE=1 .venv/bin/python -m pytest -q
grep -nE '#[0-9a-fA-F]{3,6}\b' static/officer.html   # only inside :root, or none
```
- In a browser at 1280×720 and 360px, the officer screen shows recorded decisions as "Approved / Declined / More info requested / Pending".
- Buttons look the same family everywhere, and the Borrower view looks unchanged.
