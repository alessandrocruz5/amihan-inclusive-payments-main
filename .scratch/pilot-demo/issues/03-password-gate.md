# 03: Password gate

**What to build:** The demo is reachable only after signing in with a shared password (ADR 0002). A Loan officer or judge opens the link, types the password on a small sign-in page, and stays signed in for a working day. Spec: Implementation Decisions (Access, Gate mechanism).

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] The shared password is an environment secret; the sign-in page exchanges it for a signed, HTTP-only, same-site session cookie valid for one working day
- [x] Every route except the sign-in page and a minimal health check returns 401 (API) or redirects to sign-in (pages) without a valid session
- [x] A wrong password is refused with a clear message and does not reveal whether the secret is set
- [x] Rotating the secret invalidates existing sessions
- [x] The page returns the user to sign-in when a request comes back 401
- [x] Locally, with no password configured, the app behaves as today; on Vercel a missing password fails closed
- [x] Tested through the HTTP API (seam 1)
