# ADR 0005: decisions the team needs before Hermes is built

Status: for team review. Summary of `docs/adr/0005-hermes-telegram-officer-runtime.md` (proposed).
Nothing here is decided, and nothing is built until ADR 0005 is accepted (CLAUDE.md, Hard rules).

## What is already done (so it is not decided twice)
- Chaser list for silent borrowers: built and live (`GET /v2/chaser-list`, officer-only, facts only, sends nothing). Its crash on a failed opening was fixed in PR #12.
- Core banking in Neon Postgres: 19 synthetic borrowers seeded; production reads them from Neon when `CORE_BANKING_SOURCE=postgres`.
- Supervised autonomy table (`autonomy_settings`, migration 0004_autonomy): created in Neon. This is not ADR 0004 acceptance.

## Decisions needed for ADR 0005
1. **Model provider for Hermes.** CONNECT.md names Solar Mini; CLAUDE.md allows outbound traffic only to OpenCode. Pick one and update the allowed egress list to match.
2. **Service account for the MCP server.** The MCP server signs in to officer-only routes as a dedicated account and passes the acting officer's username with each call. Needs an app change, agreed before it is built (ADR 0005 consequences; ADR 0003).
3. **MCP read-tool contracts.** Names and fields for `get_case`, `search_policy`, `check_completeness`, `get_customer`, `get_loan_history`, `get_deposit_summary`. Shared contracts: teammates depend on them (CLAUDE.md, "Contracts").
4. **Digests and chaser run.** Hermes cron jobs, or plain scripts (the 7am officer digest and the 2pm chaser list). Both list facts only, with no ranking.

## Blocked until the above
- Build the MCP server's read tools (Go). The server is not in this repo.
- Set up Hermes on EC2 and the Telegram bot, following ADR 0005 once it is accepted.
- Hermes eval cases listed in ADR 0005 (unknown Telegram user denied; approve/decline refused with no tool call; out-of-scope question answered "not covered"; instruction-like document text flagged, not obeyed; every fact cited).

## Not in scope for ADR 0005
- Officer-approved write tools (`attach_document`, `update_checklist`, `draft_loan_packet`, `queue_borrower_sms`). They need their own decision on how an officer's confirmation reaches the server.
- Borrower SMS channel: deferred.
- ADR 0004 (supervised autonomy for borrower follow-ups): separate decision.
