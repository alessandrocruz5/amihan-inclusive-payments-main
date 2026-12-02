---
type: prompt
plan: "[[2026-12-02-demo-hardening]]"
id: 02
unit:
status: done
model: sonnet
effort: medium
depends_on: []
parallel_group: B
files:
  create: [ruri-bot/prototype/tests/test_shared_ui.py]
  modify: [ruri-bot/prototype/static/ruri.js, ruri-bot/prototype/static/ruri.css]
  delete: []
---
# 02 · Shared poller, in-page confirmation dialog and notice

## Task
Add three small helpers to the shared script `ruri-bot/prototype/static/ruri.js`, which both screens load. Fix `statusBanner`, and add the CSS they need to `ruri-bot/prototype/static/ruri.css`. Nothing calls the new helpers yet; prompts 03, 04 and 06 wire them in.

1. **`watch(fn, ms)`**: a visibility-aware poller.
   - Calls `await fn()` every `ms` milliseconds, but only while `document.visibilityState === 'visible'`. When the page becomes visible again (`visibilitychange`), it runs once right away.
   - It never overlaps runs: if a call is still running, it skips that tick.
   - When `fn` throws, it doubles the interval, up to 60000 ms. After a success it goes back to `ms`.
   - Returns `{ stop(), now() }`: `stop()` ends polling; `now()` runs `fn` immediately, respecting the no-overlap rule.
   - It uses `setTimeout` chaining, not `setInterval`.
2. **`ask(text, okLabel = 'OK', cancelLabel = 'Cancel')`**: returns `Promise<boolean>`.
   - It replaces native `confirm()`. It shows one shared `<dialog id="ruriAsk">`, created lazily and appended to `document.body`, with the text, an OK button and a Cancel button.
   - OK resolves `true`; Cancel, Escape or a backdrop click resolve `false`.
   - Use `dialog.showModal()`. Focus starts on Cancel. Newlines in `text` become line breaks: use `textContent` with CSS `white-space: pre-line`, never `innerHTML`.
3. **`notice(text, kind = 'info', action)`**: one shared status line, for things like "New activity on this Case".
   - It is an element `#ruriNotice` with `role="status"` and `aria-live="polite"`, created lazily and fixed at the bottom of the viewport.
   - `kind` is `'info'` or `'warn'`.
   - `action`, if given, is `{ label, onClick }`, rendered as a button. Clicking it runs `onClick` and hides the notice.
   - `notice(null)` hides it.
4. **`statusBanner`** (`ruri.js:36` onward): it calls `r.json()` without checking `r.ok`.
   - Check `r.ok`. On a non-OK response or a network error, show the banner with class `offline` and the text "Could not reach the server. Check the connection, then reload."
   - Never fail silently.
5. **CSS** (`ruri.css`), using only existing CSS variables (tokens) from `higala-base.css` or `ruri.css`, with no new hex colours:
   - `dialog#ruriAsk`: centred, readable at projector size, max-width 32rem; a `::backdrop` tint.
   - `#ruriNotice`: fixed bottom-centre, max-width min(40rem, 100vw - 32px), `[hidden]` respected, a `warn` variant.
   - `.tablewrap { overflow-x: auto; }` if not already present, so wide tables scroll inside their box instead of the page scrolling sideways at 360px.
6. **Tests**: create `ruri-bot/prototype/tests/test_shared_ui.py`. The repo has no browser test runner, so use marker tests in the style of `tests/test_screens.py`:
   - `/static/ruri.js` contains `function watch(`, `visibilityState`, `function ask(`, `showModal`, `function notice(`, and `r.ok` inside `statusBanner`.
   - `ruri.js` does not contain `setInterval(`.
   - `ruri.js` does not contain `innerHTML` in the new helpers. Check the whole file only if it has none today; check first.

## Context
- Repo root: `/Users/alessandrocruz/Code/talino-fintech-foundry/amihan-inclusive-payments-main`.
- `ruri.js` today:
  - `$`, `el`, `cell`, `pill`, `chips` (lines 2-6);
  - `HTTP_TEXT`, `errorText` and `getJSON` (lines 10-25), which survive non-JSON responses and map 413/429/503 to text;
  - `addAck` (28), `langName` (34), `statusBanner` (36).
  - **Do not change `getJSON` or `errorText`**: `tests/test_screens.py:78` checks them.
- **`ruri.js` is also loaded by the simulated Borrower view.**
  - `tests/test_screens.py:33-36` fails if `borrower.html` + `ruri.js` contain any of these, compared in lower case: `/officer-decision`, `/officer-view`, `/policy-search`, `name="act"`, `approve`, `decline`, `record decision`, `flags`, `flags for officer`, `reason`, `case timeline`, `/events`, `/v2/metrics`.
  - So no new text, comment or identifier may contain those words: no `reason` variable, and no "approve" in examples.
- CSP allows only `'self'`: no external scripts, styles or fonts, and no inline event-handler attributes.
- Pages declare `color-scheme: light`. There is no dark theme.
- This is plan decision D7 (`ask` replaces `confirm`). D4: polls are reads only; `watch` itself never writes.

## Do not
- Touch files outside the `files` list, including `officer.html` and `borrower.html`. Prompts 03, 04 and 06 wire the helpers in.
- Change `getJSON`, `errorText`, `addAck` or the page fetch wrappers' 401 redirect.
- Add dependencies, abstractions or config that aren't listed here.
- Create or switch branches, commit, or push.

## Done when
```bash
cd ruri-bot/prototype
DEMO_OFFLINE=1 .venv/bin/python -m pytest -q tests/test_shared_ui.py tests/test_screens.py
DEMO_OFFLINE=1 .venv/bin/python -m pytest -q
```
- In a browser console on `/borrower`:
  - `ask('Line 1\nLine 2').then(console.log)` shows a modal with two lines; Escape logs `false`.
  - `notice('Hi', 'info', {label:'Show it', onClick(){}})` shows the bottom notice.
  - `const w = watch(async()=>console.log('tick'), 1000)` ticks only while the tab is visible; `w.stop()` stops it.
