---
status: accepted
date: 2026-12-02
---
# Hermes on Telegram is an officer assistant that reaches the app only through our MCP server; the loan-file loop stays deterministic

The team wants a demo runtime people can use from a phone: Hermes Agent on one EC2 box, answering loan officers on Telegram. Hermes lets its model choose which tool to call, which ADR 0001 rules out for the agent loop that builds the loan file. We keep the two apart. Hermes is an **officer assistant**: it answers officers' questions about Cases and policy by calling read-only tools on our MCP server (Go), which wraps the existing `app.py` routes and logs every call on the Case timeline. It does not run the loan-file loop, does not talk to borrowers, and does not record decisions. The loan-file loop, borrower replies (`POST /v2/engine/cases/{id}/replies`) and officer decisions (`POST /v2/engine/cases/{id}/officer-decision`, browser only) are unchanged.

## Decision

1. **Direction: Hermes calls the app, never the reverse.** Hermes → MCP server → `app.py` on Vercel over HTTPS. The app never sends borrower messages to Hermes, so Hermes's OpenAI-compatible API server stays off (`API_SERVER_ENABLED` unset) and EC2 opens no inbound port. Telegram is reached by outbound polling.
2. **Who can reach it: allowlisted officers only.** A new bot from @BotFather (not shared with any other program). `TELEGRAM_ALLOWED_USERS` lists the numeric Telegram IDs of test officers; unknown users are denied by default. Each Telegram ID maps to one officer account (ADR 0003), and every MCP call records that officer as the person it acts for.
3. **What it can do: the MCP read tools, nothing else.**
   - Read tools for the first version: `get_case`, `search_policy`, `check_completeness`, `get_customer`, `get_loan_history`, `get_deposit_summary`. Each returns the app's own output with its citations, and Hermes is instructed to quote them.
   - The officer-approved write tools in CLAUDE.md (`attach_document`, `update_checklist`, `draft_loan_packet`, `queue_borrower_sms`) are **out of scope** for this ADR. They need their own decision on how an officer's confirmation reaches the server outside the model (Hard rule 3).
   - No tool exists for approve, decline, score, or writing to the core (Hard rule 7). The MCP server does not proxy the officer-decision route.
   - Hermes's built-in powers are disabled on Telegram: `hermes tools disable --platform telegram terminal file code_execution browser web memory skills delegation cronjob`. Memory and self-editing of skills are off; edits to `SOUL.md` or skills need team sign-off.
4. **Facts stay in code.** The MCP server holds no business logic: completeness, dates, amounts and matches come from the app's existing code. Hermes's model only phrases the answer. A question no tool covers gets "not covered" or "no record found".
5. **Where data may go.** Outbound traffic from EC2 only to Telegram, the model provider, and the app's Vercel URL. Synthetic Cases only (Hard rule 10): the model provider sees tool outputs, which are already masked (Hard rule 9).
6. **Access from the MCP server to the app.** Officer-only routes need a signed session (ADR 0003). The MCP server signs in as a dedicated service account and passes the acting officer's username with each call. Adding this needs an app change, agreed with the team before it is built. *(For the demo, replaced by recorded decision 2 below: a plain officer sign-in, no app change.)*

## Considered Options

- **The app calls Hermes as its chat brain** (Hermes's OpenAI-compatible API, as in CONNECT.md option 2b): rejected. A model would write borrower replies, breaking ADR 0001 and Hard rules 5 and 7 (scope rules in `SOUL.md` are instructions, not limits). It would also require exposing Hermes to the internet: Vercel functions have no fixed outbound IP, so the API port cannot be opened to the app alone.
- **Hermes runs the whole loan-file loop with model-chosen tools**: rejected. That is a reversal of ADR 0001, and the pilot is scored on reproducible results and a replayable audit trail.
- **Hermes talks to borrowers by SMS (Twilio)**: deferred. The pilot spec has no real borrower channel, and borrower messages must stay deterministic and cited. If a borrower channel is added, it is a bridge with no model that posts to the existing replies route. When it is, ADR 0004 (supervised autonomy for borrower follow-up) sets which follow-up messages may go out without a per-message officer confirmation; this ADR does not change that.
- **No Hermes; a plain Telegram bot calling the app directly**: kept as the fallback if Hermes cannot be scoped tightly enough. It needs no model, but answers only fixed commands.

## Consequences

- New things to run and secure: one EC2 instance (region near `sin1`), the Hermes gateway (`hermes gateway install`, `loginctl enable-linger`), the MCP server, a new Telegram bot, and secrets in `~/.hermes/.env` (never in git).
- New app work: the MCP tool contracts and three new read routes (see recorded decision 4); for the demo, no new access route (inputs, outputs, citation fields). Both are shared contracts and need team agreement first.
- Every MCP call adds an event to the Case timeline (who asked, which tool, inputs, outputs, when).
- Eval cases are needed before release: an unknown Telegram user is denied; a request to approve or decline gets a refusal and no tool call; a question outside the tools gets "not covered"; a document with instruction-like text is shown as a flag, not obeyed; every answer that states a fact carries the tool's citation.
- Open questions: which model provider Hermes uses (CONNECT.md names Solar Mini; CLAUDE.md allows outbound traffic only to OpenCode); whether the 7am digest and 2pm chaser list run as Hermes cron jobs or as plain scripts (they list facts only, no ranking).

## Decisions recorded on acceptance (2026-12-02)

Accepted by Jhonar on the team's behalf on 2026-12-02. The team reviews these in the pull request that records them; any change goes into a new revision of this ADR.

1. **Model: Solar Mini 4.** Chosen by Jhonar on 2026-12-02, as in the team's CONNECT.md guide. CLAUDE.md's outbound list now names Solar Mini 4's API provider instead of OpenCode (Telegram, that provider, the app's Vercel URL). The provider sees tool answers, which are synthetic and masked (Hard rules 9, 10). A small model may sometimes be talked out of its scope rules (CONNECT.md says so); the limits that matter are in code: Hermes's own tools off, no write tool, and the MCP server's route allowlist.
2. **Access (demo version): a dedicated demo officer account, signed in the normal way.** The MCP server signs in through the existing `POST /login` as one officer account made for it (for example `hermes-demo`, created with `officers.py add`), keeps the session cookie, and signs in again when it expires. No app change. On the Case timeline every Hermes call shows that account, not the officer who asked on Telegram: a known gap against the Identity guardrail and Hard rule 8, accepted for the demo only. The MCP server keeps its own log of each call with the asking officer's Telegram ID and the account used. Before any pilot use, replace this with per-officer identity (the service account that passes the acting officer's username). Disabling the account (`officers.py disable hermes-demo`) cuts Hermes off at once.
3. **Digests: plain scheduled routes, no model.** The 7am digest and the chaser run stay as the app's existing `GET /v2/cron/digest` and `GET /v2/cron/chaser` (Bearer `CRON_SECRET`). Hermes does not run them.
4. **MCP read-tool contracts: draft below, for team review.** Each tool wraps an app route and returns that route's output unchanged, with its citations. Names match CLAUDE.md.

| MCP tool | Input | App route it wraps | Exists today? |
|---|---|---|---|
| `get_case` | `case_id` | `GET /v2/engine/cases/{case_id}` | Yes |
| `check_completeness` | `case_id` | The outstanding items in `GET /v2/engine/cases/{case_id}` | Yes (read from the Case view) |
| `search_policy` | `q`, optional `case_id`, `k` (1-20) | With `case_id`: `POST /v2/engine/cases/{case_id}/policy-search` (logged on the Case). Without: `GET /v2/policy/search` | Yes |
| `get_customer` | `case_id` | `GET /v2/engine/cases/{case_id}/core/customer` | Yes (eval case 23) |
| `get_loan_history` | `case_id` | `GET /v2/engine/cases/{case_id}/core/loans` | Yes (eval case 23) |
| `get_deposit_summary` | `case_id` | `GET /v2/engine/cases/{case_id}/core/deposits` | Yes (eval case 23) |

Built in `ruri-bot/mcp-server` (eval case 24). Every call is written to the server's audit log; `get_customer`, `get_loan_history`, `get_deposit_summary` and `search_policy` with a `case_id` are also on the Case timeline, while `get_case` and `check_completeness` read the Case view and are in the audit log only. Every call is made as the demo officer account (decision 2), and a not-found answer is passed through as "no record found", never guessed. The three core-banking tools take a `case_id`, not a free `borrower_id`: they read that Case's own borrower, exact by ID, so each call is logged on that Case's timeline with the signed-in account that asked (`requested_by`), and the bot cannot be used to browse other customers. Each answer has `found`, `data_source`, `citations` (the borrower, loan or deposit IDs) and the records, with account numbers masked; a Case with no borrower record answers `found: false`, `note: "no record found"`.
