---
status: accepted
---
# The agent loop is deterministic; the model never picks the next step

Policy (`policy.yaml`) and case data decide which lookups, reads, checks and messages each iteration of the agent loop runs; the model only reads documents, interprets borrower replies and rewrites borrower messages. We chose this over letting the model call tools freely because the pilot is judged on reproducible scores (18/20 loan files correct, every altered document flagged, zero uncited statements) and examiners need an audit trail that shows why each step ran. A model-driven loop would make both harder to defend for a gain the pilot does not need.

## Consequences

- Every plan is replayable from the case timeline and testable offline.
- New behaviour (a new check, a new document type) means changing policy or planner code, not a prompt.
- Do not "upgrade" the planner to model-chosen tool calls without revisiting this ADR; the demo should present the loop as agentic because it plans, acts, checks and asks, not because the model drives it.
