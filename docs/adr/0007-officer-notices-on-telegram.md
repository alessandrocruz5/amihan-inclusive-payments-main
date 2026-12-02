---
status: accepted
date: 2026-12-02
---
# The app tells officers on Telegram when a borrower applies, with a fixed facts-only notice; no model sends it

ADR 0005 lets Hermes call the app and never the reverse, so today nothing reaches Telegram when a
borrower applies: the officer has to look at the queue. The team's Hermes board shows officers
getting status and a daily digest in Telegram. This ADR adds the smallest piece of that: a notice
when a borrower starts an application, sent by the app's own code, not by Hermes or any model.

## Decision

1. **What is sent.** One notice per new borrower application (a Case opened from borrower chat). A
   retried submission (same retry key) or any later activity on the Case sends nothing. Officer-opened
   Cases send nothing.
2. **What it says.** A fixed template, filled by code: the Case ID, applicant name as entered, product,
   the Case status, and the checklist items still outstanding, plus a link to the officer screen.
   Facts only: no score, no decision wording (checked before sending; a notice that fails the check
   is not sent), numbers masked (Hard rule 9). It never repeats the borrower's own application text.
3. **Who receives it.** Only the numeric Telegram chat IDs in `TELEGRAM_NOTIFY_CHAT_IDS`, which the
   team keeps to the same allowlisted test officers as Hermes. Adding a person needs sign-off.
4. **How it is sent.** The app calls the Telegram Bot API `sendMessage` over HTTPS, outbound only,
   with `TELEGRAM_NOTIFY_BOT_TOKEN`. It may be Hermes's bot (sending does not conflict with Hermes
   reading messages) or a separate notice bot. Without both settings, notices are off.
5. **Logged, never blocking.** Every attempt is an `officer_notified` event on the Case timeline (Hard
   rule 8): the text, how many chats it went to and how many accepted it, and any error. Never the
   token or the chat IDs. A failed or slow send (5 s limit) never fails the borrower's application.
6. **Not changed.** Hermes still only answers officers through the MCP read tools; ADR 0005's
   direction for Hermes stands. Approvals, borrower messages and digests in chat are not part of this.

## Considered Options

- **Hermes polls the app with a cron job and messages officers**: rejected. It turns Hermes's cron
  tool back on and puts a model between the record and the notice.
- **A Telegram notice only in the 7am digest**: kept for later. Not immediate enough for a demo.

## Consequences

- New settings on Vercel (Production only): `TELEGRAM_NOTIFY_BOT_TOKEN` (secret),
  `TELEGRAM_NOTIFY_CHAT_IDS`, `RURIBOT_PUBLIC_URL`. Previews stay without them, so they never notify.
- Outbound traffic from the app now includes `api.telegram.org`.
- Eval case 27 (`tests/test_officer_notices.py`).

## Acceptance

Accepted by Jhonar on 2026-12-02 for the demo, on the team's behalf, when deploying to production. The team reviews it in the pull request that adds it.
