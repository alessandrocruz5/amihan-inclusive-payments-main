# 05: Officer queue synced to Google Sheets

Status: ready-for-agent
Created: 2026-11-30
Blocked by: 03

**What to build:** The loan officer queue currently exists only in the app and in a hand-maintained sheet. Add a one-way sync that writes each open Case's queue row (case ID, document status, cited flags, timestamps, open-flag count) to a Google Sheet with a dropdown for the officer's decision. The sheet never writes back. Officer decisions are still recorded only through the officer-decision endpoint, which checks the loan-file version, so a spreadsheet edit can never change a Case.

**Source:** Known gap "Pending: automatic Sheets refresh" in the feature doc (options: an Apps Script trigger or a service account); `sheets_export.py` for the existing process-only export; CLAUDE.md guardrail 1 (the agent prepares; a person decides).

- [ ] The queue sheet holds case-level evidence only: no decision, score or recommendation column is written by the sync (guardrail 1)
- [ ] The sync runs on a schedule or on demand, and records each run on the Case timeline
- [ ] Applicant names stay out of the shared sheet unless the sheet is access-restricted to officers; the choice is recorded in the README
- [ ] Editing the decision column in the sheet changes nothing in the app; the officer records the decision in the app
- [ ] Checks: `check_sheets.py` proves the sync output matches the queue data for the synthetic Cases; no cell starts with `=`, `+`, `-` or `@` unescaped
