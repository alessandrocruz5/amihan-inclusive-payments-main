# Voice support for the Borrower view (chat plan, prompt 04)

What works where, for read-aloud (voice out) and talk-to-reply (voice in), in the languages
borrowers use. December 2026. Desk research plus one check on the team's macOS test machine; it
still needs checking on the phones pilot borrowers actually use (open question 1 in the plan).

## Read-aloud (speech synthesis): built in v1

- Browsers expose the phone's own voices through `speechSynthesis`. A voice marked `localService`
  runs on the device; v1 uses only those, so nothing is sent anywhere to be spoken.
- **macOS test machine (Chrome engine, Dec 2026):** 180 voices, local ones in about 50 languages,
  English included, **no Filipino, Cebuano, Ilocano or Hiligaynon**. Listen showed on English
  messages and hid on Tagalog ones, as designed.
- **Android phones:** voices come from the installed text-to-speech engine (usually Google's).
  Whether a Filipino voice is installed, and whether it counts as local, varies by phone and
  engine. To check on pilot phones.

## Talk-to-reply (speech recognition): v2

- **Chrome's Web Speech API sends audio to a web service** (Google's) for recognition by default,
  so it needs the network and sends the borrower's voice out of the app
  ([MDN](https://developer.mozilla.org/en-US/docs/Web/API/Web_Speech_API/Using_the_Web_Speech_API)).
- **On-device recognition is arriving:** `processLocally: true` asks for recognition on the
  device, with per-language packs (about 60 MB each on desktop) installed through
  `SpeechRecognition.install()`, and `SpeechRecognition.available()` to check a language first
  ([MDN](https://developer.mozilla.org/docs/Web/API/SpeechRecognition/processLocally),
  [Chrome intent to ship](https://groups.google.com/a/chromium.org/g/blink-dev/c/VNOok2dbmHM)).
  It's experimental: it was switched off on ChromeOS in 2025, and support differs by browser
  ([Chrome AI dev preview](https://groups.google.com/a/chromium.org/g/chrome-ai-dev-preview-discuss/c/Rlyc2uAsFCY),
  [caniuse](https://caniuse.com/mdn-api_speechrecognition_processlocally)). Google has said it
  plans to phase out cloud recognition over time
  ([W3C](https://lists.w3.org/Archives/Public/public-webapps-github/2025Apr/0450.html)).
- **Languages:** Google's speech service lists Filipino (`fil-PH`) and Cebuano (`ceb-PH`)
  ([Google Cloud](https://cloud.google.com/speech-to-text/v2/docs/speech-to-text-supported-languages)),
  and Chrome has historically matched that list, but no current source confirms which languages
  Chrome's Web Speech API accepts. Ilocano and Hiligaynon were not found. The app checks each language at
  run time and hides the mic when it isn't available.
- **Claude doesn't take audio**, so a production path (v3) needs a speech service the bank
  approves, or on-device recognition once it's reliable on pilot phones.

## What v2 does with this

1. Mic only after the borrower ticks "these are synthetic test voices only" (Hard rule 10), and
   the server refuses a voice reply without that acknowledgement.
2. On-device recognition when the browser reports it available for the language; otherwise the
   browser's default, with a plain note that the voice goes to the browser's speech service.
3. Languages: English (`en-PH`), Filipino for Tagalog and Taglish (`fil-PH`), Cebuano (`ceb-PH`);
   the mic is hidden for Ilocano and Hiligaynon, and whenever the browser says a language is not
   supported.
4. Recognised words fill the reply box; nothing is sent until the borrower taps Send.

## Still to check on real phones

- Which pilot phones have a local Filipino voice for read-aloud.
- Whether `fil-PH` and `ceb-PH` recognition work there, and with what accuracy for farmers'
  speech (accents, code-switching, noise outdoors).
- Data cost on prepaid mobile data for cloud recognition, against a 60 MB on-device pack.
