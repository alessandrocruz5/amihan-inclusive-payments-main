---
status: proposed
---
# Borrowers may speak a reply, and officers may read a translation, in demos with synthetic data only

The Borrower view is now one chat with read-aloud on the phone (chat plan v1). Many borrowers find typing hard, and some officers don't speak the borrower's language. We propose two demo-only additions. **Talk to reply:** the browser's speech recognition writes the borrower's words into the reply box, and they check and send them. **Translation for officers:** Claude translates a reply for an officer, shown under the borrower's exact words. Both send borrower content outside the app: audio to the browser's speech service, text to Claude. So until compliance clears real borrower data (Hard rule 10), both run only on synthetic data and the acknowledgement is enforced in code.

## Rules

- **The borrower sends, not the recogniser.** Recognised words only fill the box; nothing is sent until the borrower taps Send. The reply is logged as the borrower's words, with `input: voice` beside it (Hard rules 3 and 8).
- **The server refuses a voice reply without the synthetic acknowledgement.** The page asks for it once, before the first recording.
- **On-device first.** The page asks for on-device recognition where the browser offers it for the language (`processLocally`). Otherwise it says plainly that the voice goes to the browser's speech service. No audio is stored by the app, ever.
- **Languages:** English, Filipino (for Tagalog and Taglish) and Cebuano, each only where the browser accepts it. The mic is hidden for Ilocano and Hiligaynon, and wherever a language is refused.
- **Translation never replaces the original.** The officer sees the borrower's exact words first, then "Translation (Claude, may be wrong)". Rules for the translation:
  - **Never a fact source.** It is not read for any fact: amounts, dates and checklist results still come from documents and code (Hard rule 1).
  - **Officer-only:** it is asked for by a signed-in officer, never shown to the borrower.
  - **Masked before sending:** ID and account numbers are masked before the text goes to Claude (Hard rule 9).
  - **Logged:** it goes on the Case timeline as a translation, with its model call (Hard rule 8).
  - **No live model, no translation:** offline it says so and makes no call.

## Considered options

- **A speech service run by the app** (e.g. a hosted Whisper-class model): the production path. It's deferred to v3, after the bank approves a processor.
- **Translating every reply automatically:** rejected. It would cost a model call per reply and put translations where officers didn't ask for them.
- **Keeping audio for audit:** rejected. Audio is more sensitive than text, and the borrower's checked words are the record.

## Consequences

- Real borrower voices need compliance clearance, the bank's approval of a speech service, and a new ADR (v3).
- The reply payload gains an optional `input` field. The officer screen gains a Translate button and an officer-only route.
