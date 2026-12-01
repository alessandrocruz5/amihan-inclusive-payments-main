"""Hard rule 9: account numbers and ID numbers never appear in full in prompts or logs.

mask_numbers() keeps only the last 4 digits of every run of 9 or more digits, where single spaces
or dashes may sit between digits: "1234-5678-9012-3456" -> "XXXX-XXXX-XXXX-3456". That covers
PhilSys card numbers (16), UMID/CRN and PSN (12), TIN (9-12), SSS (10), bank accounts (10-16) and
mobile numbers (11). Left alone: dates (8 digits), peso amounts (commas and dots break the run)
and the record IDs used as citations (CIF-10001, APP-2026-0014: their digit runs are short).

Applied where outside text comes in, before it is logged, stored or sent to a model:
  - a borrower's chat reply and chat application (case_engine), and
  - the text fields a reader returns for a document (process.coerce).
The Case timeline refuses a borrower's text that still holds an unmasked number (case_engine._guard).
A document image itself is sent to the reader as it is: masking happens on what comes back.
"""
from __future__ import annotations

import re

MIN_DIGITS = 9
KEEP = 4
_RUN = re.compile(r"(?<![\d])\d(?:[ -]?\d){%d,}(?![\d])" % (MIN_DIGITS - 1))


def _mask(m: re.Match) -> str:
    run = m.group(0)
    total = sum(c.isdigit() for c in run)
    out, seen = [], 0
    for c in run:
        if c.isdigit():
            seen += 1
            out.append(c if seen > total - KEEP else "X")
        else:
            out.append(c)
    return "".join(out)


def mask_numbers(text: str) -> str:
    return _RUN.sub(_mask, text) if text else text


def has_unmasked_number(text: str) -> bool:
    return bool(text) and _RUN.search(text) is not None
