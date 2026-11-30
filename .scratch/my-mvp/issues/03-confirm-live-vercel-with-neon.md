# 03: Confirm the live Vercel deployment with Neon

Status: ready-for-agent
Created: 2026-11-30
Blocked by: 02

**What to build:** Quick Gap List works on Vercel, but Cases do not yet persist there. Set `DATABASE_URL` (Neon) and `DEMO_PASSWORD` on Vercel, run `python pg_store.py migrate`, then confirm on the live URL that a Case opened on one visit is still there on the next. Until this is checked on the live site, the pilot demo is not ready to show.

**Source:** `SUMMARY.md` status ("not yet confirmed on the live site"); Known gap 6 in the feature doc; spec user stories 1, 2, 10 and 13.

- [ ] `DATABASE_URL` and `DEMO_PASSWORD` set on Vercel for the production deployment; no preview deployment has an API key (spec user story 7)
- [ ] `pg_store.py migrate` run against the Neon database, and the run recorded
- [ ] On the live URL: sign in, open a synthetic Case, sign out, sign in again, and the Case and its timeline are still there
- [ ] The timeline's hash chain verifies on the live URL after the restart
- [ ] `DEMO_EPHEMERAL_STORE` is not set on production, so Cases persist
