# 01: Case store behind a store interface (prefactor)

**What to build:** The Case engine reads and writes every Case timeline through a store interface instead of touching files directly. The existing per-case file store becomes the first implementation. Nothing a Loan officer or check script sees changes. A shared Case store contract suite (test seam 2 in the spec) is introduced and runs against the file store. Spec: `.scratch/pilot-demo/spec.md` (Implementation Decisions: Case store; Testing Decisions: Seam 2).

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] The store interface covers: create a Case, append an event given the expected previous hash, read all events for a Case in order, read the chain head, list Cases
- [ ] The Case engine depends only on the interface; the file store is selected by default
- [ ] Contract suite passes on the file store: append and read back in order, chain head advances, verification detects a tampered or missing event, an append with a stale previous hash is refused
- [ ] All existing check scripts and the pytest suite pass unchanged
