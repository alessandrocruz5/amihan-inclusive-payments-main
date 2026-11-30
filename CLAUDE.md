# CLAUDE.md — RuriBot: Loan File Assembly Agent (Idea A)

## Project Context
RuriBot is an agentic pre-underwriting assistant built to improve **Higala Digital Lending** for rural banks, MFIs, and credit cooperatives in the Philippines. It takes incoming borrower applications and uploaded documents, verifies completeness and cross-document consistency, follows up with borrowers for missing items in their language, and assembles a cited loan file for a human loan officer to review.

Reference architecture and 6-day build plan: `docs/plans/2026-11-26-mvp-hardening/loan_file_assembly_agent_idea_a_project_documentation_6_day_dev_prompts.md`. Current spec and tickets: `.scratch/pilot-demo/`.

---

## Core Guardrails (Non-Negotiable)
1. **The agent prepares; a person decides.**
   - Never build a tool, prompt, or endpoint that approves, declines, scores for underwriting, or moves money.
   - Cash-flow summaries must be presented strictly as factual evidence notes for the officer, never as a credit score or recommendation (to avoid overlapping with Higala's underwriting engine).
2. **Every claim requires a citation.**
   - Every statement, flag, or checklist requirement in a generated loan file or borrower message must explicitly cite a customer record ID, document field, or policy rule/clause.
   - If no policy rule or record covers an observation, state that explicitly and flag it for human review. Never hallucinate or infer missing facts.
3. **Separate exact lookups from semantic search.**
   - Use **exact deterministic queries** (SQL/JSON/API lookups by ID) for customer profiles, deposit histories, and past loans.
   - Use **semantic/keyword search** only for unstructured policy manuals, lending checklists, BSP circulars, and past case precedents.
4. **Synthetic data only.**
   - Use strictly fictional borrower profiles, mock bank records, and synthetic documents.
   - Never commit, log, or send real PII or real borrower documents to any external model or public URL.
5. **Full audit trail on every case.**
   - Every lookup, document extraction, cross-check, borrower message, file draft, and officer decision must be appended to the case timeline with timestamps and tool inputs/outputs.

---

## System Architecture (Base Solution Layers)
Preserve existing RuriBot demo functionality while organizing new code cleanly into these layers:

- **Input Layer:** Borrower application payload, uploaded document images/PDFs, and borrower chat replies (supporting English, Tagalog, Cebuano, Ilocano, Hiligaynon, and Taglish).
- **Lookup Layer (`lookup`):**
  - Exact queries for borrower record, deposits, and past loans.
  - Policy retrieval for product-specific document checklists and lending rules.
- **Process Layer (`process`):**
  - Single-document extraction (document type, legibility, full name, address, dates, expiry, amounts).
  - Cross-document verification (name/address/amount consistency across all uploaded files and core bank records).
  - Plausibility & tamper checks (flagging mismatched fonts, altered dates/amounts, expired IDs, or unrelated files).
  - Completeness check against the retrieved product checklist.
- **Solution Layer (`solution`):**
  - Borrower gap-list message generator (localized, polite, clear instructions so the borrower brings everything in one visit).
  - Structured Loan File assembler (applicant overview, document verification table, cash-flow evidence note, risk/anomaly flags, and cited policy rules).
- **Case Engine & Officer UI (`case_engine` / `ui`):**
  - Immutable case timeline / audit log.
  - Borrower chat/upload screen and Loan Officer queue (`Approve`, `Decline`, `Request More Info`).

---

## Coding & Testing Conventions
- **Backward Compatibility:** Keep RuriBot's existing 6-document demo mode working at all times as a regression baseline.
- **Structured Outputs:** Ensure all agent tool calls and layer outputs conform to strict typed schemas (JSON/Pydantic/TypeScript interfaces) so citations and flags are machine-verifiable.
- **Evaluation Target (Definition of Done):**
  - Run against at least 20 synthetic borrower test cases covering clean files, missing documents, expired IDs, cross-document name/amount mismatches, and altered documents.
  - At least 18/20 loan files assembled accurately, 100% of altered documents flagged, 0 unsupported claims, and complete audit logs saved per case.
  - Track processing time and missing-item resolution metrics per case for pilot reporting.

---

## Agent skills

### Issue tracker

Issues and specs live as local markdown files under `.scratch/<feature-slug>/`. See `docs/agents/issue-tracker.md`.

### Triage labels

Default vocabulary: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`, recorded as a `Status:` line in each issue file. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.
