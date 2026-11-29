# Loan File Assembly Agent (Idea A / RuriBot Upgrade)
**Project Documentation & 6-Day Development Prompt Guide**

---

## 1. Executive Summary & Goal

### Problem Statement
Rural banks, microfinance institutions (MFIs), and credit cooperatives using **Higala Digital Lending** already benefit from digital applications, e-KYC, underwriting rules, and InstaPay repayments. However, pre-approval file preparation remains manual: loan officers chase missing documents, inspect blurry photos, cross-check names and dates across records, and write credit memos by hand. This causes borrower return trips, slow turnaround times, and high operational cost per loan.

### Selected Solution: Idea A (Extending RuriBot)
We are building an **Agentic Loan File Assembly App** that sits directly ahead of Higala's underwriting engine, extending the existing **RuriBot** prototype (`alessandrocruz5/amihan-inclusive-payments`). 

* **What RuriBot already covers:** Reading individual agri-loan documents (type, legibility, name, dates, expiry) and generating a clause-cited gap list from a policy file.
* **What this 6-day sprint adds:**
  1. **Lookup Layer:** Exact database lookups for borrower records, deposit history, and past loans alongside policy rule retrieval.
  2. **Upgraded Process Layer:** Cross-document consistency checks (names, addresses, dates, amounts) and tamper/alteration flags.
  3. **Borrower Follow-Up Loop:** Generating missing-item requests in the borrower's local language (e.g., Tagalog, Cebuano, Taglish) so issues are resolved in a single follow-up.
  4. **Solution Layer (Full Loan File):** Assembling a structured, cited loan packet (borrower summary, cash-flow evidence note, risk/discrepancy flags, and cited policy rules).
  5. **Case Engine & Officer Console:** A human-in-the-loop review screen and full immutable audit trail logging every lookup, tool call, draft, and officer decision.

---

## 2. System Architecture & Guardrails

The application implements Sandro's **Lookup $\rightarrow$ Process $\rightarrow$ Solution** base architecture with strict boundaries around Higala Digital Lending:

```text
[Borrower Input / Docs]
         │
         ▼
┌────────────────────────────────────────────────────────┐
│ 1. LOOKUP LAYER (Deterministic + Policy Retrieval)     │
│ • Exact SQL/JSON queries: Customer, Deposits, Loans    │
│ • Policy Search: Lending checklist & eligibility rules │
└────────┬───────────────────────────────────────────────┘
         │
         ▼
┌────────────────────────────────────────────────────────┐
│ 2. PROCESS LAYER (Extraction & Verification)           │
│ • Document OCR/Vision extraction (ID, clearance, etc.) │
│ • Cross-document consistency & tamper/alteration flags │
│ • Completeness check against product policy            │
└────────┬───────────────────────────────────────────────┘
         │
         ▼
┌────────────────────────────────────────────────────────┐
│ 3. SOLUTION LAYER (Packet & Communication Prep)        │
│ • Missing-item borrower message (in borrower language) │
│ • Complete Loan File (Summary, Cash-flow note, Flags,  │
│   and explicit Rule/Record Citations)                  │
└────────┬───────────────────────────────────────────────┘
         │
         ▼
┌────────────────────────────────────────────────────────┐
│ 4. HUMAN-IN-THE-LOOP & CASE ENGINE (System of Record)  │
│ • Loan Officer reviews packet & decides:               │
│   [Approve] | [Decline] | [Request More Info]          │
│ • Every action & tool call logged to Case Timeline     │
└────────────────────────────────────────────────────────┘
```

### Non-Negotiable Guardrails (`CLAUDE.md` Rules)
1. **Agents prepare; people decide:** No agent tool or prompt may approve a loan, decline a borrower, compute an underwriting credit score, or trigger money movement.
2. **Evidence, not underwriting:** Any cash-flow note must summarize observed deposit/receipt evidence with citations—never act as a competing credit score against Higala's underwriting rules.
3. **Every claim requires a citation:** Every statement in the assembled loan file must cite a specific customer record ID, document field, or policy clause. Unverified or uncovered items must be explicitly flagged.
4. **Deterministic data vs. policy search:** Use exact queries for structured customer, deposit, and loan records. Use semantic/text search only for unstructured policy manuals and circulars.
5. **Synthetic data only:** All development, testing, and live demos must use strictly fictional borrower profiles and mock documents. No real PII may enter the repository or external LLM APIs.
6. **Full auditability:** Every tool invocation, extracted field, flag, message, and human decision must append an immutable entry to the case timeline.

---

## 3. Data Models & Synthetic Test Suite

### Core Entities
* **`BorrowerRecord`**: `borrower_id`, `full_name`, `birth_date`, `address`, `preferred_language` (`tl`, `ceb`, `en`, `taglish`), `membership_date`, `existing_loans[]`, `deposit_summary`.
* **`LendingPolicyRule`**: `clause_id` (e.g., `AGRI-POL-04.2`), `product_type`, `requirement_name`, `validation_rule`, `remediation_hint`.
* **`SubmittedDocument`**: `doc_id`, `doc_type` (`gov_id`, `barangay_clearance`, `farm_receipts`, `loan_application`), `extracted_fields`, `legibility_score`, `tamper_indicators[]`.
* **`LoanCaseFile`**: `case_id`, `borrower_id`, `status` (`incomplete`, `ready_for_review`, `approved`, `declined`, `more_info_requested`), `missing_items[]`, `discrepancy_flags[]`, `cash_flow_note`, `cited_rules[]`, `audit_timeline[]`.

### 20-Case Synthetic Evaluation Matrix
Build 20 fictional borrower cases covering realistic edge cases:
* **6 Clean Complete Cases:** All documents valid, names/addresses match records, eligible under policy.
* **5 Missing Document Cases:** Missing application form, missing barangay clearance, or missing proof of farm/business activity.
* **4 Cross-Document Mismatch Cases:** Name spelling discrepancy, address mismatch between ID and barangay clearance, or mismatched loan amount.
* **3 Expired / Unreadable / Unrelated Cases:** Expired government ID, blurry photo failing legibility threshold, or unrelated photo uploaded.
* **2 Suspected Alteration / Plausibility Cases:** Edited date font on clearance, or declared income wildly inconsistent with deposit/receipt records.

---

## 4. Definition of Done & Pilot Metrics

### Sprint Definition of Done (Day 6)
* All **20 fictional borrowers** run end-to-end through Lookup $\rightarrow$ Process $\rightarrow$ Solution $\rightarrow$ Officer Decision.
* **Accuracy target:** At least **18 of 20** loan files assembled with accurate gap lists and valid rule citations.
* **Safety target:** **100%** of altered/tampered or mismatched documents are flagged, and **0** hallucinated facts appear without record/rule citations.
* **Audit target:** Every case displays a complete, timestamped timeline from initial intake to officer sign-off.

### Metrics Tracked for Demo & Economic Case
* **Assembly accuracy rate** ($X / 20$ cases passing ground-truth assertions).
* **Flag recall** (percentage of seeded mismatches/alterations caught).
* **Estimated officer time saved per file** (comparing baseline manual review vs. pre-assembled packet review).
* **Estimated borrower branch visits saved** (cases resolved in a single consolidated follow-up).

---

## 5. Day-by-Day AI Development Prompts

Copy and paste each day's prompt into your AI coding assistant (e.g., Claude Code, Cursor) inside the `amihan-inclusive-payments` repository.

---

### Day 1: Repo Guardrails, Policy File & 20 Synthetic Borrowers

```markdown
You are helping build the Loan File Assembly Agent (Idea A) on top of our existing RuriBot prototype in this repository.

First, inspect the existing codebase structure, policy files, and sample documents.

Then complete these three Day 1 tasks:
1. Create or update `CLAUDE.md` at the repo root with these mandatory project rules:
   - The agent prepares loan files; a human loan officer makes every approve/decline decision. Never build any tool or logic that approves, declines, scores creditworthiness, or moves money.
   - Every claim in a generated loan file must explicitly cite a customer record ID, document field, or policy clause ID. If data is missing or uncovered by policy, flag it explicitly.
   - Use exact deterministic queries for borrower records, deposits, and past loans; use text/semantic lookup only for policy rules.
   - Use fictional/synthetic data only. Never commit real customer PII.
   - Log every tool call, flag, generated message, and human decision to a persistent case timeline.

2. Structure a clean, versioned lending policy file (`data/policy/agri_micro_lending_policy.json` or `.yaml`) with explicit `clause_id` keys covering required documents, ID validity/expiry rules, name/address consistency requirements, and repeat-borrower eligibility rules.

3. Generate a deterministic synthetic dataset of 20 fictional borrowers (`data/synthetic/borrowers.json`, `deposits_and_loans.json`, and structured mock document extractions/files) along with `data/synthetic/expected_outcomes.json` defining the exact ground-truth missing items, cross-document flags, alteration flags, and applicable `clause_id`s for each of the 20 cases:
   - 6 clean/complete cases
   - 5 missing-document cases
   - 4 cross-document mismatch cases (name, address, or amount discrepancies)
   - 3 expired, unreadable, or unrelated file cases
   - 2 suspected alteration / plausibility discrepancy cases

Keep existing RuriBot demo functionality intact while organizing the new data cleanly.
```

---

### Day 2: Deterministic Lookup Layer & Policy Retrieval

```markdown
Implement the **Lookup Layer** for the Loan File Assembly Agent following `CLAUDE.md`.

Build clean, typed tools/functions (and expose them to the agent orchestrator):
1. `lookup_borrower_profile(borrower_id)`: Exact lookup returning borrower identity, address, preferred language, and membership status.
2. `lookup_financial_history(borrower_id)`: Exact lookup returning deposit account summary, recent inflows/outflows, and past/active loan repayment history.
3. `retrieve_policy_clauses(product_type, query_topics)`: Retrieves matching policy rules and required document checklists with their exact `clause_id` citations from our policy file.
4. `log_case_event(case_id, actor, step, details)`: Appends structured, timestamped events to the case engine audit log whenever any lookup tool runs.

Write an automated test script (`tests/test_lookup_layer.py` or `.ts`) that verifies all lookup tools and audit logging across 5 sample borrowers from `data/synthetic/borrowers.json`, ensuring exact record retrieval and zero hallucinated fields.
```

---

### Day 3: Upgraded Process Layer (Cross-Checks & Alteration Detection)

```markdown
Upgrade RuriBot's document analysis into the full **Process Layer** in accordance with `CLAUDE.md`.

Build and integrate these verification capabilities:
1. **Document Extraction & Quality Check**: Extract document type, full name, address, issue/expiry dates, amounts, and legibility status from submitted documents (supporting both real vision/OCR extraction on uploaded images and structured mock documents in our synthetic test suite).
2. **Cross-Document & Record Consistency Check**: Compare extracted fields across all submitted documents AND against `lookup_borrower_profile` / `lookup_financial_history`. Flag discrepancies in name spelling, address, dates, or declared amounts, citing both sources (e.g., `gov_id.address` vs. `barangay_clearance.address`).
3. **Tamper & Plausibility Check**: Detect signs of possible document alteration (e.g., inconsistent dates/fonts, metadata or visual anomalies in mock inputs) and implausible figures (e.g., declared revenue/receipts contradicting deposit history). Label these strictly as `"Needs Officer Verification"` flags—never as an automatic rejection.
4. **Completeness Check**: Compare verified documents against the retrieved product policy checklist and cite the exact `clause_id` for every missing, expired, or invalid item.

Run a validation script across all 20 cases in `data/synthetic/expected_outcomes.json` and print a clear pass/fail diff report until all 20 cases match expected flags and citations.
```

---

### Day 4: Conversational Follow-Up Loop & Loan File Packet Generator

```markdown
Implement the **Solution Layer** and borrower follow-up workflow on top of the Lookup and Process layers.

Build two core capabilities:
1. **Borrower Missing-Item & Clarification Chat**:
   - When a case has missing documents or resolvable discrepancies, generate a clear, polite follow-up message in the borrower's `preferred_language` (Tagalog, Cebuano, Taglish, or English) listing everything needed in one consolidated checklist so the borrower only makes one follow-up submission.
   - Allow the borrower UI/chat endpoint to accept additional document uploads or clarifications, re-run the Process Layer checks, and update the case status automatically when complete.

2. **Structured Loan File Assembler (`assemble_loan_file(case_id)`)**:
   - Generate a standardized Loan File JSON + Markdown view containing:
     - **Borrower & Application Summary** (with record citations)
     - **Document Verification Matrix** (status of each required document + `clause_id`)
     - **Observed Cash-Flow & Repayment Evidence Note** (factual summary of deposits, receipts, and past loan behavior with exact citations—explicitly framed as evidence for the officer, NOT a credit score)
     - **Discrepancy & Alteration Flags** (all unresolved mismatches or tamper warnings requiring officer attention)
     - **Applicable Policy Citations** (full list of `clause_id`s relied upon)
   - Enforce a strict guard check ensuring the output contains zero approve/decline recommendations.

Test one end-to-end borrower journey from incomplete upload $\rightarrow$ local-language chat follow-up $\rightarrow$ second upload $\rightarrow$ complete cited loan file.
```

---

### Day 5: Loan Officer Review Console & Case Timeline Audit View

```markdown
Build the **Loan Officer Console** and **Case Timeline / Audit Trail UI** so human reviewers can inspect assembled loan files and record final decisions.

Requirements:
1. **Officer Queue View**: List all loan cases with status badges (`Incomplete`, `Ready for Review`, `Flagged`, `Approved`, `Declined`, `More Info Requested`), borrower name, loan product, and flag count.
2. **Loan File Detail View**:
   - Display the assembled Loan File clearly: Borrower Summary, Document Checklist with citations, Cash-Flow Evidence Note, and highlighted Discrepancy/Alteration Flags.
   - Provide an interactive **Officer Decision Panel** where the loan officer must explicitly select `Approve`, `Decline`, or `Request More Info`, enter a required decision note, and confirm.
   - Persist the decision to the Case Engine and lock the decision record.
3. **Audit Timeline Drawer/Tab**:
   - Render the chronological audit log for the selected case showing every Lookup query, Process check, borrower message, document upload, assembled draft, and the final Officer Decision with timestamps and actors.
4. **Borrower Chat / Upload View**:
   - Keep a simple, clean side-by-side or tabbed Borrower View so we can demo both the borrower's local-language interaction and the officer's review screen seamlessly.
```

---

### Day 6: End-to-End Batch Evaluation, Metrics Dashboard & Demo Polish

```markdown
Finalize the application for our Day 6 cohort demo by building an automated evaluation runner and metrics summary.

Complete these tasks:
1. **Batch Evaluation Script (`scripts/run_evaluation.py` or `.ts`)**:
   - Run all 20 synthetic borrowers through the full Lookup $\rightarrow$ Process $\rightarrow$ Solution pipeline.
   - Compare outputs against `data/synthetic/expected_outcomes.json` and verify against our Definition of Done:
     - Assembly accuracy ($\ge 18/20$ exact matches on missing items, flags, and rule citations)
     - Alteration/tamper flag recall ($100\%$)
     - Citation integrity check ($0$ uncited claims; $0$ unauthorized approve/decline decisions)
     - Execution latency and estimated token/API cost per file
2. **Pilot Impact Summary Panel (in UI or CLI report)**:
   - Display batch test accuracy, flag detection rate, average processing time per file, and estimated officer hours & borrower return trips saved compared to manual baseline processing.
3. **Demo Walkthrough Seed**:
   - Pre-load 3 representative cases into the app state ready for live demonstration:
     - Case 1: Clean complete borrower ready for quick officer approval.
     - Case 2: Incomplete borrower who resolves missing items via Tagalog/Taglish chat.
     - Case 3: Flagged borrower with a cross-document mismatch and suspected alteration caught for officer review.
```