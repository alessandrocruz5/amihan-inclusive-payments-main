# 02: Neon Case store

**What to build:** When a database URL is configured, Cases and their hash-chained Case timelines persist in Postgres (Neon), so a Case opened yesterday is still there today and survives restarts and multiple server instances. A repeatable migration creates the schema. Spec: Implementation Decisions (Case store, Schema).

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] A migration runner applies ordered SQL migrations once each and records them; it creates `cases`, `case_events` (unique on case + seq) and `schema_migrations`
- [ ] The Postgres store is selected whenever a database URL is set (always on Vercel); the file store remains the local default
- [ ] Appends run in one transaction that locks the Case's chain head, so two concurrent appends to one Case cannot both succeed
- [ ] The Case store contract suite passes against Postgres (skipped unless a test database URL is set)
- [ ] Every check script and the 20-Case run pass against the Postgres store
- [ ] No document bytes are stored
