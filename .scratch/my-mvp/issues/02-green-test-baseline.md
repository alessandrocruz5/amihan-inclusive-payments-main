# 02: Green test baseline on Windows and Postgres

Status: ready-for-agent
Created: 2026-11-30
Blocked by: none

**What to build:** The test suite does not pass cleanly. `pytest` shows 3 failures, and 55 tests are skipped because they need Postgres. The two status sections in the repo also disagree on the counts (`SUMMARY.md` reports 181 passed, 3 failed, 43 errors; the feature doc reports 169 passed, 55 skipped, 3 failed). Fix the Windows retention purge so its tests pass, run the Postgres-backed tests in CI so they are not silently skipped, and record one set of numbers.

**Source:** Known gap 5 (Windows retention purge) in `docs/features/2026-11-30-agent-loop-and-ui.md`; `SUMMARY.md` status section; `evals.md`.

- [ ] `FileCaseStore.purge_created_before` removes a Case folder whose lock file is open on Windows, or closes the lock first; the 3 failing tests pass on Windows
- [ ] CI runs the Postgres suite against a Postgres service, so the 55 skipped tests run there
- [ ] `pytest -q` on Windows and in CI reports the same pass, fail and skip counts, with no errors
- [ ] `SUMMARY.md` and the feature doc state the same numbers, with the date they were measured
- [ ] The purge still never breaks a remaining Case's hash chain (existing purge check stays green)
