---
type: prompt
plan: "[[2026-12-02-demo-hardening]]"
id: 06
unit:
status: todo
model: sonnet
effort: medium
depends_on: [02]
parallel_group: D′
files:
  create: []
  modify: [ruri-bot/prototype/static/borrower.html, ruri-bot/prototype/tests/test_borrower_chat.py]
  delete: []
---
# 06 · Borrower view polish: refreshes on its own, no raw errors, no native dialogs

## Task
Polish only; no new borrower features. The chat layout, voice, Listen and translation belong to the `borrower-chat-voice` plan, so leave them as they are. In `ruri-bot/prototype/static/borrower.html`:

1. **Refresh on its own.** While a Case is open, poll it every 5000 ms with `watch()` from `ruri.js` (prompt 02).
   - Call `GET /v2/engine/cases/{current.engine_case_id}` with `getJSON`.
   - When `audit.events`, the number of `rounds` or `replies.length` changed, call the page's existing render (`show(j)`) **only if the borrower isn't typing**: the reply box is empty or not focused.
   - Otherwise show `notice(t('newMessage'), 'info', { label: t('showIt'), onClick: () => show(j) })`.
   - Add `newMessage` and `showIt` to the page's translation table (the `t()` strings), for every language the table already has. Copy the pattern of existing keys.
   - The open Case route returns sent messages only to non-officers (supervised-autonomy D9). Don't change that.
   - Polling must never `POST`.
2. **Guards against undefined.**
   - `borrower.html:482` reads `names.length` where `names = r.round === 1 ? r.files : r.new_files`. Use `(names || []).length`.
   - Apply the same guard to other nested reads in `show` that can be missing (`r.message`, `j.replies`, `j.outbox`).
   - No path may put "Cannot read properties of undefined" on screen. Where a `catch (e)` shows `e.message`, show `t('somethingWrong')` for a `TypeError`, and log the detail with `console.warn`.
3. **Busy states.** Every action button (start the application, send papers, sample visit, send a reply, tap replies, Stop messages) calls the existing `busy(true)` / `busy(false)` (`borrower.html:265`). A second tap while busy does nothing.
4. **Native dialog.**
   - Replace `confirm(t('stopConfirm'))` at `borrower.html:646` with `await ask(t('stopConfirm'), t('stopYes'), t('stopNo'))`.
   - Add `stopYes` and `stopNo` to every language in the table: English "Stop messages" / "Keep them". In the others, write the same meaning in that language. For Ilocano and Hiligaynon, use the Tagalog text, as the table already does for missing strings.
5. **360px.** No sideways page scroll at 360px wide. Tables and long tokens (Case ids) wrap or scroll inside their box.
6. **Tests**: extend `ruri-bot/prototype/tests/test_borrower_chat.py` with eval case 32 (put a comment naming it):
   - `/borrower` contains `watch(`, `ask(`, `newMessage` and `stopYes`, and does **not** contain `confirm(`.
   - A `GET /v2/engine/cases/{id}` five times (anonymous, as the Borrower view does) leaves the event `total` unchanged. Read it as a signed-in officer from `…/events`; copy the sign-in from `tests/conftest.py`.
   - The existing tests in `tests/test_screens.py` (borrower markers at `:19-30`, the officer-word scan at `:33-36`, the acknowledgement at `:70`) still pass unchanged.

## Context
- Repo root: `/Users/alessandrocruz/Code/talino-fintech-foundry/amihan-inclusive-payments-main`.
- The page structure:
  - `load()` (`borrower.html:588`) starts the page;
  - `startApplication` (567) posts `/v2/engine/cases` with `application_text` and a `retry_key`;
  - `sendVisit` (607) posts `…/documents`;
  - `sendReply` (631) posts `…/replies`;
  - `busy` (265), `fail` (269), `bubble` (270).
- `ruri.js` (prompt 02): `watch(fn, ms)`, `ask(text, ok, cancel)` and `notice(text, kind, action)`.
- **Never add officer-only content.** `tests/test_screens.py:33-36` fails if `borrower.html` + `ruri.js` contain any of these, compared in lower case: `/officer-decision`, `/officer-view`, `/policy-search`, `name="act"`, `approve`, `decline`, `record decision`, `flags`, `flags for officer`, `reason`, `case timeline`, `/events`, `/v2/metrics`. That includes code comments and variable names.
  - Note: the test reads `/events` from the **test** client, not from the page. The page must not reference `/events`.
- Keep these as they are:
  - every id `test_screens.py:24` lists: `id="chat"`, `id="replyBox"`, `id="simulate"`, `id="visitFiles"`, `/replies`, `/documents`;
  - the `href="/"` link;
  - the fetch wrapper with `location.assign('/login')` (`borrower.html:13-14`).
- Hard rule 10: synthetic data only. The data notice and acknowledgement stay on every upload path.

## Do not
- Touch files outside the `files` list. If you must, stop and report why.
- Add borrower features, or change routes, payloads, the voice or Listen code, or the language rules.
- Add dependencies, abstractions or config that aren't listed here.
- Create or switch branches, commit, or push.

## Done when
```bash
cd ruri-bot/prototype
DEMO_OFFLINE=1 .venv/bin/python -m pytest -q tests/test_borrower_chat.py tests/test_screens.py tests/test_voice_and_translation.py
DEMO_OFFLINE=1 .venv/bin/python -m pytest -q
```
- In a browser at 360px, an officer's "More info requested" appears in the borrower chat within about 5 s without a reload.
- Stop messages uses the in-page dialog.
- Typing in the reply box is never wiped by a refresh.
