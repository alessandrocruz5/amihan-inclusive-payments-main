# RuriBot: Loan File Assembly

Prepares agri loan files for rural bank, MFI and coop loan officers before review (roadmap idea A, an improvement to Higala Digital Lending). The agent prepares; a person decides.

## Cases and files

**Case**:
One borrower's loan application as it moves through the agent across one or more visits, from opening until an officer records a decision.
_Avoid_: Check, application, ticket

**Visit**:
One occasion on which the borrower hands in documents for a case; the goal is that a case needs at most one return visit.
_Avoid_: Round, upload, trip

**Loan file**:
The cited package the agent assembles for a case: applicant summary, document verification, cash-flow note, flags and the policy clauses relied on. It never carries a decision.
_Avoid_: Credit memo, report, case packet

**Cash-flow note**:
Factual evidence about the borrower's deposits and past loans, each figure cited, presented for the officer to weigh. Never a score or a recommendation.
_Avoid_: Cash-flow estimate, credit score, affordability score

**Flag**:
Something in a case the officer must look at, such as a mismatch across documents or a possibly altered document, with its source cited.
_Avoid_: Alert, warning, risk score

**Case timeline**:
The append-only record of every lookup, extraction, check, message, plan, file draft and officer action on a case. It is the audit trail.
_Avoid_: Log, history, audit log

## People and decisions

**Loan officer**:
The bank employee who reviews a loan file and records the officer decision.
_Avoid_: User, reviewer, admin

**Borrower view**:
A simulated screen, operated by a presenter or officer, that shows what the borrower would see: the gap message, uploads and chat. No real borrower uses it.
_Avoid_: Borrower app, borrower portal, customer chat

**Officer decision**:
What a loan officer records on a case: Approved, Declined or More info requested. Only a person sets it; escalation to a credit committee happens outside the tool.
_Avoid_: Recommendation, verdict, escalate

**Case status**:
Where the agent has left a case: Open, Incomplete, Flagged or Ready for review. It is never a decision.
_Avoid_: Approval status, outcome

## The agent

**Agent loop**:
The repeated cycle of plan, act, check, then either ask the borrower or hand the case to the officer, until the file is complete. Which step comes next is decided by policy and case data, not by the model.
_Avoid_: Workflow, pipeline

**Reader**:
The part of the agent that reads one document and extracts its fields; the only place the model interprets evidence.
_Avoid_: OCR, extractor, scanner

**Borrower follow-up**:
A message to the borrower about what to bring: the gap list after a visit, or a reminder for items still open. The only thing the agent may send on its own, and only when supervised.
_Avoid_: Notification, SMS blast

**Held message**:
A borrower follow-up waiting for an officer to send or cancel it, with the reasons it was not sent on its own. Holding is the default; nothing is dropped.
_Avoid_: Blocked message, failed message

**Supervised mode**:
The setting under which the agent sends a borrower follow-up without an officer confirming it, if every check passes; officers watch, check a daily sample and can switch it back to manual at any time. Manual is the default.
_Avoid_: Autopilot, auto mode

**Checklist item**:
One requirement from the lending policy that a case must satisfy, such as proof of identity or farm tenure, each with its policy clause.
_Avoid_: Requirement, document type
