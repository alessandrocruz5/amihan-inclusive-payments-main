# 01: Synthetic-data acknowledgement on borrower chat and borrower-started applications

Status: ready-for-agent
Created: 2026-11-30
Blocked by: none

**What to build:** Borrower chat and borrower-started applications currently skip the synthetic-data acknowledgement that the officer's live upload requires. Add the same "synthetic test documents only" confirmation to every path that sends a borrower's words or documents to the agent, so no real borrower can use the demo without seeing the rule. This is the one known gap that touches CLAUDE.md guardrail 4 (synthetic data only), so it goes first.

**Source:** Known gap in `docs/features/2026-11-30-agent-loop-and-ui.md`; `SUMMARY.md` status section; spec user stories 3 and 4.

- [ ] `POST /v2/engine/cases` (borrower-started application) refuses a request without the acknowledgement, with a clear error
- [ ] `POST /v2/engine/cases/{id}/replies` (borrower chat reply) refuses a request without the acknowledgement, or the chat screen requires it before the first message
- [ ] The borrower screen (`/borrower`) shows the notice before "Start my application" and before the first chat message
- [ ] The acknowledgement is recorded on the Case timeline with its timestamp, the same way the officer upload acknowledgement is
- [ ] Checks: `check_application.py` and `check_replies.py` cover the refusal and the recorded event; `tests/test_screens.py` checks the notice is shown
