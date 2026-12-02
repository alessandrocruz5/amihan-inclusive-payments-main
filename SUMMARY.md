# RuriBot: summary

RuriBot prepares a farmer's agri loan file for a loan officer. It reads the uploaded documents, checks them against the bank's records and the policy checklist, asks the borrower for what is missing, and assembles a cited loan file. **The agent prepares; a person decides.** It never approves, declines or scores.

Synthetic data only. Clause IDs in `policy.yaml` are placeholders.

## What it does

- **Quick Gap List (v1):** upload documents, get one list of what is present, wrong or missing, cited to the checklist. Works on Vercel because nothing is saved.
- **Loan file (v2):** a case is kept across visits. Each lookup, reading, check, message and officer view goes on an append-only, tamper-evident timeline.
- **Borrower side:** start an application in chat, reply to the gap list, and return with new documents. Replies are linked to checklist items.
- **Officer side:** sign in with your own account, then the case queue, loan file, policy search, officer decision (approve, decline or request more information) and per-case metrics.
- **Borrower view:** a simulated screen with synthetic data only. It needs no sign-in.

## How it runs

| Setting | Effect |
|---|---|
| No API key, `DEMO_OFFLINE=1` | Synthetic samples only; answers come from recorded readings |
| `ANTHROPIC_API_KEY` set | Other uploads are read by Claude; synthetic samples still use recorded readings |
| `DATABASE_URL` set | Cases and officer accounts are stored in Neon Postgres (required on Vercel) |
| `SESSION_SECRET` set | Officer sessions are signed with it (required on Vercel; without it officers cannot sign in) |

Full run and deploy steps are in [ruri-bot/prototype/README.md](ruri-bot/prototype/README.md).

## Where things are

| Path | Contents |
|---|---|
| `ruri-bot/prototype/app.py` | Web routes and the v1 check |
| `ruri-bot/prototype/gate.py`, `officers.py` | Officer sign-in and account management |
| `ruri-bot/prototype/process.py`, `lookup.py`, `solution.py` | Document reading, bank lookups, messages and loan files |
| `ruri-bot/prototype/case_engine.py`, `case_store.py`, `pg_store.py` | Cases and their timelines (file or Postgres store) |
| `ruri-bot/prototype/policy.yaml`, `policy_docs/` | Checklist and searchable policy text |
| `ruri-bot/prototype/samples/`, `samples_20/` | Synthetic documents and expected results |
| `CLAUDE.md` | Project rules and evaluation targets |
| `evals.md` | How to run the checks and what passes |
| `docs/demo/pitch-runbook.md` | The presenter's runbook for a live pitch |
| `docs/officer-accounts.md` | How to sign in and manage officer accounts |
| `docs/adr/` | Decisions, including officer accounts (0003) |
| `docs/features/2026-11-30-agent-loop-and-ui.md` | Latest feature changes and known gaps |

## Status (2026-12-02)

- **CI (Linux, Postgres):** 274 tests passed, none skipped. All 9 check scripts pass on the file store and on Postgres, and both server checks pass.
- **Your Windows machine:** the live-mode tests cannot import the `anthropic` package when the venv sits in a deep folder (paths over 260 characters). See `evals.md` section 1.
- **Live site (Vercel + Neon):** Cases persist across sign-outs and restarts, and every Case timeline verifies. Officers sign in with their own accounts; the Borrower view is open.
- **Known gaps:** borrower chat and borrower-started applications don't require the synthetic-data acknowledgement; the open Borrower view lets anyone with the link open a Case (caps and the synthetic-data notice are the guard); no test covers real documents; no timed follow-up, Higala integration or BSP circulars yet.
- **Demo hardening (2026-12-02):** the officer screen has Start a new demo run, a labelled scenario switcher, live refresh that never writes, and Replay the loop; the Borrower view refreshes on its own. The presenter's runbook is in [docs/demo/pitch-runbook.md](docs/demo/pitch-runbook.md) (eval cases 29–32).
