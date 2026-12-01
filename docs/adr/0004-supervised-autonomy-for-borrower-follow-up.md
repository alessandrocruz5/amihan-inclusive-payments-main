---
status: proposed
---
# The agent may send borrower follow-up messages on its own, under supervision; every other write still waits for an officer

Today every message the agent writes for a borrower is shown in the Borrower view and nothing reaches a real borrower; once a real channel exists (SMS, then Messenger), the human-gate guardrail and Hard rule 3 would make a loan officer confirm each one. Gap-list messages and reminders are the highest-volume, lowest-risk thing the agent produces, and each officer confirmation is a delay before the borrower knows what to bring. So we propose one action at "supervised autonomy" (level 3): the agent sends a borrower's gap-list message, and reminders for the same open checklist items, without a per-message confirmation, within limits enforced in code, while officers supervise by exception, by sample and with an off switch. Every other write (attaching a document, changing the checklist, drafting or queuing the loan packet) still waits for an officer, and approve, decline and scoring still have no tool at all (Hard rules 2 and 7).

## What may run on its own, and the limits

The action is **send a borrower follow-up**: the gap-list message after a Visit, or a reminder for checklist items still open. It runs only when code confirms all of:

- the text comes from an approved template in `solution.py` for the borrower's language, every item in it cites a checklist clause, and the decision-word scan finds nothing (Hard rule 5; the same guard `_guard` applies today);
- the Case is open, has no officer decision and no open officer request, and the borrower has not asked to stop;
- at most one message per Case per day and three reminders per Visit, only between 08:00 and 19:00 Philippine time;
- nothing on the Case is waiting for an officer: no Flag, no reply marked for an officer, no "not covered" answer, no document read as unreadable or instruction-like (Hard rule 4).

If any check fails, the message is queued for an officer exactly as it is today. The model can write none of these checks and cannot mark a message as sent (Hard rule 7); sending goes through one governed tool (`queue_borrower_sms` in the planned MCP server), which applies the checks itself.

## How it is supervised

- **Off switch.** One setting per bank, per branch, or per Case puts the action back to "officer confirms each message". The default for a new bank is off.
- **Logged and visible.** Each message sent this way is a `borrower_message` event on the Case timeline with actor `agent`, the template and clauses used, and the setting that allowed it (Hard rule 8). The 7am officer digest lists every message sent since the last one.
- **Sampled.** Officers review a set share of sent messages each day (10% to start) and mark each correct or not. One message marked wrong turns the action off for that bank until a person turns it back on.
- **Earned, not assumed.** The action is turned on for a pilot bank only after it passes must-pass eval cases for it (right items, right language, no uncited statement, no message when a Flag is open, limits respected) and a pilot period in "officer confirms" mode with no message the officer had to change.

## Considered Options

- **Keep every message behind officer confirmation (stay at level 2).** Safest, and the right choice until the conditions below are met, but it puts an officer in the path of the most routine step and slows the borrower's single visit, which is the pilot's main goal.
- **Supervised autonomy for record changes too (auto-attach documents, update the checklist).** Rejected for now: a wrong attachment changes what the officer reviews, which is closer to the decision than a message is. Revisit with pilot data and a separate ADR.
- **Let the model decide when to message.** Rejected: ADR 0001 keeps the next step in code, not in the model.

## Consequences

- This changes the human-gate guardrail and Hard rule 3 in `CLAUDE.md` for this one action. Both need a line naming the exception, and the guardrail stays as it is for every other write.
- It needs a real borrower channel, so it cannot be turned on before the pilot bank's compliance team clears real borrower data (Hard rule 10) and the bank agrees to automated customer messages. The bank's compliance team should confirm the message limits and quiet hours against its own customer-contact rules.
- Pilot reporting adds: messages sent automatically, share sampled, share marked wrong, times the off switch was used, and time from Visit to message.
- Nothing is built until this ADR is accepted.
