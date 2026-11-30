# 07: Cost per Case and retention

**What to build:** Pilot reporting gains live-read cost per Case, and synthetic Case data does not grow without bound. Spec: user stories 49 and 53.

**Blocked by:** 02

**Status:** ready-for-agent

- [ ] Each live read records its token usage and estimated cost on the Case timeline
- [ ] Case metrics and the CSV export include cost per Case (zero for sidecar-only Cases)
- [ ] Cases older than 30 days, with their events, are purged opportunistically; the purge itself does not break any remaining Case's chain verification
- [ ] Tested via the metrics endpoints and the store contract
