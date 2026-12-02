"""The reminder run (ADR 0004, proposed): plain code, no model. For every open Case it

  1. tries again any follow-up held only because it was outside sending hours, and
  2. queues a reminder for checklist items still open (the latest gap list's template text), but
     only for Cases on the officer's chaser list: no decision yet, something outstanding, and a
     borrower silent for at least remind_after_silent_days (autonomy.yaml). Officers see exactly
     who will be chased, and a borrower who wrote yesterday is left alone,

and each message is then sent or held by autonomy.decide(), exactly like a gap list. Meant for a
scheduler (the planned 2pm chaser); safe to run more than once a day: a reminder is queued at most
once per Case per day, and the limits in autonomy.yaml still apply.

    python chaser.py
"""
from __future__ import annotations

import logging

log = logging.getLogger("chaser")



def run(eng) -> dict:
    released = reminded = 0
    for cid in eng.store.list_case_ids():
        try:
            if eng.release_due(cid):
                released += 1
        except Exception as e:  # one bad Case never stops the run
            log.warning("chaser: %s not released (%s)", cid, type(e).__name__)
    silent = [row["case_id"] for row in eng.chaser_list(eng.clock())]  # the officer's list, same threshold
    for cid in silent:
        try:
            if eng.queue_reminder(cid):
                reminded += 1
        except Exception as e:
            log.warning("chaser: %s skipped (%s)", cid, type(e).__name__)
    return {"released": released, "reminders_queued": reminded, "silent_cases": len(silent)}


if __name__ == "__main__":
    import _venv
    _venv.ensure()  # re-runs under .venv when started with another Python
    from case_engine import CaseEngine
    print(run(CaseEngine()))
