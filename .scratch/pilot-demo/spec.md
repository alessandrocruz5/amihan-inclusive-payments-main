Status: ready-for-agent
Created: 2026-11-30

# Spec: RuriBot pilot demo: persistent cases on a gated live URL

> **Decision status.** All decisions (Q1–Q10) and both test seams were confirmed by the user on 2026-11-30. Architecture decisions are recorded in `docs/adr/0001` and `docs/adr/0002`.

## Problem Statement

Rural bank loan officers build every agri loan file by hand: they chase missing documents, read each photo, check that names, dates and amounts agree, and write a memo for committee. Each small loan costs more staff time than it earns, and thin-file farmers make repeated trips. RuriBot already prepares a cited Loan file and a gap list from a farmer's documents, and runs a Case across Visits with a Case timeline, but only on a developer's laptop. Cases vanish when the process restarts on a serverless host, there is no link the cohort, judges or a pilot bank can open, and nothing stops a stranger from pushing real borrower data to a cloud model before compliance has cleared it. The demo also mixes the Borrower view and the Loan officer's queue on one page, so the story "the agent prepares, a person decides" is hard to see.

## Solution

A password-gated live URL where a Loan officer opens a synthetic Case, watches the Agent loop look up records, read documents, cross-check them and ask the borrower for gaps in their language, then reviews a fully cited Loan file and records an Officer decision. Every Case and its Case timeline survive restarts because they live in a managed Postgres database (Neon). The Borrower view is a separate, clearly labelled simulated screen. The 20 synthetic Cases run from pre-recorded Reader outputs so the 18/20 score is reproducible and free; only freshly uploaded synthetic documents are read live by Claude, within daily caps.

## User Stories

### Access and safety
1. As a cohort judge, I want to open one link and type a shared password, so that I can try the demo without creating any account.
2. As the team, I want the demo closed to anyone without the password, so that strangers cannot upload real borrower documents to a cloud model before compliance has approved it.
3. As a Loan officer, I want a visible notice that this is a synthetic-data demo and that uploaded documents are sent to Anthropic's Claude API, so that I never upload a real borrower's papers.
4. As a Loan officer, I want to confirm "synthetic test documents only" before any upload, so that the rule is acknowledged on every live read.
5. As the team, I want a global daily cap and a per-client hourly cap on live document reads, so that a leaked password cannot run up an unbounded bill.
6. As the team, I want the app to refuse live reads when it cannot count usage, so that caps never silently stop working.
7. As the team, I want preview deployments to run with no API key, so that per-pull-request URLs can never spend money.
8. As the team, I want a spend limit in the Anthropic Console, so that a bug in the app's caps still has a hard backstop.
9. As a Loan officer, I want the session to stay signed in for a working day, so that I don't retype the password between Cases.
10. As the team, I want to rotate the password by changing one setting, so that a leaked password can be revoked without a code change.

### Cases and Visits
11. As a Loan officer, I want to see a queue of Cases with their Case status (Open, Incomplete, Flagged, Ready for review), so that I know which files need me.
12. As a Loan officer, I want to open one of the 20 synthetic Cases, so that I can demo clean files, missing documents, expired IDs, mismatches and altered documents.
13. As a Loan officer, I want a Case I opened yesterday to still be there today, so that a return Visit continues the same file.
14. As a Loan officer, I want the borrower's return Visit to replace earlier uploads for the same Checklist item, so that the Loan file always reflects the newest evidence.
15. As a Loan officer, I want to know when a Case has reached Ready for review in one return Visit, so that I can show the "one more trip" promise was kept.
16. As a Loan officer, I want to upload my own synthetic documents to a Case, so that I can show the Reader working on a fresh photo.
17. As a Loan officer, I want an upload over the size limit to be refused with a clear message, so that I know to split or shrink files.

### Agent loop
18. As a Loan officer, I want to see the plan the agent made for each Visit and whether it followed it, so that I can trust nothing ran unplanned.
19. As a Loan officer, I want the agent to look up the borrower's record, deposits and past loans by exact ID, so that facts come from the bank's records, not from guesses.
20. As a Loan officer, I want the agent to retrieve the lending policy clauses that apply to this product, so that every requirement is traceable to a rule.
21. As a Loan officer, I want every document read for type, legibility, name, address, dates and amounts, so that I stop reading each photo by hand.
22. As a Loan officer, I want names, addresses and amounts cross-checked across documents and records, so that mismatches surface before committee.
23. As a Loan officer, I want possibly altered documents flagged with the reason, so that tampering never slips through.
24. As a Loan officer, I want expired IDs and stale certificates flagged against the policy's age limits, so that I don't accept out-of-date evidence.
25. As a Loan officer, I want unrelated or unreadable files listed separately, so that they don't count toward the checklist.
26. As a Loan officer, I want the agent to hand the Case to me only when nothing is left for the borrower or the agent to resolve, so that I review complete files.

### Borrower view (simulated)
27. As a demo presenter, I want a separate Borrower view labelled "simulated", so that the audience sees the borrower's side without a real borrower channel.
28. As a borrower (simulated), I want one message listing everything I still need to bring, so that I make only one more trip.
29. As a borrower (simulated), I want that message in Tagalog, Cebuano, Taglish or English, so that I understand it.
30. As a Loan officer, I want Ilocano and Hiligaynon requests to fall back to Tagalog and be marked for review, so that I know a person should check the translation.
31. As a borrower (simulated), I want to reply in chat with a question or say I don't have a document, so that the file reflects my answer.
32. As a Loan officer, I want the borrower's reply interpreted, linked to the Checklist item it concerns, and re-checked against the file, so that replies don't get lost.
33. As a borrower (simulated), I want every item in my message to cite the policy clause, so that I know it is a real requirement.
34. As the team, I want borrower messages never to contain decision wording or officer-only clauses, so that the borrower is never told they were approved or declined.

### Loan file
35. As a Loan officer, I want an applicant summary, a document verification table, a Cash-flow note, Flags and the policy clauses relied on, so that I can review without rebuilding the file.
36. As a Loan officer, I want every statement in the Loan file to cite a record, document field or policy clause, so that I can check any claim at its source.
37. As a Loan officer, I want anything the agent could not check listed explicitly, so that gaps in evidence are never hidden.
38. As a credit committee member, I want the Cash-flow note presented as cited evidence and never as a score, so that it does not compete with Higala's underwriting rules.
39. As a Loan officer, I want the Loan file to show no decision until I make one, so that the agent never appears to decide.
40. As a Loan officer, I want to search the lending manual from the Case, so that I can check a rule while reviewing.

### Officer decision
41. As a Loan officer, I want to record Approved, Declined or More info requested with my name and a reason, so that the decision is mine and on record.
42. As a Loan officer, I want approving a Case that is not Ready for review to require a reason, so that overrides are deliberate.
43. As a Loan officer, I want More info requested to produce a borrower message for the extra items, so that the borrower knows what to bring.
44. As a Loan officer, I want to be stopped from recording a second conflicting decision without seeing the first, so that two officers don't overwrite each other.

### Case timeline and audit
45. As a compliance reviewer, I want every lookup, extraction, check, message, plan, Loan file draft and officer action on the Case timeline with timestamps, so that I can reconstruct the Case.
46. As a compliance reviewer, I want the Case timeline to be append-only and tamper-evident, so that I can prove nothing was altered after the fact.
47. As a compliance reviewer, I want to verify a Case's timeline integrity on demand, so that I can check it during an examination.
48. As a compliance reviewer, I want each Case to record which policy version and reader prompt version it used, so that results can be traced to the exact rules.
49. As the team, I want synthetic Case data purged after a retention window, so that the demo database doesn't grow without bound.

### Metrics and pilot reporting
50. As the team, I want processing time, Visits needed and missing-item resolution per Case, so that we can report hours and trips saved.
51. As the team, I want a run over all 20 synthetic Cases that reports how many Loan files were assembled correctly, how many altered documents were flagged and whether any statement was uncited, so that we can show the definition of done.
52. As the team, I want metrics exportable as CSV, so that we can build the economic overview.
53. As the team, I want live-read cost per Case recorded when Claude is used, so that we can fill in the optional cost-to-serve table.

### Operations
54. As a developer, I want every pull request checked by an automated test run, so that a broken change can't reach the live URL unnoticed.
55. As a developer, I want each pull request to get its own preview deployment in offline mode, so that reviewers can click through changes.
56. As a developer, I want the original six-document demo to keep passing, so that the regression baseline never breaks.
57. As a developer, I want an instant way to stop all spending, such as removing the key so the app falls back to offline reading, so that a cost incident is one setting away from over.
58. As a developer, I want the database schema applied by a repeatable migration, so that local, CI and production match.

## Implementation Decisions

- **Pilot and segment (confirmed):** roadmap idea A only, agri loans. Saklolo (H) is out of scope.
- **Product surface (confirmed):** the stateful Case engine is the product. The stateless six-document gap-list endpoint stays as the regression baseline and is not what is demoed. Caps, audit and storage are designed around Cases, not the old one-shot check.
- **Officer decision (confirmed):** exactly Approved, Declined, More info requested. No escalate state; committee escalation happens outside the tool.
- **Agent loop (confirmed):** deterministic. Policy and case data choose each next step; the model only reads documents, interprets borrower replies and rewrites borrower messages. Recorded in ADR 0001.
- **Access (confirmed: gated):** password-gated live URL replaces the hardening plan's public-no-login decision (D2). Recorded in ADR 0002. **Superseded 2026-12-02 by ADR 0003:** officers sign in with their own accounts; the simulated Borrower view is open.
- **Gate mechanism:** a shared password checked by the app itself: configured as an environment secret, exchanged on a small sign-in page for a signed, HTTP-only, same-site session cookie valid for one working day. All routes except the sign-in page and a minimal health check require it. Rotating the secret invalidates sessions. Works on Vercel Hobby; moving to a paid pilot means Vercel Pro (Hobby is non-commercial).
- **Case store:** the Case engine's persistence moves behind a store interface with two implementations: the existing per-case file store (local default, used by the check scripts) and a Postgres store on Neon (used whenever a database URL is configured, and always on Vercel). The interface covers: create a case, append an event given the expected previous hash, read all events for a case, read the chain head, list cases. The Postgres store keeps the hash chain: each event row stores sequence number, previous hash and its own hash; appends run in one transaction that locks the case's head, so concurrent appends cannot fork the chain. This supersedes the hardening plan's v1-only `checks` table.
- **Schema:** a `cases` table (case id, sample case, applicant, borrower id, application id, language, reader, message mode, policy hash, prompt hash, created at), an append-only `case_events` table (case id, seq, at, visit, actor, kind, source, payload JSON, citations JSON, prev hash, hash; unique on case id + seq), a `usage` table for cap counting (client hash, document count, at), and a `schema_migrations` table. No document bytes are stored; uploads live only in a temporary directory for the request.
- **Caps (from the hardening plan, re-pointed at Cases):** caps bound every live AI call (document reads, borrower-message rewrites and reply readings), deliberately: each is a billed model call. Sidecar reads, reused extractions, templates and keyword readings make no call and never count. Global daily cap and per-client hourly cap, counted in Neon under an advisory lock in the same transaction as the reservation. Client identity is a salted hash of the platform-supplied IP. Fail closed on Vercel when the database or salt is missing and the mode is live, but only when a live call is about to happen: sample Cases, viewing and an officer's own decision never fail on caps (rewrites and reply readings fall back to the template and keyword reading). Every refused live call on a Case is a `live_call_refused` event on its Case timeline.
- **Reading:** documents whose bytes match a synthetic sample are always read from their recorded sidecar, even when an API key is present. Only other uploads are read live, and only within caps. The 20-case score therefore never depends on the model.
- **Borrower view:** a separate screen labelled "Borrower view (simulated)", reached from the officer's Case, used by a presenter. No SMS, Messenger or real borrower login.
- **Screens:** two pages, the Loan officer's queue and Case review (queue, Case timeline, Loan file, policy search, officer action, metrics) and the simulated Borrower view (message, upload, chat). Styled per a project design system, created before UI work; fix the existing low-contrast text.
- **Hardening already done (prompts 01–02):** strict reader-output coercion, Philippine-time dates, 25 s model timeout with one retry, 4 MB total upload cap on every upload route, no public API docs, security headers on all responses including 500s, JSON 500s without internals, policy and prompt hashes in responses.
- **Deployment:** Vercel (Singapore region) with Neon in the same region; production from `main`, previews per pull request with no API key; CI runs migrations and the test suite against a Postgres service.

## Testing Decisions

- **Good tests** exercise external behaviour only: HTTP status codes, response bodies, the Case timeline as read back through the API, and Loan file content. They never assert on private helpers, file layouts or SQL text.
- **Seam 1 (existing, primary): the HTTP API** through the in-process test client. Covers the gate, uploads and caps, Case lifecycle across Visits, borrower replies, officer decisions, guards against decision wording and uncited statements, and the regression baseline. Prior art: the pytest suite added in hardening 01–02 and the v2 API check script that drives 20 Cases and 7 follow-ups over HTTP.
- **Seam 2 (new, minimal): the Case store contract.** One shared contract suite runs against both the file store and the Postgres store: append and read back in order, chain head advances, verification detects a tampered or missing event, an append with a stale previous hash is refused, concurrent appends to one Case cannot both succeed. Postgres runs skip unless a test database URL is set; CI always sets it. Prior art: the case-engine check script's append-only and verification checks.
- **Definition-of-done run:** the existing check scripts (lookup, process, case engine, planner, policy search, replies, solution, metrics) remain the scoring harness for 18/20 correct, 100% altered documents flagged and 0 uncited statements; they must pass against the Postgres store as well as the file store.
- **Not tested automatically:** live Claude reading quality (manual smoke test on a few synthetic uploads), Vercel platform behaviour (preview smoke test via GET requests).

## Out of Scope

- Saklolo (H) and every other roadmap idea; micro-enterprise and sari-sari loans.
- Any automated approve, decline, score or money movement.
- A real borrower channel (SMS, Messenger, borrower login) and real borrower data.
- Embedding in Higala or a bank's LOS; core-banking APIs (records stay synthetic exports).
- Storing document images or PDFs at rest.
- Native Ilocano and Hiligaynon message templates (they fall back to Tagalog, marked for review).
- Model-chosen tool calls in the Agent loop.
- Roles beyond `officer`, and borrower accounts; a custom domain; offline field capture; resumable uploads.
  (Officer accounts were brought into scope on 2026-12-02: ADR 0003.)

## Further Notes

- Compliance must still confirm that an agent that reads records and prepares files needs no new licence, and whether borrower data may go to a cloud model (PROBLEM.md open question 5). Until then the gate and synthetic-only rule stay.
- Policy clause IDs are placeholders and must not be presented as real bank policy.
- Glossary terms used here are defined in the repository's GLOSSARY.md.
