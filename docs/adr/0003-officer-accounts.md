---
status: accepted
supersedes: 0002-password-gated-demo
---
# Loan officers sign in with their own accounts; the Borrower view is open

ADR 0002 gated the whole demo behind one shared password (`DEMO_PASSWORD`) and said to replace it with real sign-in once per-user accounts were needed. We need them now: every officer action on a Case timeline should name the officer who took it, and a shared password cannot be withdrawn from one person. Officers now sign in with a username and password of their own (`officers.py`, `gate.py`). Passwords are stored only as salted scrypt hashes, in the `officers` table in Postgres (migration `0003_officers.sql`), or in a local JSON file when no database is set. A signed, HTTP-only, same-site session cookie lasts one working day and is signed with `SESSION_SECRET`. Every request re-checks the account, so disabling an officer ends their session at once.

Only officer screens and officer-only routes need a session: the officer screen, the queue, the all-Case Case list, metrics, policy search, and each Case's officer view, officer decision, timeline (events) and metrics. The simulated Borrower view and the borrower's own routes (open a Case, upload documents, reply, read the Case) stay open, because the demo holds synthetic data only and the Borrower view stands in for a borrower who has no account. `DEMO_PASSWORD` no longer gates anything.

## Considered Options

- Keep the shared password and add a name field: rejected, anyone with the password can act as any officer.
- Per-user accounts for officers and borrowers: rejected for now, the pilot spec has no real borrower channel or borrower login.
- An identity provider (Google, Microsoft): deferred until a pilot bank names one; it would replace the password check, not the session or the route rules.

## Consequences

- Production needs `SESSION_SECRET` set, migration 0003 run, and at least one officer added with `python officers.py add <username>`. Without the secret or a database, officer sign-in fails closed.
- The temporary demo store (`DEMO_EPHEMERAL_STORE`) has no account store on Vercel, so officers cannot sign in to it.
- With the Borrower view open, anyone with the link can open a Case and upload documents. Usage caps and the synthetic-data notice remain the guard against real borrower data. Revisit before any real borrower uses the app.
