---
name: Datasheet
source: https://impeccable.style/gallery/view/42b03de07823599c/
colors:
  paper: "#ffffff"
  paper-2: "#f4f4f1"
  band: "#e6e6e1"
  ink: "#121212"
  ink-2: "#3d3d3a"
  ink-3: "#6a6a64"
  rule: "#121212"
  hair: "#c9c9c2"
  signal-red: "#c8102e"
  signal-red-ink: "#a50d25"
  signal-red-wash: "#fbe9ec"
  pass-green: "#1d7a46"
typography:
  display:
    fontFamily: "Archivo, Helvetica Neue, Arial, sans-serif"
    fontSize: "clamp(38px, 4.6vw, 66px)"
    fontWeight: 800
    lineHeight: 0.95
    letterSpacing: "-0.025em"
    fontVariation: "'wdth' 80"
  headline:
    fontFamily: "Archivo, Helvetica Neue, Arial, sans-serif"
    fontSize: "clamp(30px, 3.6vw, 46px)"
    fontWeight: 800
    lineHeight: 1
    letterSpacing: "-0.02em"
    fontVariation: "'wdth' 84"
  title:
    fontFamily: "Archivo, Helvetica Neue, Arial, sans-serif"
    fontSize: "19px"
    fontWeight: 700
    lineHeight: 1.2
  body:
    fontFamily: "Archivo, Helvetica Neue, Arial, sans-serif"
    fontSize: "16px"
    fontWeight: 400
    lineHeight: 1.55
    fontVariation: "'wdth' 100"
  lede:
    fontFamily: "Archivo, Helvetica Neue, Arial, sans-serif"
    fontSize: "18px"
    fontWeight: 400
    lineHeight: 1.5
  label:
    fontFamily: "Archivo, Helvetica Neue, Arial, sans-serif"
    fontSize: "12.5px"
    fontWeight: 700
    letterSpacing: "0.04em"
    fontVariation: "'wdth' 88"
  mono:
    fontFamily: "JetBrains Mono, ui-monospace, SFMono-Regular, Menlo, monospace"
    fontSize: "0.875em"
    fontWeight: 400
rounded:
  none: "0px"
spacing:
  gutter: "clamp(20px, 3.2vw, 40px)"
  container: "1240px"
  section-y: "clamp(56px, 7vw, 96px)"
components:
  button-primary:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.paper}"
    typography: "600 15px/1 Archivo"
    rounded: "{rounded.none}"
    padding: "13px 18px"
  button-primary-hover:
    backgroundColor: "{colors.signal-red}"
    textColor: "{colors.paper}"
  button-ghost:
    backgroundColor: "transparent"
    textColor: "{colors.ink}"
    rounded: "{rounded.none}"
    padding: "13px 18px"
  button-ghost-hover:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.paper}"
  header-band:
    backgroundColor: "{colors.signal-red}"
    textColor: "{colors.paper}"
    height: "54px"
  table-header:
    backgroundColor: "{colors.band}"
    textColor: "{colors.ink}"
    typography: "{typography.label}"
    padding: "8px 12px"
  stamp:
    textColor: "{colors.signal-red}"
    typography: "700 11px/1 Archivo, letter-spacing .14em"
    padding: "5px 7px 4px"
---

# Design System: Datasheet

## Overview
**Creative North Star: "The Component Datasheet."** The interface reads like a printed engineering spec sheet for a hardware part: numbered sections, part numbers, pinout diagrams, ruled tables, page footers. Precise, flat, and confident. Warm off-white paper, near-black ink, one signal red. No gradients, no rounded corners, no shadows, no glassmorphism. Authority comes from rules, grids and typographic contrast, not from decoration.

## Colors
### Primary
> **2026-12-02:** the accent is now a light green, to sit beside the Higala platform: Accent `#3ccf8e` (fills, focus rings, buttons with dark text `#0c2a1e`), Accent Ink `#11764f` (links and text), Accent Wash `#e8f8f1`, and a header band from `#11764f` to `#1e8f62`. Signal Red below is kept only for errors and for missing, incomplete and declined states. Tokens: `--accent*` in `static/ruri.css`.

- **Signal Red** (#c8102e): the one accent. Used for the sticky header band, section numbers (`01`, `02`), `<em>` emphasis in headlines, stamps, icons in action bars, link hover, focus rings and text selection. Never used for large body surfaces besides the header band.
- **Signal Red Ink** (#a50d25): pressed or darker red text on light grounds.
- **Signal Red Wash** (#fbe9ec): faint tint for highlighted rows and callouts.

### Neutral
- **Paper** (#ffffff): main background, figure frames, code fields.
- **Paper 2** (#f4f4f1): action bars, copy buttons, scrollbar track. A warm, very light gray.
- **Band** (#e6e6e1): table header fill.
- **Ink** (#121212): primary text, heavy 1.5px rules, primary buttons, bullet squares.
- **Ink 2** (#3d3d3a): body copy and table cells.
- **Ink 3** (#6a6a64): metadata, captions, footers, prompts.
- **Hairline** (#c9c9c2): 1px dividers between rows and cells.

### Status
- **Pass Green** (#1d7a46): success states only (for example a "Copied" button).

### Named Rules
- **One accent.** Red is the only color. Everything else is ink on paper.
- **Two rule weights.** 1.5px ink for structural borders (section tops, tables, frames, buttons). 1px hairline for interior dividers.

## Typography
Archivo (variable, `wdth` 62–125, `wght` 300–900) for everything. JetBrains Mono (400/500/700) for code, numbers, part numbers in diagrams and page numbers. Load from Google Fonts: `family=Archivo:wdth,wght@62..125,300..900&family=JetBrains+Mono:wght@400;500;700`.

The variable width axis carries hierarchy: big headings are **condensed** (`wdth` 72–84), the logo wordmark is **extended** (`wdth` 118, letter-spacing .06em), and body copy stays normal (`wdth` 100).

### Hierarchy
- **Display** (800, clamp(38px, 4.6vw, 66px), 0.95): hero H1, condensed, tight tracking, `text-wrap: balance`.
- **Part number** (800, clamp(34px, 4.4vw, 54px), 0.9, `wdth` 72): right-aligned in the document head.
- **Headline** (800, clamp(30px, 3.6vw, 46px), 1): section headings, prefixed by a red section number.
- **Title** (700, 17–19px, 1.2): sub-sections, also with a red number.
- **Lede** (400, 18px, 1.5): section intro, max 62ch, ink-2 with ink bold.
- **Body** (400, 15–16px, 1.45–1.55): ink-2.
- **Label** (700, 12.5px, uppercase, .04em, `wdth` 88): table headers.
- **Meta** (400–500, 11.5–13px): captions, doc meta, page footers in ink-3.
- Tables use `font-variant-numeric: tabular-nums`; numeric cells right-aligned.

## Elevation
Completely flat. No `box-shadow` anywhere. Depth comes from tonal layering (paper → paper-2 → band) and borders.

## Layout
- Container max 1240px, fluid gutter `clamp(20px, 3.2vw, 40px)`.
- Sections: vertical padding `clamp(56px, 7vw, 96px)` top, `clamp(40px, 5vw, 64px)` bottom.
- Asymmetric grids: hero `5fr / 7fr`, pinout `6fr / 5fr`. Three-column lower bands. Gaps use `clamp()`.
- Each section ends with a **page footer**: 1.5px top rule, small ink-3 text left, mono page number right, like a printed page.
- Sticky red header band, 54px tall.

## Shapes
Square corners everywhere (radius 0). Bullets are 7px solid ink squares; sub-list bullets are 6×1.5px dashes. Scrollbar thumbs are square too.

## Components
- **Buttons**: square, 1.5px ink border, 600 15px, 13×18px padding. Primary is solid ink and turns red on hover. Ghost is transparent and fills ink on hover. On the red band, buttons are white with red text and turn ink on hover. Transitions are 150ms on color only.
- **Install / code field**: 1.5px ink frame, mono 12.5px code, muted prompt glyph, attached copy button with left border. The copy button turns green with "Copied".
- **Action bar**: paper-2 strip of links divided by hairlines, red icons, white background on hover.
- **Stamp**: red outlined uppercase tag (700 11px, .14em tracking), like an inked rubber stamp ("PRELIMINARY", "REV B").
- **Tables (`.ds`)**: 1.5px ink rules at top and bottom, band-filled uppercase header, hairline row dividers, left-aligned caption above in bold.
- **Figures**: 1.5px ink frame on white, centered 13px caption below. Schematic SVGs use mono text with condensed bold Archivo labels.
- **Focus**: 2px signal-red outline, 3px offset (white on the red band).

## Do's and Don'ts
- **Do** number sections (`01`, `02`) in red and treat pages like datasheet pages.
- **Do** use condensed heavy Archivo for headlines and mono for anything numeric or technical.
- **Do** use rules and tonal fills for structure.
- **Don't** add rounded corners, shadows, gradients, or a second accent color.
- **Don't** use red for body text or large fills except the header band.
- **Don't** center long text; captions are the only centered text.

## Project adaptations: RuriBot (Talino Fintech Foundry)
RuriBot is a Talino Fintech Foundry prototype for rural-bank loan officers, built to sit beside Higala Digital Lending. **This section overrides the datasheet rules above for this project.** Where they differ (Archivo, the red header, fluid display type, status inks as stamps), what is written here is what the app does. The look is Higala's: calm, white, teal for actions, amber and red only for things to check.

- **Tokens.** Colours, radii and shadows are CSS variables, never bare hex outside `:root`. The base is `ruri-bot/prototype/static/ruri.css` (paper, ink, status inks, the amber and red edge colours, the on-dark tints). `static/higala-base.css` loads after it and sets Higala's teal accent: `--h-teal` `#00a8a0`, `--h-teal-700` `#00847e` (actions), `--h-teal-800` `#00615d` (text on wash, hover), `--h-teal-100` and `--h-teal-050` (washes), the neutrals `--ink`, `--ink-2`, `--ink-3`, `--hair`, `--band`, and the focus ring. Both screens load it. `officer.html` may add layout rules but no new colours; a missing colour is added once to `ruri.css`'s `:root`.
- **Shape and depth.** Cards use `--r-lg` (16px) and a hairline border with the soft `--shadow`; controls and tiles use `--r` and `--r-sm` (8px); buttons, tabs and pills are fully round. The dialog uses `--shadow-lg`. No gradients on the officer screen; it is a work tool.
- **Type.** Headings use Poppins (600, 700) and body text Hanken Grotesk, both self-hosted as `woff2` in `static/fonts/`, with system stacks as the fallback. Ids and hashes use the system monospace stack.
- **Buttons.** One system: the default pill is the main action; `.alt` is the quiet outlined pill; `.small` is the compact size. They are defined once in `ruri.css` (the officer variants under `body.officer`, so the Borrower view keeps its own look). No inline button styles.
- **Two screens, one band.** Both screens carry the same ink header band. The simulated Borrower view adds a "Borrower view (simulated)" stamp in it, so the two are never confused on a projector.
- **Status inks.** Case and document status are tinted pills in three inks: Pass Green (`present`, `ready_for_review`, `approved`), Status Amber (`problem`, `flagged`, `more_info_requested`) and Red Ink (`missing`, `incomplete`, `declined`). A label that is not a status (for example "synthetic sample", "needs officer") is a plain neutral pill, never an amber one.
- **Officer decision words.** A recorded decision is shown as **Approved**, **Declined**, **More info requested**, or **Pending** (`GLOSSARY.md`), never as the raw value with underscores. The choice itself is worded as verbs: Approve, Decline, Request more info. The words come from one map, `ACT` in `officer.html`.
- **In-page dialog and notice.** `ruri.js` `ask()` replaces every native `confirm()`, and `notice()` is the one status line for "New activity on this Case" and "A newer Loan file arrived". Neither screen uses `alert()` or `confirm()`.
- **Replay badges.** The Agent loop's "Replay of the recorded Case timeline" labels each step by who produced it: code, a recorded reading, a Claude reading, or a person. It is a replay of the record, never shown as live thinking.
- **Section numbers** appear only on the Loan file sections (01 to 07), where they match the order of the exported Markdown Loan file.
- **Weak connections first.** No external scripts, stylesheets or fonts (the app's CSP allows only `'self'`); fonts are served from `static/fonts/`.
- **Operate scale.** The screens are tools, so sizes are fixed (body 16px, notes 14px, small buttons 13.5px); only each page's H1 is fluid. Both screens work from 1280×720 down to 360px without sideways scrolling.
- **Light only.** Pages declare `color-scheme: light`; there is no dark theme.
