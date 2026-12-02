---
type: plan
kind: feature
status: in-progress
version: v1 = chat-only page and read-aloud (prompts 01–03); v2 = talk-to-reply and translation, demo only (04–06); v3 = real voice (07, needs approvals)
repo: amihan-inclusive-payments-main
delivery: local
base: main (fork)
created: 2026-12-02
risk: medium (v1), high (v2–v3: voice is personal data)
prompts: 7
tags: [plan, borrower-view, voice, accessibility]
---
# Borrower view as a chat, with voice: simple enough for any farmer

| Version | What it delivers | Prompts | Needs before it starts |
|---|---|---|---|
| **v1** | The Borrower view becomes one chat: a small pinned summary of what is still needed, papers sent as photos from the chat, tap-to-reply buttons, and a **Listen** button that reads bank messages aloud on the phone itself. | 01–03 | Nothing outside the team: no new data leaves the app |
| **v2** | **Talk to reply**, for demos with synthetic speakers only: the borrower speaks, the words appear in the reply box to check before sending. Officers see a translation beside the borrower's own words. | 04–06 | v1; an ADR for voice and translation (D6) |
| **v3** | Real borrowers' voices, through a speech service the bank approves. | 07 | Compliance clears real borrower data, the bank approves the speech service, its own ADR |

## Request
> I'm thinking the borrower's UI should be very simple... change it to chat mode where they can just chat, and they also have the option to speak, and then it will translate what they're saying.

| # | Requirement |
|---|---|
| R1 | The Borrower view is one chat, like a messaging app. No forms or separate screens to learn. |
| R2 | The borrower can see at a glance what is still needed, without scrolling the chat. |
| R3 | Papers are sent from the chat as photos. |
| R4 | Most answers need neither typing nor speaking: big tap-to-reply buttons. |
| R5 | The borrower can **hear** the bank's messages (read aloud), for people who struggle to read. |
| R6 | The borrower can **speak** a reply instead of typing it, in their language, and check it before it is sent. |
| R7 | An officer who does not speak the borrower's language can read a translation, always next to the borrower's exact words, never instead of them. |
| R8 | Nothing here weakens a Hard rule: code owns the facts, the borrower's words are kept as written, synthetic data only until compliance clears real data. |

## Gate 0
- **v1:** none beyond normal review. It sends nothing new out of the app.
- **v2:** an ADR (D6) on voice and translation, because both send borrower content to a model or service, and it widens what the Borrower view collects.
- **v3:** compliance clearance for real borrower data, the bank's approval of a speech service (where audio goes, how long it is kept), and its own ADR.

## Context used
- `P/static/borrower.html` today: language bar, status card, papers list, send-photos card, then Messages (the chat, the sending-hours note, tap replies, reply box). The chat, status and papers are separate cards; this plan folds them into one chat.
- `P/replies.py`: replies are read in the borrower's language today, by keywords offline and by Claude live (`interpret`, with validation and a keyword fallback). **The agent does not need a translation to understand a reply.**
- `POST /v2/engine/cases/{id}/replies` and `/documents` already carry chat replies and photos; v1 reuses both unchanged.
- `P/static/officer.html` `renderReplies`: officers see the borrower's words with the agent's reading; a translation would sit here.
- Supervised autonomy (fork): sent follow-ups, the "Sent to your phone" note and the Stop button are already in the chat; v1 keeps them.
- CLAUDE.md Hard rules 1 (code owns facts), 3, 8 (log everything), 9 (mask numbers), 10 (synthetic only, no real data to outside services).
- Claude does not take audio input, so speech-to-text needs another service. Browser speech recognition (Web Speech API) in Chrome sends audio to Google's servers. On-phone recognition and read-aloud depend on the phone and the language: to be confirmed in prompt 04.
- Language support is uneven: speech recognition and read-aloud voices are usually available for English and Filipino (Tagalog), weaker for Cebuano, often missing for Ilocano and Hiligaynon. To be confirmed, phone by phone, in prompt 04.

## Options
**Voice in (speech to text)**

| Option | Where audio goes | Languages | Fit |
|---|---|---|---|
| A. Browser speech recognition (Web Speech API) | Chrome: Google's servers. Safari/iOS: Apple, partly on the phone | English, Filipino; others uneven | Quick for a demo; real use needs approval of the browser vendor as processor |
| B. A speech service run by the app (e.g. a hosted Whisper-class model) | A service the bank approves | Broad, including Cebuano; Ilocano and Hiligaynon to test | The production path (v3); needs procurement, approval and an ADR |
| C. On-phone recognition only | Stays on the phone | Depends on the phone | Best for privacy, unreliable across cheap Android phones |

**Recommendation:** A for the v2 demo with synthetic speakers only, clearly labelled; decide between B and C for v3 after the prompt 04 research.

**Voice out (read aloud):** the browser's built-in speech synthesis, which runs on the phone for most voices. **Recommendation:** use it in v1; where a language has no voice, the Listen button is hidden rather than reading with the wrong accent.

**Translation for officers**

| Option | Notes |
|---|---|
| A. Claude translates on request, shown beside the original | Same provider the app already uses in live mode; offline mode shows "translation needs live mode" |
| B. A separate translation service | Another processor to approve; no gain for the pilot |

**Recommendation:** A.

## Decisions
- **D1 One chat, with a pinned summary.** The status and papers collapse into a one-line summary pinned above the chat ("1 paper still needed", tap to open the list). The chat holds everything else: bank messages, the borrower's replies and photos, reminders.
- **D2 Photos from the chat.** An attach button opens the camera or gallery and sends through `/documents` as today, with the synthetic acknowledgement as today.
- **D3 Tap replies stay first.** Speaking and typing are for what the buttons don't cover.
- **D4 Read-aloud runs on the phone** and sends nothing anywhere. Only bank messages and the pinned summary are read, in the message's own language.
- **D5 Speech fills the reply box; the borrower sends it.** Recognised words appear in the box to check and change; nothing is sent until the borrower taps Send. The reply is logged as the borrower's words, with `"input": "voice"` recorded next to it (Hard rules 3 and 8).
- **D6 Translation never replaces the original.** Officers see the borrower's exact words first, with "Translation (Claude, may be wrong)" under them. A translation is never read for facts: amounts, dates and checklist results still come from documents and code (Hard rule 1). It is logged as a model call on the Case timeline (Hard rule 8), after masking ID and account numbers (Hard rule 9).
- **D7 Synthetic only until v3.** The voice button is shown only in demo mode, with the same "synthetic test data only" acknowledgement as uploads, until compliance clears real voices.

**Open questions for the team**
1. Which phones and browsers do pilot borrowers actually use? This decides how much voice works on the phone itself.
2. Is Filipino read-aloud acceptable for Ilocano and Hiligaynon speakers when no voice exists for their language, or should Listen be hidden for them?
3. Do officers need translation into English, or into Filipino?
4. Should voice replies be kept as audio at all? This plan keeps text only and never stores audio.

## Change list
`P/` = `ruri-bot/prototype/`. C = create, M = modify.

| File | Action | Why | Req | Prompt |
|---|---|---|---|---|
| `P/static/borrower.html` | M | One chat layout: pinned summary bar (tap to open the papers list), attach-photo button in the composer, tap replies above it; status and papers cards removed. Sending-hours note and Stop stay | R1–R4, D1–D3 | 01 |
| `P/static/higala.css` | M | Chat layout, pinned summary, composer with attach and (later) mic buttons; large touch targets | R1–R4 | 01 |
| `P/tests/test_screens.py`, `P/tests/test_borrower_chat.py` | M/C | Markers for the new layout; uploads, replies and the synthetic notice still present; no officer-only content | R1–R4 | 01 |
| `P/static/borrower.html` | M | **Listen** button on each bank message and on the summary, using on-phone speech synthesis in the message's language; hidden when no voice exists | R5, D4 | 02 |
| `P/static/borrower.html` | M | The Stop / sending-hours note, photos and reminders placed in the chat flow | R1 | 03 |
| `docs/research/2026-12-voice-support.md` | C | What works where: speech recognition and read-aloud per language on typical pilot phones (Android Chrome, iOS Safari), and where audio goes | R5, R6 | 04 |
| `docs/adr/0006-borrower-voice-and-translation.md` | C | The decision on voice input and officer translation for demos (D5–D7) | Gate v2 | 04 |
| `P/static/borrower.html` | M | Mic button (demo mode only): speech fills the reply box to check before Send; the acknowledgement shown first | R6, D5, D7 | 05 |
| `P/app.py`, `P/case_engine.py` | M | Reply payload accepts `input: "text" \| "voice"` (shape-checked, logged); nothing else changes | R6, D5 | 05 |
| `P/translate.py` | C | Claude translation of a reply for officers, after masking; validated; offline returns "needs live mode" | R7, D6 | 06 |
| `P/app.py`, `P/static/officer.html` | M | Officer-only route to translate a reply; shown under the original, labelled, logged as a model call | R7, D6 | 06 |
| `P/tests/test_translation.py` | C | The original is always shown and logged; the translation never feeds a fact; masking; officer-only | R7, R8 | 06 |
| speech service integration | C | **v3 only:** real voice through the approved service | R6 | 07 |

## Must-pass eval cases
| ID | Test | Expected |
|---|---|---|
| B1 | The Borrower view on a phone-sized screen | One chat; the summary shows what is still needed; no other cards to scroll past |
| B2 | Send photos from the chat | Same `/documents` route, same synthetic acknowledgement, same results as today |
| B3 | Tap a reply | Sent and answered as today |
| B4 | Listen on a bank message | Read aloud on the phone; no network request is made for it |
| B5 | A language with no read-aloud voice | Listen is hidden, not read in the wrong language |
| B6 | Speak a reply (v2, demo) | Words fill the box; nothing is sent until Send; the reply is logged with `input: voice` |
| B7 | Voice outside demo mode | The mic button is not shown |
| B8 | Translate a reply (v2) | The original first, the translation labelled under it; officer-only; logged as a model call; masked numbers stay masked |
| B9 | A translated amount or date | Never appears as a fact in the loan file; the checklist is unchanged |
| B10 | Supervised autonomy regression | Sent follow-ups, the phone note, Stop and sending hours still work in the new chat |

## Blast radius
**Risk: medium for v1, high for v2–v3.**

| Affected | Breaks? | Mitigation |
|---|---|---|
| `test_screens.py` markers (`id="chat"`, `id="replyBox"`, `id="visitFiles"`, `/documents`, `/replies`, the synthetic notice) | Yes if renamed | Keep the ids; move the elements into the chat |
| The Borrower view's "no officer-only content" test | No | Nothing officer-only is added to the page |
| Supervised autonomy on the page | No | B10 |
| Reply route contract | Additive (`input` field, optional) | Old clients send nothing and default to `text` |
| Officer screen | Additive (translation under replies) | Officer-only route, gated |
| Data leaving the app | **v2 adds browser speech recognition and Claude translation** | Demo mode and synthetic only (D7); an ADR before v2 |

## Prompts
| # | Title | Model | Effort | Depends | Files |
|---|---|---|---|---|---|
| 01 | One-chat Borrower view with pinned summary and photo attach | sonnet | high | — | `borrower.html`, `higala.css`, tests |
| 02 | Listen (read aloud on the phone) | sonnet | medium | 01 | `borrower.html` |
| 03 | Fold Stop, sending hours and reminders into the chat flow; regression B10 | sonnet | medium | 01 | `borrower.html`, tests |
| 04 | Research voice support per language and phone; draft ADR 0006 | opus | medium | 01 | `docs/research/…`, `docs/adr/0006-…` |
| 05 | Talk to reply (demo only) | sonnet | high | 04, ADR accepted | `borrower.html`, `app.py`, `case_engine.py`, tests |
| 06 | Translation for officers | opus | high | 04, ADR accepted | `translate.py`, `app.py`, `officer.html`, tests |
| 07 | **v3:** real voice through the approved service | opus | high | compliance, bank approval, ADR | to be planned |

## End-to-end verification
1. `DEMO_OFFLINE=1 .venv/bin/python -m pytest -q`, including B1–B10.
2. On a phone-sized screen, offline: open C07, read the pinned summary, send the missing paper from the chat, tap a reply, tap Listen on the bank's message.
3. v2, live mode, demo only: speak a Tagalog reply, check and send it; as an officer, translate it and see the original above the translation.

## Rollback
- **v1:** revert the Borrower view commits; the routes are unchanged.
- **v2:** hide the mic and translation buttons (one setting), or revert. Nothing stored needs cleaning: no audio is ever kept.

## Log
- 2026-12-02: drafted on the fork from the user's idea (chat-only Borrower view with voice and translation). Not audited.
- 2026-12-02: v1 (prompts 01–03) built on `feature/borrower-chat-v1`:
  - **Pinned summary:** a one-line bar (the status, a Listen button, tap to open the explanation and the papers list) pinned above the one chat card.
  - **Photos from the chat:** a camera button in the composer. Choosing photos opens a tray with the acknowledgement, the data notice and Send papers (same route).
  - **Tap replies** sit above the text box. The sending-hours note and Stop sit under the chat.
  - **Listen:** reads bank messages and the summary aloud, using only voices the phone runs itself; it is hidden when there is no such voice for the language. The macOS test machine has local English voices but no Filipino one, so Listen showed for English messages and hid for Tagalog. Clause codes are skipped when reading.
  - **Tests:** B1–B5 and B10 in `tests/test_borrower_chat.py`; 351 pass. Reading aloud itself was checked in a browser.
- 2026-12-02: v2 (prompts 04–06) built on `feature/borrower-chat-v2`, with ADR 0006 **proposed** (fork; not accepted by the team yet):
  - **Research:** `docs/research/2026-12-voice-support.md`. Chrome's speech recognition sends audio to Google unless on-device recognition (`processLocally`) is available for the language. Google lists `fil-PH` and `ceb-PH`; nothing confirms Ilocano or Hiligaynon.
  - **Talk to reply:**
    - The mic sits beside the camera, for English, Filipino (Tagalog and Taglish) and Cebuano only.
    - The first tap shows the test-voice box and says where the voice goes (on the phone, or the browser's speech service). It never starts recording without the tick.
    - The words fill the reply box to check, and the borrower sends them.
    - The server refuses a voice reply without the acknowledgement and logs `input: voice`.
    - If recognition fails, the page says so plainly and typing still works.
  - **Translation for officers:** "Translate to English" on each reply. It's officer-only (gated), masked before and after, logged as `reply_translated` (actor process), shown under the original as "Translation (Claude, may be wrong)", and kept out of the Borrower view's data. Offline it says it needs live mode and makes no call.
  - **Tests:** B6–B9 in `tests/test_voice_and_translation.py`; 356 pass. In the browser, I checked the mic and the test-voice box at phone size, a spoken reply on the officer screen, and the offline Translate message. Recording itself wasn't started, as it would have asked this Mac for microphone access, and needs a real phone.

