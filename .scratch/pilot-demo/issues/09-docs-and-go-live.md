# 09: Docs and go-live

**What to build:** The team can run, operate and roll back the live demo, and the gated URL is live. Cloud steps are outward-facing and each needs a person's confirmation, so this ticket is for a human. Spec: Further Notes; hardening plan prompts 07 and 08 for the runbook shape.

**Blocked by:** 05, 07, 08

**Status:** ready-for-human

- [x] README covers local run, settings, caps, data handling, the password gate and a rollback/stop-spending runbook
- [x] `CLAUDE.md` no longer points to a plan file that does not exist
- [x] The local launch configuration starts the offline server on macOS
- [ ] Neon project created in Singapore and migrations applied
- [ ] Vercel project created from GitHub, with production settings (password, database URL, salt, API key, caps) and no API key on previews
- [ ] An Anthropic Console spend limit is set
- [ ] Production smoke test: sign-in works, a synthetic Case reaches Ready for review, an officer decision is recorded with its timeline, API docs return 404
