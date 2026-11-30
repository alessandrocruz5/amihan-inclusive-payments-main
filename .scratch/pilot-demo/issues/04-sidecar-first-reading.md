# 04: Sidecar-first reading

**What to build:** Documents whose bytes match a synthetic sample are always read from their pre-recorded Reader output, even when an API key is present. Only other uploads are read live by Claude. The 20-Case score never depends on the model. Spec: Implementation Decisions (Reading).

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] With an API key set, opening any of the 20 synthetic Cases makes no model call and produces the same Loan files as offline mode
- [ ] An upload whose bytes do not match a sample is read live when a key is set, and reported unreadable offline (as today)
- [ ] The Case timeline records which Reader (sidecar or live) read each document
- [ ] Tested through the HTTP API with the live reader stubbed so no real API call is made
