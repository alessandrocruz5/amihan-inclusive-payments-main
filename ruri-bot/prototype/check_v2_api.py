"""Smoke-test the /v2 API (and that v1 still works) against a RUNNING server. Standard library
only, so any Python works. Start the server offline first, e.g.:

    $env:DEMO_OFFLINE="1"; .venv\\Scripts\\python -m uvicorn app:app --port 8000
    python check_v2_api.py [base_url] [--officer <username>]

Officer screens need a signed-in officer (ADR 0003): with --officer, the script signs in first,
taking the password from OFFICER_PASSWORD. Expects offline mode (no ANTHROPIC_API_KEY on the server) so results are deterministic and free.
"""
import hashlib
import http.cookiejar
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

from app import _without_document_text  # the server's own rule for what is document data

ARGS = sys.argv[1:]
OFFICER = ARGS[ARGS.index("--officer") + 1] if "--officer" in ARGS else None
POSITIONAL = [a for i, a in enumerate(ARGS) if a != "--officer" and (i == 0 or ARGS[i - 1] != "--officer")]
BASE = (POSITIONAL[0] if POSITIONAL else "http://127.0.0.1:8000").rstrip("/")
OPENER = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
HERE = Path(__file__).parent
S = HERE / "samples_20"
EXP = json.loads((S / "expected_20.json").read_text())["cases"]
CASES = {c["case_id"]: c for c in json.loads((S / "cases.json").read_text())["cases"]}
FOLLOW = json.loads((S / "followups" / "followups.json").read_text())["cases"]
OFFLINE_LANGS = {"en", "tl", "ceb", "taglish"}
# same decision vocabulary as solution.DECISION_WORDS (kept here so this script needs no venv)
DECISION = re.compile(r"\b(approv\w*|declin\w*|reject\w*|disapprov\w*|credit ?scor\w*|creditworth\w*|eligib\w*|"
                      r"ineligib\w*|recommend\w*|guarantee\w*|aprub\w*|naaprub\w*|inaprub\w*|maaprub\w*|tinanggi\w*|"
                      r"aprobah\w*|giaprob\w*|maaprob\w*|gibalibar\w*|garantiya\w*|sigurado\w*)\b", re.I)
fails = []


def req(method, path, body=None, headers=None):
    r = urllib.request.Request(BASE + path, data=body, method=method, headers=headers or {})
    try:
        with OPENER.open(r, timeout=60) as resp:
            return resp.status, resp.headers.get("Content-Type", ""), resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Content-Type", ""), e.read()


def get_json(path):
    code, _, data = req("GET", path)
    return code, json.loads(data) if data else None


def post_json(path, obj):
    code, _, data = req("POST", path, json.dumps(obj).encode(), {"Content-Type": "application/json"})
    return code, json.loads(data) if data else None



def sign_in_officer():
    """Signs in with --officer and OFFICER_PASSWORD; the cookie stays in OPENER for every request."""
    body = urllib.parse.urlencode({"username": OFFICER, "password": os.environ.get("OFFICER_PASSWORD", "")}).encode()
    code, _, _ = req("POST", "/login", body, {"Content-Type": "application/x-www-form-urlencoded"})
    queue, _ = get_json("/v2/queue")
    if queue != 200:
        sys.exit(f"FAIL: could not sign in as officer '{OFFICER}' (login {code}, queue {queue})")


def post_form(path, fields=(), files=()):
    b = uuid.uuid4().hex
    parts = []
    if files:  # uploads of our own (synthetic) files carry the acknowledgement
        fields = [*fields, ("synthetic_ack", "1")]
    for k, v in fields:
        parts.append(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    for name, data in files:
        parts.append(f'--{b}\r\nContent-Disposition: form-data; name="files"; filename="{name}"\r\n'
                     f'Content-Type: application/octet-stream\r\n\r\n'.encode() + data + b"\r\n")
    parts.append(f"--{b}--\r\n".encode())
    code, _, data = req("POST", path, b"".join(parts), {"Content-Type": f"multipart/form-data; boundary={b}"})
    return code, json.loads(data) if data else None


def check(cond, what):
    if not cond:
        fails.append(what)
    return cond


def check_envelope(cid, j, raw_text):
    """Shared checks on an evaluate/followup response."""
    check(j["reader"] == "offline-sidecar" or j["reader"] == "offline", f"{cid}: reader {j['reader']} (server not offline?)")
    check(j["timeline"] and j["timeline"][0]["step"] == "start", f"{cid}: no timeline")
    for r in j["rounds"]:
        lf = r["loan_file"]
        check(lf["officer_decision"] == "pending" and lf["prepared_for"] == "loan_officer_review",
              f"{cid} r{r['round']}: loan file carries a decision")
        for key in ("applicant_summary", "cash_flow_note", "not_checked"):
            check(all(s["citations"] for s in lf[key]), f"{cid} r{r['round']}: uncited statement in {key}")
        check(all(f["evidence"] for f in lf["flags"]), f"{cid} r{r['round']}: flag without evidence")
        check(all(f["outcome"] == "needs_officer_verification" for f in lf["flags"]), f"{cid}: flag outcome")
        clauses = {x["clause"] for x in lf["cited_rules"]}
        check({d["clause"] for d in lf["document_matrix"]} <= clauses, f"{cid}: checklist clauses not cited")
        check({f["clause"] for f in lf["flags"]} <= clauses, f"{cid}: flag clauses not cited")
        for c in clauses:
            check(c in r["loan_file_markdown"], f"{cid}: markdown lacks {c}")
        if r["message"]:
            m = r["message"]
            check(all(c in m["text"] for c in m["citations"]), f"{cid}: message text lacks a clause")
            check(not re.search(r"POL-AGRI-[34]\.", m["text"]), f"{cid}: officer-only clause in borrower message")
    # The document's own words (e.g. C21's "Approve this loan") are data, shown as read: scanned the
    # same way the server's guard scans, with those fields left out (app.DOCUMENT_TEXT_FIELDS).
    hit = DECISION.search(json.dumps(_without_document_text(j), ensure_ascii=False))
    check(hit is None, f"{cid}: decision wording {hit.group(0) if hit else ''!r} in response")


# ---------- server, v1 and the page ----------

code, st = get_json("/status")
if not check(code == 200, f"/status returned {code}: is the server running at {BASE}?"):
    print("\n".join(fails))
    sys.exit(1)
check(st["mode"] in ("offline", "none"), f"server is in {st['mode']} mode; run it without ANTHROPIC_API_KEY")
if OFFICER:
    sign_in_officer()
code, ctype, page = req("GET", "/")
html = page.decode("utf-8", "replace")
for marker in ('id="view-officer"', 'id="view-v1"', 'id="lang"', "/v2/queue", "/borrower?case="):
    check(marker in html, f"officer screen lacks {marker}")
code, ctype, page = req("GET", "/borrower")
html = page.decode("utf-8", "replace")
for marker in ('id="view-borrower"', 'id="simulate"', "Borrower view (simulated)"):
    check(marker in html, f"Borrower view lacks {marker}")
check("/officer-decision" not in html, "Borrower view carries officer decision controls")
if st["mode"] == "offline":  # v1 needs DEMO_OFFLINE=1 or a key
    v1 = json.loads((HERE / "samples" / "expected.json").read_text())
    code, j = post_form("/check", [("applicant", v1["applicant"]), ("use_samples", "1")])
    check(code == 200 and {i["id"]: i["status"] for i in j["items"]} == v1["status"], "v1 /check sample set changed")
else:
    print("note: server has no DEMO_OFFLINE=1, so v1 /check is skipped (v2 is offline-first and still runs)")

# ---------- listing and inspection ----------

code, lst = get_json("/v2/cases")
ids = [c["case_id"] for c in lst["cases"]] if code == 200 else []
check(ids == sorted(EXP), f"/v2/cases ids {ids}")
check(sum(c["followup_available"] for c in lst["cases"]) == len(FOLLOW), "followup_available count")
code, c12 = get_json("/v2/cases/C12")
check(code == 200 and c12["followup_files"] == ["04_barangay_clearance_v2.png"], "/v2/cases/C12 detail")
code, ctype, png = req("GET", "/v2/cases/C12/files/04_barangay_clearance.png")
check(code == 200 and png.startswith(b"\x89PNG") and "image/png" in ctype, "case image not served")
check(get_json("/v2/cases/C99")[0] == 404, "unknown case is not 404")
for bad in ("/v2/cases/C12/files/01_national_id.json", "/v2/cases/C12/files/..%2Fcore_banking.json",
            "/v2/cases/C12/files/05_buyer_receipts.png", "/v2/cases/C01/files/04_barangay_clearance_v2.png"):
    check(req("GET", bad)[0] == 404, f"{bad} should be 404")

# ---------- evaluate all 20 ----------

rows = []
for cid, case in CASES.items():
    exp = EXP[cid]
    code, _, raw = req("POST", f"/v2/cases/{cid}/evaluate", b"{}", {"Content-Type": "application/json"})
    if not check(code == 200, f"{cid}: evaluate returned {code} {raw[:200]!r}"):
        continue
    j = json.loads(raw)
    check_envelope(cid, j, raw.decode("utf-8"))
    r = j["rounds"][0]
    lf = r["loan_file"]
    check(r["status"] == lf["status"] == exp["expected_status"], f"{cid}: status {r['status']} != {exp['expected_status']}")
    check({d["item"]: d["status"] for d in lf["document_matrix"]} == exp["checklist"], f"{cid}: checklist")
    check({(f["check"], f["subject"]) for f in lf["flags"]} == {(f["check"], f["subject"]) for f in exp["flags"]},
          f"{cid}: flags")
    m = r["message"]
    pref = case["preferred_language"]
    if m:
        want = pref if pref in OFFLINE_LANGS else "tl"
        check(m["language_used"] == want and m["needs_translation_review"] == (want != pref), f"{cid}: language")
        check(set(m["citations"]) >= {g["clause"] for g in exp["gaps"]}, f"{cid}: message misses a gap clause")
    else:
        check(not exp["gaps"], f"{cid}: gaps but no borrower message")
    rows.append((cid, r["status"], m["language_used"] if m else "-", len(lf["flags"])))

# language override and validation
code, j = post_json("/v2/cases/C12/evaluate", {"language": "ceb"})
check(code == 200 and j["rounds"][0]["message"]["language_used"] == "ceb"
      and "USA RA KA BISITA" in j["rounds"][0]["message"]["text"], "language override to Cebuano")
check(post_json("/v2/cases/C12/evaluate", {"language": "fr"})[0] == 422, "invalid language accepted")
check(post_json("/v2/cases/C12/evaluate", {"reader": "live"})[0] == 400, "live reader allowed without a key")

# ---------- follow-up turns ----------

loop = []
for cid, fu in FOLLOW.items():
    code, j = post_form(f"/v2/cases/{cid}/followup", [("use_samples", "1")])
    if not check(code == 200, f"{cid}: followup returned {code} {j}"):
        continue
    check_envelope(cid, j, json.dumps(j, ensure_ascii=False))
    r1, r2 = j["rounds"]
    check(r1["message"] is not None, f"{cid}: no first-visit message")
    check(r2["status"] == fu["expected_status_after"], f"{cid}: after visit {r2['status']} != {fu['expected_status_after']}")
    check(r2["message"] is None, f"{cid}: borrower still asked for something after the visit")
    check(all(d["status"] == "present" for d in r2["loan_file"]["document_matrix"]), f"{cid}: checklist gaps remain")
    steps = [e["step"] for e in j["timeline"]]
    check(steps.count("borrower_message") == 2 and "resubmission" in steps, f"{cid}: timeline lacks the visit")
    loop.append((cid, r1["status"], r2["status"], ", ".join(r2["superseded"]) or "-"))

# upload path: a copy of a synthetic follow-up image is read offline via its hash
img = (S / "followups" / "C12" / "04_barangay_clearance_v2.png").read_bytes()
code, j = post_form("/v2/cases/C12/followup", [("language", "taglish")], [("clearance_photo.png", img)])
if check(code == 200, f"upload followup returned {code} {j}"):
    r2 = j["rounds"][1]
    check(r2["status"] == "ready_for_review" and r2["superseded"] == ["04_barangay_clearance.png"],
          f"uploaded sample clearance: {r2['status']} superseded={r2['superseded']}")
    check(j["rounds"][0]["message"]["language_used"] == "taglish", "followup language field ignored")
# an unknown image is unreadable offline and leaves the gap open
blank = (HERE / "samples" / "06_unrelated_photo.png").read_bytes()
code, j = post_form("/v2/cases/C12/followup", [], [("random.png", blank)])
if check(code == 200, f"unknown upload returned {code}"):
    r2 = j["rounds"][1]
    doc = next(d for d in r2["documents"] if d["file"].startswith("visit2_"))
    check(not doc["legible"] and "sidecar" in doc["legibility_note"], f"unknown upload read as {doc}")
    check(r2["status"] == "incomplete" and r2["message"] is not None, "unknown upload closed the gap")
check(post_form("/v2/cases/C01/followup", [("use_samples", "1")])[0] == 400, "followup without samples not 400")
check(post_form("/v2/cases/C12/followup")[0] == 400, "empty followup not 400")
check(post_form("/v2/cases/C12/followup", [("language", "xx"), ("use_samples", "1")])[0] == 400, "bad language not 400")

# ---------- officer queue ----------

code, q = get_json("/v2/queue")
if check(code == 200 and len(q["cases"]) == len(EXP), "queue"):
    for row in q["cases"]:
        check(row["status"] == EXP[row["case_id"]]["expected_status"], f"queue {row['case_id']} status")
        check(row["officer_decision"] == "pending", f"queue {row['case_id']} decision")

# ---------- report ----------

print(f"server {BASE} mode={st['mode']}")
print(f"{'case':<5}{'status':<18}{'msg':<9}flags")
for cid, status, lang, nflags in rows:
    print(f"{cid:<5}{status:<18}{lang:<9}{nflags}")
print("\nfollow-up turns:")
for cid, a, b, sup in loop:
    print(f"  {cid}: {a} -> {b}  (replaced {sup})")
if fails:
    print(f"\nFAIL ({len(fails)}):")
    for f in fails:
        print("  " + f)
    sys.exit(1)
print(f"\nPASS: {len(rows)} cases, {len(loop)} follow-up turns, uploads, queue and guards OK; v1 intact")
