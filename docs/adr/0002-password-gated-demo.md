---
status: superseded by 0003-officer-accounts
---
# The live demo is password-gated, not public

The hardening plan (decision D2) put the app on a public URL with no login, bounded only by usage caps. We gate it behind a shared password instead, because whether borrower data may be sent to a cloud model is still unapproved by compliance (PROBLEM.md open question 5), and a public upload page invites real farmers' IDs. The gate is checked by the app itself (secret in an environment variable, exchanged for a signed session cookie), so judges need no Vercel account and it works on the Hobby plan; caps and the synthetic-data notice stay as a second line of defence.

## Considered Options

- Public, caps only (plan D2): rejected, exposes real PII before compliance sign-off.
- Vercel Deployment Protection: rejected, viewers need Vercel accounts and protecting production may need Pro.
- Local demo and recorded video only: rejected, the cohort needs a link to try.

## Consequences

Revisit when compliance clears cloud processing of borrower data or a pilot bank needs per-user accounts; at that point replace the shared password with real authentication rather than removing it.
