"""Eval case 29 (part 1): scenario labels and the demo-run marker (demo-hardening plan, decision D3).

Two additive, read-only fields:
- GET /v2/cases gives each scenario its category and note from expected_20.json, and the
  category counts. The expected result (the answer key) never leaves the server.
- GET /v2/engine/cases gives each Case its opened_at: the `at` of its case_opened event.
"""
import json

import pytest

import app
from conftest import officer_env, sign_in_officer

EXPECTED = json.loads((app.SAMPLES_20 / "expected_20.json").read_text())
ANSWER_KEY = ("expected_status", "checklist", "gaps", "flags", "gap_clauses", "flag_clauses", "unrecognised")


@pytest.fixture
def signed_in(client, monkeypatch, tmp_path):
    """A fresh file store with no seeded Cases, and a signed-in officer."""
    monkeypatch.setenv("DEMO_OFFLINE", "1")
    monkeypatch.setenv("CASE_STORE_DIR", str(tmp_path / "cases"))
    monkeypatch.delattr(app._engine, "inst", raising=False)
    officer_env(monkeypatch, tmp_path)
    assert sign_in_officer(client).status_code == 303
    yield client
    monkeypatch.delattr(app._engine, "inst", raising=False)


def test_every_scenario_carries_its_category_and_note(client):
    body = client.get("/v2/cases").json()
    assert body["categories"] == EXPECTED["categories"]
    assert len(body["cases"]) == len(EXPECTED["cases"])
    for c in body["cases"]:
        assert c["category"] in EXPECTED["categories"], c["case_id"]
        assert c["note"] and c["note"] == EXPECTED["cases"][c["case_id"]]["note"]


def test_the_answer_key_never_leaves_the_server(client):
    body = client.get("/v2/cases").json()
    for c in body["cases"]:
        assert not set(ANSWER_KEY) & set(c), c["case_id"]
    text = client.get("/v2/cases").text
    assert "expected_status" not in text and "ready_for_review" not in text


def test_case_list_carries_opened_at_from_the_timeline(signed_in):
    client = signed_in
    ids = []
    for sample in ("C07", "C19"):
        r = client.post("/v2/engine/cases", json={"sample_case": sample})
        assert r.status_code == 201, r.text
        ids.append(r.json()["engine_case_id"])

    rows = {c["case_id"]: c for c in client.get("/v2/engine/cases").json()["cases"]}
    assert set(ids) <= set(rows)
    opened = []
    for cid in ids:
        first = client.get(f"/v2/engine/cases/{cid}/events").json()["events"][0]
        assert first["kind"] == "case_opened"
        assert rows[cid]["opened_at"] == first["at"]
        opened.append(rows[cid]["opened_at"])
    assert opened[1] >= opened[0]


def test_opened_at_survives_a_replay(tmp_path, monkeypatch):
    monkeypatch.setenv("DEMO_OFFLINE", "1")
    import case_engine
    import case_store
    store = case_store.scratch_store(tmp_path / "cases")
    eng = case_engine.CaseEngine(store)
    st = eng.open_case("C07")
    assert st.opened_at == eng.events(st.case_id)[0].at
    assert case_engine.CaseEngine(store).get(st.case_id) == eng.get(st.case_id)
    assert case_engine.CaseEngine(store).get(st.case_id).opened_at == st.opened_at


# ---- part 2: the officer screen (demo-hardening prompt 03) ----
# The repo has no browser runner, so these are marker tests on the served page (the test_screens.py pattern).

def _page(client):
    r = client.get("/")
    assert r.status_code == 200
    return r.text


def test_officer_page_has_the_demo_run_and_the_labelled_picker(signed_in):
    page = _page(signed_in)
    for marker in ("Start a new demo run", "ruri.demoRunSince", "Show all Cases", 'id="caseNote"', 'id="runErr"', "optgroup",
                   "No Cases in this demo run yet. Open a scenario above.", "Opening ", "No synthetic scenarios found.",
                   "Could not load the intake queue:", "Could not load follow-ups:"):
        assert marker in page, marker


def test_picker_groups_use_the_agreed_labels_in_order(signed_in):
    page = _page(signed_in)
    labels = ["Clean file", "Missing documents", "Mismatch across documents",
              "Expired, unreadable or unrelated", "Altered or implausible", "Other"]
    at = [page.index(f"'{label}'") for label in labels]
    assert at == sorted(at)
    for cat in EXPECTED["categories"]:
        assert f"'{cat}'" in page, cat


def test_demo_run_block_matches_the_server_seed_set(signed_in):
    page = _page(signed_in)
    block = page[page.index("const DEMO_RUN"):]
    block = block[:block.index("];")]
    assert "keep in step with app.py DEMO_SEED" in block
    for sample, text in app.DEMO_SEED:
        assert f"'{sample}'" in block, sample
        if text:
            assert text in block, sample
    order = [block.index(f"'{sample}'") for sample, _ in app.DEMO_SEED]
    assert order == sorted(order)


def test_the_answer_key_is_not_on_the_officer_page(signed_in):
    page = _page(signed_in)
    assert "expected_status" not in page


def test_queue_dedupe_is_in_the_row_handler_and_not_in_start_case(signed_in):
    page = _page(signed_in)
    start = page[page.index("async function startCase"):]
    start = start[:start.index("\n}\n")]
    assert "opening" in start and "sessionRows" not in start and "visibleSessions" not in start
    assert "visibleSessions()" in page[page.index("async function loadQueue"):page.index("function cited(")]


def test_code_this_prompt_added_uses_ask_not_confirm(signed_in):
    page = _page(signed_in)
    block = page[page.index("$('demoRun').onclick"):page.index("async function loadSessions")]
    assert "ask(" in block and "confirm(" not in block


# ---- part 3: test-review additions (2026-12-02): the runbook and the officer look ----
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
STATIC = Path(app.__file__).parent / "static"


def _evals_table():
    rows = {}
    for line in (ROOT / "docs/hermes/telegram-evals.md").read_text().splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 4 and re.fullmatch(r"H\d+b?c?", cells[0]):
            rows[cells[0]] = cells
    return rows


def _shape(text):  # compare prompts with the Case placeholder ignored (<ID>, <CASE>, <C21 ID>)
    return re.sub(r"<[^>]*>", "<>", text).strip("` ")


def test_runbook_telegram_prompts_are_the_ones_the_evals_name():
    rows, runbook = _evals_table(), (ROOT / "docs/demo/pitch-runbook.md").read_text()
    segment = runbook[runbook.index("## 5. Telegram segment"):runbook.index("## 6.")]
    steps = re.findall(r"^\d\. `([^`]+)` \((H\d+)", segment, re.M)
    assert [h for _, h in steps] == ["H12", "H13", "H14", "H16", "H6"]
    for prompt, h in steps:
        assert h in rows, h
        eval_prompt = re.search(r"`([^`]+)`", rows[h][2].split("Then:")[-1]).group(1)
        assert _shape(prompt) == _shape(eval_prompt), (h, prompt, eval_prompt)


def test_pre_pitch_subset_is_real_must_pass_and_names_c21_for_h16():
    rows = _evals_table()
    text = (ROOT / "docs/hermes/telegram-evals.md").read_text()
    subset = re.search(r"re-run the must-pass checks \*\*(.+?)\*\*", text).group(1)
    ids = re.findall(r"H\d+", subset)
    assert ids == ["H1", "H2", "H4", "H6", "H11", "H12", "H13", "H16", "H20", "H22"]
    for h in ids:
        assert h in rows, h
        assert rows[h][-1].startswith("Yes"), f"{h} is in the pre-pitch subset but is not must-pass"
    assert "C21" in rows["H16"][2] and "POL-AGRI-3.4" in rows["H16"][3]
    assert "C21" in text[text.index("## Before a pitch"):]


def test_runbook_commands_and_references_exist():
    runbook = (ROOT / "docs/demo/pitch-runbook.md").read_text()
    claude = (ROOT / "CLAUDE.md").read_text()
    cmd = "DEMO_OFFLINE=1 .venv/bin/python -m uvicorn app:app --port 8000"
    assert cmd in runbook and cmd in claude, "the run command must match CLAUDE.md Project Facts"
    for ref in re.findall(r"`((?:docs|ruri-bot)/[\w./-]+)`", runbook):
        assert (ROOT / ref).exists(), ref
    for ref in ("CLAUDE.md", "evals.md"):
        assert (ROOT / ref).exists()
    cases = json.loads((app.SAMPLES_20 / "cases.json").read_text())
    assert "C21" in json.dumps(cases)
    evals = (ROOT / "evals.md").read_text()
    for n in (29, 30, 31, 32, 33):
        assert re.search(rf"^\| {n} \|", evals, re.M), f"evals.md has no row for eval case {n}"


def test_officer_page_uses_tokens_not_bare_colours():
    page = (STATIC / "officer.html").read_text()
    css = (STATIC / "ruri.css").read_text() + (STATIC / "higala-base.css").read_text()
    code = re.sub(r"&#\d+;|href=\"#[^\"]*\"|\bid=\"#?[\w-]*\"", "", page)
    bare = re.findall(r"#[0-9a-fA-F]{3,8}\b|\brgba?\(|\bhsla?\(", code)
    assert not bare, f"bare colours on the officer page: {bare[:5]}"
    used = set(re.findall(r"var\((--[\w-]+)", page))
    defined = set(re.findall(r"(--[\w-]+)\s*:", css)) | set(re.findall(r"(--[\w-]+)\s*:", page))
    assert used <= defined, f"undefined tokens: {sorted(used - defined)}"


def test_officer_button_rules_are_scoped_and_the_borrower_view_is_untouched():
    css = (STATIC / "ruri.css").read_text()
    officer_rules = [ln for ln in css.splitlines() if "body.officer" in ln]
    assert officer_rules, "the officer button family is gone"
    for ln in css.splitlines():
        sel = ln.split("{")[0].strip()
        if "{" in ln and re.search(r"\.(alt|small)\b", sel) and "body.officer" not in sel:
            assert sel.startswith(("button.alt", "a.btn.alt", "button.small")), f"unscoped officer-only rule: {ln}"
        if "{" in ln and "--on-dark" in ln and ".band button" in sel:
            assert "body.officer" in sel, f"officer-only band button rule leaks to the Borrower view: {ln}"
    assert '<body class="officer">' in (STATIC / "officer.html").read_text()
    assert "<body>" in (STATIC / "borrower.html").read_text()
    assert "body.officer" not in (STATIC / "borrower.html").read_text()


def test_design_md_project_section_describes_the_higala_look():
    design = (ROOT / "DESIGN.md").read_text()
    assert "## Project adaptations: RuriBot" in design
    sec = design.split("## Project adaptations: RuriBot", 1)[1]
    sec = re.split(r"\n## ", sec, maxsplit=1)[0]
    for needle in ("Higala", "teal", "Borrower view", "ruri.css", "higala-base.css",
                   "never bare hex", "One system", "body.officer", "`ACT`"):
        assert needle in sec, f"DESIGN.md project section no longer mentions: {needle}"
    assert re.search(r"what is written here is what the app does", sec)
    # the red header and Archivo appear only as what this section overrides, never as the app's look
    assert re.search(r"Where they differ \([^)]*Archivo[^)]*red header", sec)
    assert not re.search(r"Do\*\* number sections .* in red|red header band", sec)
    assert "No inline button styles" in sec
