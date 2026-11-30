# 06: Live-read caps and synthetic acknowledgement

**What to build:** Live document reads are bounded so a leaked password cannot run up an unbounded bill, and every upload carries an explicit "synthetic test documents only" acknowledgement. Spec: Implementation Decisions (Caps) and user stories 3 to 8.

**Blocked by:** 02, 04, 05

**Status:** resolved

- [x] Live reads (not sidecar reads) are counted in a Neon `usage` table under an advisory lock in the same transaction as the reservation
- [x] A global rolling-24-hour cap and a per-client rolling-hour cap (both configurable) return 429 with a clear message when exceeded
- [x] Client identity is a salted hash of the platform-supplied IP; no raw IP is stored
- [x] Every upload route requires the synthetic acknowledgement and refuses without it
- [x] On Vercel in live mode, a missing database, missing salt or database failure returns 503 (fail closed)
- [x] Both screens show the data notice (documents go to Anthropic's Claude API; this app does not store them), the acknowledgement checkbox, and readable 413/429/503 errors
- [x] Cap tests run against a real Postgres (skipped without a test database URL)
