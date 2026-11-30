# 09: Docs and go-live

**What to build:** The team can run, operate and roll back the live demo, and the gated URL is live. Cloud steps are outward-facing and each needs a person's confirmation, so this ticket is for a human. Spec: Further Notes; hardening plan prompts 07 and 08 for the runbook shape.

**Blocked by:** 05, 07, 08

**Status:** ready-for-human

- [x] README covers local run, settings, caps, data handling, the password gate and a rollback/stop-spending runbook
- [x] `CLAUDE.md` no longer points to a plan file that does not exist
- [x] The local launch configuration starts the offline server on macOS
- [x] Neon project created in Singapore and migrations applied
- [x] Vercel project created from GitHub, with production settings (password, database URL, salt, API key, caps) and no API key on previews
- [ ] An Anthropic Console spend limit is set
- [x] Production smoke test: sign-in works, a synthetic Case reaches Ready for review, an officer decision is recorded with its timeline, API docs return 404

## Comments

2026-11-30: Live at https://ruribot.vercel.app (Vercel ruribot, sin1; Neon ruri-bot, aws-ap-southeast-1, branches production + preview, migrations 0001-0002 applied). Smoke test passed in offline mode: C10 opened, sample return visit reached the expected `flagged` status, officer view and an Approved decision with the Higala confirmation were recorded, Case timeline verified (72 events, no problems), `/docs` 404 when signed in.
Open: production runs offline because live Claude calls returned 400 (likely Anthropic billing); ANTHROPIC_API_KEY removed from Production. Anthropic spend limit not yet set. Requests are slow (~1.4 s per Case timeline event against Neon; opening a Case ~55 s, a return visit ~2 min). A failed live call is counted against the caps but leaves no event on the Case timeline.
