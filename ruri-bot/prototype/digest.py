"""What the agent did with borrower follow-ups (ADR 0004, proposed): for the officer screen's
"Agent activity" panel and the 7am officer digest.

Facts only, read from the Case timelines: which follow-ups were sent (and by whom), which were
held and why, which were cancelled, and the day's sample for officers to check. No ranking, no
scores, nothing about the loan itself.

    python digest.py                 # since 00:00 today, Philippine time
    python digest.py 2026-12-01T07:00
"""
from __future__ import annotations

import os
import sys
from datetime import datetime, time
from typing import Optional

import autonomy
from lookup import PH_TZ


def _since(since: Optional[str], now: datetime) -> datetime:
    if since:
        d = datetime.fromisoformat(since)
        return d if d.tzinfo else d.replace(tzinfo=PH_TZ)
    return datetime.combine(now.astimezone(PH_TZ).date(), time(0), PH_TZ)


def activity(eng, since: Optional[str] = None) -> dict:
    now = eng.clock()
    start = _since(since, now)
    rows = []
    for cid in eng.store.list_case_ids():
        try:
            st = eng.get(cid)
        except Exception:
            continue  # an unreadable timeline is reported by verify(), not here
        for m in st.outbox:
            when = datetime.fromisoformat(m["sent_at"] or m["queued_at"])
            if when < start:
                continue
            auto = m["status"] == "sent" and m["sent_by"] == "dispatcher"
            rows.append({"case_id": cid, "applicant": st.applicant, "message_id": m["message_id"], "kind": m["kind"],
                         "visit": m["visit"], "status": m["status"], "sent_by": m["sent_by"], "channel": m["channel"],
                         "queued_at": m["queued_at"], "sent_at": m["sent_at"], "text": m["text"],
                         "reasons": [{"code": r, "text": autonomy.HOLD_REASONS.get(r, "the send failed")} for r in m["reasons"]]
                         if m["status"] == "held" else [],
                         "review": m["review"], "auto": auto,
                         "in_sample": auto and autonomy.in_sample(f"{cid}/{m['message_id']}")})
    rows.sort(key=lambda r: r["sent_at"] or r["queued_at"])
    auto = [r for r in rows if r["auto"]]
    pol = autonomy.policy()
    if auto and sum(r["in_sample"] for r in auto) < pol.sample_min:  # at least min_per_day, the earliest first
        for r in auto:
            if not r["in_sample"]:
                r["in_sample"] = True
                if sum(x["in_sample"] for x in auto) >= pol.sample_min:
                    break
    try:
        log, settings_ok = eng.settings.entries(), True
    except Exception:  # e.g. migration 0004 not run: every follow-up is held (manual) until it is
        log, settings_ok = [], False
    return {
        "since": start.isoformat(timespec="minutes"), "mode": eng.settings.mode_for(None),
        "forced_manual": eng.settings.mode_for(None) == "manual" and os.environ.get("AUTONOMY_DISABLED", "").strip().lower() in ("1", "true", "yes", "on"),
        "settings": log[-20:][::-1], "settings_ok": settings_ok,
        "counts": {"sent_on_its_own": len(auto),
                   "sent_by_an_officer": sum(1 for r in rows if r["status"] == "sent" and not r["auto"]),
                   "held": sum(1 for r in rows if r["status"] == "held"),
                   "cancelled": sum(1 for r in rows if r["status"] == "cancelled"),
                   "in_sample": sum(1 for r in auto if r["in_sample"]),
                   "sample_checked": sum(1 for r in auto if r["in_sample"] and r["review"]),
                   "marked_wrong": sum(1 for r in auto if r["review"] and r["review"]["verdict"] == "wrong")},
        "messages": rows,
    }


def text(a: dict) -> str:
    c = a["counts"]
    out = [f"Borrower follow-ups since {a['since']} (mode: {a['mode']})",
           f"Sent on their own: {c['sent_on_its_own']}. Sent by an officer: {c['sent_by_an_officer']}. "
           f"Held for an officer: {c['held']}. Cancelled: {c['cancelled']}.",
           f"Sample to check: {c['in_sample']} ({c['sample_checked']} checked, {c['marked_wrong']} marked wrong)."]
    for r in a["messages"]:
        line = f"- {r['case_id']} {r['message_id']} {r['kind']}: {r['status']}"
        if r["status"] == "held":
            line += " (" + "; ".join(x["text"] for x in r["reasons"]) + ")"
        if r["in_sample"] and not r["review"]:
            line += " [in today's sample]"
        out.append(line)
    return "\n".join(out)


if __name__ == "__main__":
    import _venv
    _venv.ensure()  # re-runs under .venv when started with another Python
    from case_engine import CaseEngine
    print(text(activity(CaseEngine(), sys.argv[1] if len(sys.argv) > 1 else None)))
