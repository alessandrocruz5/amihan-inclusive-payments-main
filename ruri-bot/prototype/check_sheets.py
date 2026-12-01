"""Validation of the Google Sheets pilot-metrics export (sheets_export.py), offline.

  shape     one header row and one row per Case; every cell is text; the header matches the columns
  content   the sheet holds process figures only: no applicant name, borrower or application ID,
            no evidence map, and no decision or score wording
  formulas  a value that starts with = + - @ is prefixed so a spreadsheet cannot run it
  figures   the sheet's numbers equal the CSV's (/v2/metrics.csv) for the same Cases
  http      GET /v2/metrics/sheet returns the same range, values and count

    python check_sheets.py
"""
import csv
import io
import os
import shutil
import sys
import tempfile
from pathlib import Path

import _venv

_venv.ensure()

import case_engine  # noqa: E402
import case_store  # noqa: E402
import metrics  # noqa: E402
import sheets_export as sx  # noqa: E402

store_dir = Path(tempfile.mkdtemp(prefix="ruribot_sheets_"))
eng = case_engine.CaseEngine(case_store.scratch_store(store_dir))
fails: list[str] = []


def check(cond, m):
    if not cond:
        fails.append(m)


ids = [eng.open_case(c).case_id for c in ("C01", "C07", "C10", "C13")]
cases = eng.all_metrics()
values = sx.rows(cases)

# shape
check(values[0] == sx.HEADERS, "shape: header row")
check(len(values) == len(cases) + 1, f"shape: {len(values) - 1} rows for {len(cases)} cases")
check(all(len(r) == len(sx.HEADERS) for r in values), "shape: every row has every column")
check(all(isinstance(c, str) for r in values for c in r), "shape: every cell is text")
check(len(set(sx.HEADERS)) == len(sx.HEADERS), "shape: headers are unique")

# content
bad_names = {"applicant", "borrower_id", "application_id", "evidence", "applicant_name"}
check(not (set(sx.FIELDS) & bad_names), f"content: sheet fields {set(sx.FIELDS) & bad_names}")
names = {c.applicant for c in cases}
check(not any(n and n in cell for r in values[1:] for cell in r for n in names),
      "content: no applicant name appears in any cell")
for c, r in zip(cases, values[1:]):
    check(r[0] == c.case_id, f"content: row order {r[0]} vs {c.case_id}")
check(not any("approve" in cell.lower() or "decline" in cell.lower() or "score" in cell.lower()
              for r in values for cell in r), "content: no decision or score wording")

# formulas
probe = metrics.CaseMetrics(**{**cases[0].model_dump(), "status": "=HYPERLINK(\"x\")"})
check(sx.rows([probe])[1][sx.FIELDS.index("status")].startswith("'="), "formulas: = prefixed")
check(sx._cell("-5") == "-5", "formulas: negative numbers untouched")

# figures equal the CSV
csv_rows = list(csv.DictReader(io.StringIO(metrics.to_csv(cases))))
for c, r in zip(csv_rows, values[1:]):
    for header, field in sx.COLUMNS:
        if field in csv_rows[0]:
            want = c[field]
            got = r[sx.FIELDS.index(field)]
            if field in ("complete_at_first_review", "first_visit_items_resolved_in_one_return"):
                want = {"True": "yes", "False": "no", "": ""}[want]
            check(got == want or (got.startswith("'") and got[1:] == want),
                  f"figures: {field} {got!r} vs csv {want!r}")

# http
os.environ.setdefault("DEMO_OFFLINE", "1")
os.environ["CASE_STORE_DIR"] = str(store_dir / "http")
try:
    from fastapi.testclient import TestClient
    import app as app_mod
    c = TestClient(app_mod.app)
    # the metrics export is officer-only (ADR 0003): sign in with a throwaway account
    import uuid
    import officers
    os.environ["OFFICERS_FILE"] = str(store_dir / "officers.json")
    pw = uuid.uuid4().hex
    officers.FileOfficerStore(os.environ["OFFICERS_FILE"]).add("check.officer", officers.hash_password(pw))
    c.post("/login", data={"username": "check.officer", "password": pw})
    j = c.get("/v2/metrics/sheet").json()
    check(j["range"] == sx.RANGE and j["values"][0] == sx.HEADERS, "http: range and header")
    check(j["cases"] == len(j["values"]) - 1 and j["synthetic"] is True, "http: count and synthetic flag")
except ImportError as e:
    fails.append(f"http: {e}")

shutil.rmtree(store_dir, ignore_errors=True)
if fails:
    print("FAIL")
    for f in fails:
        print(" -", f)
    sys.exit(1)
print("PASS check_sheets: one row per case, process figures only, formula-safe, equal to the CSV")
