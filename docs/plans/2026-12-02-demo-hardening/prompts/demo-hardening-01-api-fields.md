---
type: prompt
plan: "[[2026-12-02-demo-hardening]]"
id: 01
unit:
status: todo
model: opus
effort: high
depends_on: []
parallel_group: A
files:
  create: [ruri-bot/prototype/tests/test_demo_run.py]
  modify: [ruri-bot/prototype/app.py, ruri-bot/prototype/case_engine.py]
  delete: []
---
# 01 · Scenario labels on `/v2/cases` and `opened_at` on the Case list

## Task
Add two **additive** API fields, approved by the user on 2026-12-02 (plan decision D3), and write eval case 29's tests.

1. **`GET /v2/cases`** (`ruri-bot/prototype/app.py:603-610`, `v2_cases`):
   - Give each case row `category` and `note`, taken from `samples_20/expected_20.json` → `cases[<case_id>]["category"]` and `["note"]`. Use `None` for both if the case is missing there.
   - Add a top-level `categories`, a copy of `expected_20.json`'s top-level `categories` (a dict of category id to count, e.g. `{"clean": 6, "missing_documents": 5, …}`).
   - Add a small loader `_scenarios()` next to `_cases_file()` (`app.py:505`), in the same style: `json.loads((SAMPLES_20 / "expected_20.json").read_text())`.
   - **Copy only `category` and `note`.** Never copy `expected_status`, `checklist`, `gaps`, `flags`, `gap_clauses`, `unrecognised` or anything else: the demo must show the agent's result, not the answer key.
2. **`GET /v2/engine/cases`** (`app.py:1015-1018` → `CaseEngine.list_cases`, `ruri-bot/prototype/case_engine.py:1539-1553`): each row gains `opened_at`.
   - Add `opened_at: Optional[str] = None` to `CaseState` (`case_engine.py:173`, a strict, frozen pydantic model). Put it after `opened_via` with a short comment: `# the case_opened event's "at" (PH time ISO)`.
   - Set it in `CaseEngine.get()` (`case_engine.py:1368`; the `CaseState(...)` constructor call is at `:1454`) from `evs[0].at`. `get()` already checks that `evs[0].kind == "case_opened"`.
   - Add `"opened_at": st.opened_at` to the dict in `list_cases`.
3. **Tests**: create `ruri-bot/prototype/tests/test_demo_run.py` (eval case 29, part 1), with a module docstring naming eval case 29 and plan decision D3:
   - Every `/v2/cases` row has `category` in `expected_20.json`'s `categories` keys and a non-empty `note`. The top-level `categories` equals the file's.
   - No row carries any of `expected_status`, `checklist`, `gaps`, `flags`, `gap_clauses`, `unrecognised`.
   - After opening two Cases through `POST /v2/engine/cases` (`{"sample_case": "C07"}`, then `{"sample_case": "C19"}`), the signed-in officer's `GET /v2/engine/cases` returns both with `opened_at`. Each value equals the `at` of that Case's first event from `GET /v2/engine/cases/{id}/events`, and the C19 value is at or after the C07 value.
   - Engine level: `CaseEngine(store).get(id).opened_at` equals what a second engine on the same store replays (replay equality, as in `check_case_engine.py:326`).

## Context
- Repo root: `/Users/alessandrocruz/Code/talino-fintech-foundry/amihan-inclusive-payments-main`. Work in `ruri-bot/prototype`.
- Test setup to copy:
  - `tests/conftest.py`: `officer_env(monkeypatch, tmp_path)` (line 27), `sign_in_officer(client)` (line 36) and the `client` fixture (line 55).
  - `tests/test_screens.py:14-17`: the `gated` fixture (sets `DEMO_OFFLINE=1` and `officer_env`).
  - `tests/test_cost_and_retention.py:140-157`: listing `/v2/engine/cases` in a test.
  - `GET /v2/engine/cases` and `…/events` are officer-only (`gate.py:51-58`), so sign in first. `/v2/cases` and `POST /v2/engine/cases` are open.
- `_engine_view` (`app.py:820`) is the single-Case payload that the MCP server's `get_case` reads. **Do not add `opened_at` there**; the MCP contract stays unchanged.
- Hard rules: synthetic data only; nothing decides or scores. These fields are read-only facts from files and the timeline.
- The PR description must tell the team about the two additive fields (CLAUDE.md "Contracts").

## Do not
- Touch files outside the `files` list. If you must, stop and report why.
- Rename or remove any existing response key, or change the store schema, migrations, `case_store.py` or `pg_store.py`.
- Add dependencies, abstractions or config that aren't listed here.
- Create or switch branches, commit, or push.

## Done when
```bash
cd ruri-bot/prototype
DEMO_OFFLINE=1 .venv/bin/python -m pytest -q tests/test_demo_run.py
DEMO_OFFLINE=1 .venv/bin/python -m pytest -q
for f in check_case_engine check_planner check_replies check_application; do DEMO_OFFLINE=1 .venv/bin/python $f.py; done
```
- `curl -s localhost:8000/v2/cases | python3 -m json.tool | head -30` (with the app running offline) shows `category` and `note` on C01, and no `expected_status` anywhere.
