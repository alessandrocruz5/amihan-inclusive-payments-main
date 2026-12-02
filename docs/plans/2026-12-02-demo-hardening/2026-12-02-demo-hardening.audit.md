
## Audit · demo-hardening · 2026-12-02 · Codex (GPT-6) · PASS-WITH-CHANGES
Status: applied 2026-12-02: 2 applied, 0 disputed

Graph built: none · Symbols traversed: 5 · Missed blast-radius items: 0

| Sev | Check | Finding | Evidence | Fix |
|---|---|---|---|---|
| FIX | Model fit | Prompt 01 uses `sonnet` while modifying the project's high-stakes `app.py`; workflow §6 requires `opus` for any high-stakes path. | `../amihan-inclusive-payments/CLAUDE.md:28-33` marks `ruri-bot/prototype/app.py` high-stakes; `prompts/demo-hardening-01-api-fields.md:7,13` selects sonnet and modifies it; plan `:214` repeats the model. | Set prompt 01 and the plan's prompt table to `opus`, high effort, and add a one-line justification. |
| FIX | Usability | End-to-end verification omits the project's required compile check, so the plan's final gate does not run every `## Commands` line. | `../amihan-inclusive-payments/CLAUDE.md:12-15` requires pytest and `compileall`; plan `:230-242` runs pytest, check scripts and server checks but not compileall. | Add `.venv/bin/python -m compileall -q -x '\.venv' .` from `ruri-bot/prototype` to end-to-end verification. |

**Bloat estimate:** planned ~16 unique files / ~700 LOC; minimal viable ~16 files / ~500 LOC. The bulk is required UI behavior and its tests; no speculative dependency or unrelated abstraction found.
**Model cost:** 01 → opus (high-stakes `app.py`; one additive API field plus scenario data); 04 → opus (officer-view gate); remaining prompts → sonnet (layered UI, tests and docs).

### Prompt for Claude
Run: `/apply-review demo-hardening`

Or, without claude-config, paste:
~~~text
Repo: /Users/alessandrocruz/Code/talino-fintech-foundry/amihan-inclusive-payments-main
Plan: docs/plans/2026-12-02-demo-hardening/2026-12-02-demo-hardening.md
Apply only these findings:
- `docs/plans/2026-12-02-demo-hardening/prompts/demo-hardening-01-api-fields.md:7` and plan `:214`: this prompt modifies high-stakes `ruri-bot/prototype/app.py` but selects sonnet. Select opus/high and add a one-line model justification.
- `docs/plans/2026-12-02-demo-hardening/2026-12-02-demo-hardening.md:230-242`: the end-to-end gate omits required project command `.venv/bin/python -m compileall -q -x '\.venv' .`. Add it, run from `ruri-bot/prototype`.
Files you may touch: the plan and `prompts/demo-hardening-01-api-fields.md` only. Do not edit code, create/switch branches, commit or push. Done when both plan fixes are present and the verification list includes pytest and compileall.
~~~
