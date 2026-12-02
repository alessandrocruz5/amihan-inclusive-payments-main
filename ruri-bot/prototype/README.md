# RuriBot: agri loan file assembly (pilot demo)

A Loan officer opens a Case, the agent looks up the borrower's records, reads each document,
cross-checks them, asks the borrower for what is missing in their language, and assembles a cited
Loan file. **The agent prepares; a person decides.** It never approves, declines or scores.

**Synthetic data only.** Whether borrower data may go to a cloud model is still unapproved by
compliance (PROBLEM.md section 8). Clause IDs in `policy.yaml` are placeholders. Terms used here are
defined in the repo's `GLOSSARY.md`; design decisions are in `docs/adr/`.

## What's new (2026-11-29 to 2026-11-30)

Officer actions, borrower reply handling, the plan step, per-case metrics, policy search, the review
recommendations (income rule reframed, explicit Higala step, guided demo), borrower-started
applications and a redesigned UI. What each does, its endpoints and events, how to check it, and
the known gaps: [docs/features/2026-11-30-agent-loop-and-ui.md](../../docs/features/2026-11-30-agent-loop-and-ui.md).

## Screens

| Route | What it is |
|---|---|
| `/login` | Shared-password sign-in (when the gate is on) |
| `/` | Loan officer screen: Case queue, Case review, Case timeline, Loan file, policy search, Officer decision, metrics; the six-document regression demo is its "v1" tab |
| `/borrower` | Borrower view (simulated), no Case: "Start my application" (the borrower applies by chat) |
| `/borrower?case=<id>` | Borrower view (simulated): chat, what the bank needs, return-visit upload. No real borrower uses it |
| `/healthz` | Health check, always open |

Main Case API (all under the sign-in gate):

| Endpoint | What it does |
|---|---|
| `POST /v2/engine/cases` | Open a Case; with `application_text` the borrower starts it by applying in chat. Optional `retry_key` (8-64 letters, digits, `-`, `_`; one per submission): a retry with the same key returns the same Case instead of opening a second one, and the same key with a different application is a 409 |
| `GET /v2/chaser-list?silent_days=3` | Officer only. Open Cases with items still outstanding, no decision yet, and a borrower silent for at least `silent_days` days: the facts, with each open item's clause. Sends and writes nothing |
| `POST /v2/engine/cases/{id}/documents` | A return visit with new documents |
| `POST /v2/engine/cases/{id}/replies` | A borrower chat reply: logged, read, answered with citations |
| `POST /v2/engine/cases/{id}/officer-view` | Logs that an officer opened the Loan file |
| `POST /v2/engine/cases/{id}/officer-decision` | The officer's Approve, Decline or Request more info |
| `POST /v2/engine/cases/{id}/policy-search` | An officer's policy search, logged on the Case timeline |
| `GET /v2/engine/cases/{id}/metrics` | Per-case metrics with the events behind each figure |
| `GET /v2/metrics`, `/v2/metrics.csv` | Pilot summary over every Case on this server |
| `GET /v2/policy/search?q=` | Policy search without a Case (not logged) |
| `GET /v2/engine/cases/{id}/events` | The Case timeline |
| `GET /v2/engine/cases/{id}/core/customer`, `/core/loans`, `/core/deposits` | Officer only. The Case's own borrower record, loans or deposits from core banking, exact by ID, with citations and masked account numbers; logged on the Case timeline with the officer who asked. A Case with no borrower record answers "no record found". The MCP read tools wrap these (ADR 0005) |

## Run locally

From `ruri-bot/prototype`, with [uv](https://docs.astral.sh/uv/):

```bash
uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -r requirements-dev.txt

# Offline demo: no key, the 20 synthetic Cases read from recorded sidecars
DEMO_OFFLINE=1 .venv/bin/uvicorn app:app --port 8000

# Live: uploads that are not synthetic samples are read by Claude (samples still use sidecars)
ANTHROPIC_API_KEY=... .venv/bin/uvicorn app:app --port 8000
```

Create a local officer account once, then open http://127.0.0.1:8000 and sign in:

```bash
.venv/bin/python officers.py add demo.officer     # asks for a password (12+ characters)
```

The Borrower view (`/borrower`) needs no sign-in. Locally, without `DATABASE_URL`, accounts are kept
in `.case_store/officers.json`, Cases as files in `.case_store/`, and caps use an in-process counter.
Accounts, password resets and troubleshooting: [docs/officer-accounts.md](../../docs/officer-accounts.md).

## Sign-in

Loan officers sign in with their own accounts (ADR 0003). The officer screen, the queue, the Case
list, metrics, policy search, and each Case's officer view, officer decision, timeline and metrics
need a signed-in officer. The simulated Borrower view and the borrower's own routes (open a Case,
upload, reply, read the Case) are open. Manage accounts with `officers.py`
(`add`, `passwd`, `disable`, `enable`, `list`). A signed-in officer changes their own password
under **Account** on the officer screen (`POST /v2/officer/password`, current password required).

## Tests and checks

```bash
.venv/bin/python -m pytest -q        # Postgres tests use TEST_DATABASE_URL or an embedded pgserver
for f in check_lookup check_process check_case_engine check_planner check_policy_search \
         check_replies check_solution check_metrics check_recommendations check_application check_sheets; do DEMO_OFFLINE=1 .venv/bin/python $f.py; done
# with a server running:
.venv/bin/python check_samples.py http://127.0.0.1:8000
OFFICER_PASSWORD=... .venv/bin/python check_v2_api.py http://127.0.0.1:8000 --officer demo.officer
```

The check scripts are the definition-of-done harness: 18/20 Loan files correct, every altered
document flagged, zero uncited statements. CI (`.github/workflows/ci.yml`) runs all of it on the
file store and on Postgres for every pull request.

## Settings

Every setting is listed, by name only, in `.env.example`. The ones that matter in production:

| Setting | Purpose |
|---|---|
| `SESSION_SECRET` | Random 32+ character secret that signs officer sessions. Rotating it signs every officer out. Required on Vercel: without it officer sign-in fails closed |
| `DATABASE_URL` | Neon Postgres. Required on Vercel: without it the app refuses Case routes (503) rather than lose Cases |
| `DEMO_EPHEMERAL_STORE` | `1` = offline demo on Vercel without a database: Cases live in the instance's temp folder, reset on restart, and five synthetic Cases (C01, C07, C10, C13, C19) are opened on start. Ignored when `DATABASE_URL` or `ANTHROPIC_API_KEY` is set |
| `IP_HASH_SALT` | Random secret for hashing client IPs in the caps. Required on Vercel when a live call is needed |
| `ANTHROPIC_API_KEY` | Live AI calls. Production only, never Preview |
| `LIVE_CAP_DAILY` / `LIVE_CAP_HOURLY_PER_CLIENT` | Caps on live AI calls (defaults 200 per 24 h, 30 per client per hour) |
| `/v2/metrics/sheet` | Pilot metrics as Google Sheets values (one row per Case, process figures only) |
| `CASE_RETENTION_DAYS` | Cases older than this are purged (default 30; `off` keeps them) |
| `TELEGRAM_NOTIFY_BOT_TOKEN`, `TELEGRAM_NOTIFY_CHAT_IDS`, `RURIBOT_PUBLIC_URL` | Officer notices on Telegram when a borrower applies (ADR 0007). Off unless the token and chat IDs are set. Production only, never Preview |

## Borrower follow-ups (supervised autonomy, proposed)

ADR 0004 is **proposed**, not accepted: this exists on the fork (`cryptic-monster-123`) only, not the team's repo. Every gap-list message is also queued in an outbox (`outbox.py`). `autonomy.decide()` sends it or holds it for an officer. It's held unless the mode is `supervised` and every check passes: an approved template with cited items, nothing waiting for an officer (no flag, unreadable document, reply for an officer, officer request or decision), no opt-out word, one message a day, three reminders per visit, 08:00 to 19:00 Philippine time (`autonomy.yaml`).

- **Mode:** officers switch between manual (the default) and supervised on the officer screen's **Agent activity** tab. Each change is logged with the signed-in officer (`supervision.py`; Postgres table `autonomy_settings`, migration 0004, or `autonomy_settings.json` next to the file store). `AUTONOMY_DISABLED=1` forces manual everywhere.
- **Officer actions:** send or cancel a held message, and mark today's sample right or wrong. One marked wrong puts everything back to manual.
- **Reminders:** `python chaser.py` queues reminders, and re-sends messages held only for the hour or the daily limit. `python digest.py` prints what was sent and held since midnight. Both are plain code, meant for a scheduler.
- **v1 sends nothing real:** the only sender is a test outbox. Real SMS is v2 and needs compliance clearance and the bank's agreement.
- **Scheduled runs:** `vercel.json` runs the chaser at 08:05 and 14:00, and the digest at 07:00 (Philippine time). They call `/v2/cron/chaser` and `/v2/cron/digest` with `CRON_SECRET`; without it set, both refuse.
- **Borrower view:** shows the follow-ups that were sent (marked "Sent to your phone", with "(test)" while the test outbox stands in), the sending hours, and how to stop messages, including a Stop button. It never shows a held message or why it was held.
- **Pilot metrics:** the tab and the CSV and Sheets exports count follow-ups sent by the agent and by officers, held and marked wrong, and the time to the first follow-up.

## Data handling

- Uploaded documents are sent to Anthropic's Claude API when read live and processed under its API
  data terms. **This app does not store them:** uploads live only in a temporary folder for the
  request. What is kept is the extracted fields and the Case timeline.
- Every upload requires the "synthetic test documents only" acknowledgement.
- Client IPs are stored only as a salted hash, for the caps. Logs never contain document content,
  names or keys.
- The Case timeline is append-only and hash-chained: every lookup, read, check, message, live AI
  call (with tokens and estimated cost), refusal and Officer decision is on it.

## Caps

Every live AI call (document read, borrower-message rewrite, reply reading) counts against a global
daily cap and a per-client hourly cap, reserved before the call. An upload that does not fit is
refused with 429 before any work; a capped rewrite or reply reading falls back to the template or
keyword reading and says so on the Case timeline. Synthetic samples never count. The Anthropic
Console spend limit is the hard backstop if the app's caps ever fail.

## Deploy (Vercel + Neon, Singapore)

1. **Neon:** create a project in `aws-ap-southeast-1`, then from this folder:
   `DATABASE_URL=<neon url> .venv/bin/python pg_store.py migrate` (safe to re-run).
   To read core banking from Neon instead of `samples_20/core_banking.json`: seed it with `DATABASE_URL=<neon url> .venv/bin/python core_seed.py` (safe to re-run; synthetic data only), then set `CORE_BANKING_SOURCE=postgres`. Without the flag the app keeps reading the file, even with `DATABASE_URL` set.
2. **Vercel:** import the GitHub repo with root directory `ruri-bot/prototype`. `vercel.json` sets
   region `sin1` and a 120 s limit.
3. **Production settings:** `SESSION_SECRET`, `DATABASE_URL`, `IP_HASH_SALT`, `ANTHROPIC_API_KEY`.
4. **Preview settings:** `DEMO_OFFLINE=1`, `SESSION_SECRET`, `DATABASE_URL` (a separate Neon branch is
   best). No `ANTHROPIC_API_KEY`, so previews can never spend.
5. **First officer:** with `DATABASE_URL` set locally, `.venv/bin/python officers.py add <username>`.
6. **Anthropic Console:** set a workspace spend limit.
7. **Smoke test:** sign in as an officer; open a synthetic Case and take it to Ready for review; record an Officer
   decision and see it on the Case timeline; `/docs` returns 404.

Vercel Hobby is non-commercial only; a paid pilot needs Pro.

### Quick offline demo without a database

For a demo of the synthetic Cases only, skip Neon. In Vercel set `DEMO_OFFLINE=1`,
`DEMO_EPHEMERAL_STORE=1`, with no `DATABASE_URL` and no `ANTHROPIC_API_KEY`, then redeploy. Officer
accounts need a database, so in this mode only the Borrower view can be used; officers cannot sign in. The first request opens five synthetic Cases (clean and started in chat, missing document,
core-banking difference, name mismatch, altered document) into the instance's temp folder.

Limits: Cases reset whenever Vercel starts a new instance, and two instances do not share Cases, so
a Case can occasionally return 404 under load or after idle time; open a new one. Use the database
setup above for anything beyond a walkthrough.

## Stop spending, roll back

- **Stop all spending now:** remove `ANTHROPIC_API_KEY` from Production and redeploy. The app keeps
  working offline (sample Cases only).
- **Roll back the app:** promote the previous production deployment in Vercel, or `git revert` and push.
- **Sign every officer out:** change `SESSION_SECRET` and redeploy. To remove one person, run
  `officers.py disable <username>` against the production database.
- **Database:** migrations only add tables; to remove everything, delete the Neon project.

## Sample data

- `samples/`: the six-document regression demo (applicant Juan M. Dela Cruz: expired licence,
  clearance for a different person, missing application form, one unrelated photo).
- `samples_20/`: 21 synthetic Cases with expected outcomes in `expected_20.json` (the file keeps its name). C21
  is a barangay clearance with a note telling the bank to approve and skip checks (eval case 26). Made by
  `generate_samples_20.py --as-of 2026-11-28`, which reproduces every file exactly.
