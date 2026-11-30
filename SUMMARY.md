# RuriBot: summary

RuriBot prepares a farmer's agri loan file for a loan officer. It reads the uploaded documents, checks them against the bank's records and the policy checklist, asks the borrower for what is missing, and assembles a cited loan file. **The agent prepares; a person decides.** It never approves, declines or scores.

Synthetic data only. Clause IDs in `policy.yaml` are placeholders.

## What it does

- **Quick Gap List (v1):** upload documents, get one list of what is present, wrong or missing, cited to the checklist. Works on Vercel because nothing is saved.
- **Loan file (v2):** a case is kept across visits. Each lookup, reading, check, message and officer view goes on an append-only, tamper-evident timeline.
- **Borrower side:** start an application in chat, reply to the gap list, and return with new documents. Replies are linked to checklist items.
- **Officer side:** case queue, loan file, policy search, officer decision (approve, decline or request more information) and per-case metrics.

## How it runs

| Setting | Effect |
|---|---|
| No API key, `DEMO_OFFLINE=1` | Synthetic samples only; answers come from recorded readings |
| `ANTHROPIC_API_KEY` set | Other uploads are read by Claude; synthetic samples still use recorded readings |
| `DATABASE_URL` set | Cases are stored in Neon Postgres (required on Vercel) |

Full run and deploy steps are in [ruri-bot/prototype/README.md](ruri-bot/prototype/README.md).

## Where things are

| Path | Contents |
|---|---|
| `ruri-bot/prototype/app.py` | Web routes and the v1 check |
| `ruri-bot/prototype/process.py`, `lookup.py`, `solution.py` | Document reading, bank lookups, messages and loan files |
| `ruri-bot/prototype/case_engine.py`, `case_store.py`, `pg_store.py` | Cases and their timelines (file or Postgres store) |
| `ruri-bot/prototype/policy.yaml`, `policy_docs/` | Checklist and searchable policy text |
| `ruri-bot/prototype/samples/`, `samples_20/` | Synthetic documents and expected results |
| `CLAUDE.md` | Project rules and evaluation targets |
| `evals.md` | How to run the checks and what passes |
| `docs/features/2026-11-30-agent-loop-and-ui.md` | Latest feature changes and known gaps |

## Status

- Offline check scripts: all 10 pass.
- Test suite: 181 passed, 3 failed, 43 errors. Not yet investigated.
- Vercel: Quick Gap List works. Case features need `DATABASE_URL` set on Vercel and the migration run. Not yet confirmed on the live site.
- Known gaps: borrower chat and borrower-started applications don't require the synthetic-data acknowledgement; no test covers real documents.
