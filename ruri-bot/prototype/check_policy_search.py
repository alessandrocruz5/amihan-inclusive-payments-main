"""Validation of policy search (policy_search.py) and its use in the agent loop, offline.

  corpus      the synthetic manual loads as numbered passages with unique, stable IDs; every
              clause it names exists in policy.yaml; files without a header are not indexed
  ranking     22 questions (English, Tagalog, Cebuano, Taglish, and the agent's own rule-label
              queries) return the expected passage first; off-topic questions return nothing
  ingestion   a circular added to the folder is indexed and filtered by source; duplicate IDs
              and unknown source kinds are refused (test-only document, not real BSP text)
  agent       open needs carry passage IDs; every search is a logged lookup citing passages that
              exist; no passage text ever enters the audit log; references are deterministic
  officer     an officer's search is logged with their own words and a fixed shape; only an
              officer can write it; a bad query writes nothing

    python check_policy_search.py
"""
import json
import shutil
import sys
import tempfile
from pathlib import Path

import _venv

_venv.ensure()

import case_engine  # noqa: E402
import case_store  # noqa: E402
import lookup  # noqa: E402
import policy_search  # noqa: E402
import solution  # noqa: E402

BASE = Path(__file__).parent
S = BASE / "samples_20"
fails: list[str] = []


def fail(m):
    fails.append(m)


c = policy_search.corpus()

# ---------- corpus ----------
ids = [p.passage_id for p in c.passages]
if len(ids) != 22 or len(set(ids)) != len(ids) or not all(i.startswith("MAN-AGRI-S") for i in ids):
    fail(f"manual passages: {len(ids)} ids, unique={len(set(ids)) == len(ids)}")
if not all(p.synthetic and p.source_kind == "manual" for p in c.passages):
    fail("the sample manual must be marked synthetic")
pol = lookup.policy()
for p in c.passages:
    for clause in solution.CLAUSE_RE.findall(p.heading + " " + p.text):
        if not pol.clause(clause).found:
            fail(f"{p.passage_id} names {clause}, which is not in policy.yaml")
if c.passage("MAN-AGRI-S2.2") is None or c.passage("MAN-AGRI-S9.9") is not None:
    fail("exact passage lookup")
if any(p.doc_id == "README" for p in c.passages) or len(c.documents()) != 1:
    fail(f"documents indexed: {c.documents()}")

# ---------- ranking ----------
CASES = [
    ("expired ID", "MAN-AGRI-S2.1"),
    ("paso na ang lisensya ko", "MAN-AGRI-S2.1"),
    ("tenant farmer without land title", "MAN-AGRI-S2.2"),
    ("wala po akong titulo, tax declaration lang", "MAN-AGRI-S2.2"),
    ("walay titulo sa yuta, abang lang", "MAN-AGRI-S2.2"),
    ("not registered in RSBSA yet", "MAN-AGRI-S2.3"),
    ("barangay clearance older than 6 months", "MAN-AGRI-S2.4"),
    ("GCash statement or buyer receipts", "MAN-AGRI-S2.5"),
    ("resibo ng buyer lang, walang gcash", "MAN-AGRI-S2.5"),
    ("different surname after marriage", "MAN-AGRI-S3.1"),
    ("lumipat ng tirahan, iba ang address", "MAN-AGRI-S3.2"),
    ("altered font on the clearance", "MAN-AGRI-S4.1"),
    ("peke ba ang dokumento", "MAN-AGRI-S4.1"),
    ("typhoon crop loss late payment", "MAN-AGRI-S5.4"),
    ("member for 90 days", "MAN-AGRI-S5.2"),
    ("when will my loan be granted", "MAN-AGRI-S6.2"),
    # the agent's own queries: rule labels from policy.yaml
    ("No active loan more than 30 days past due", "MAN-AGRI-S5.4"),
    ("Borrower exists in the core-banking customer records", "MAN-AGRI-S5.1"),
    ("Declared monthly income is consistent with observed deposits", "MAN-AGRI-S4.3"),
    ("Signs of editing on a document (font, size or colour change in one field, overwrite patch)", "MAN-AGRI-S4.1"),
    ("At least 3 months of deposit activity in the last 6 months", "MAN-AGRI-S5.3"),
    ("Birth date agrees between ID, application and borrower record", "MAN-AGRI-S3.3"),
]
rank_ok = 0
for q, want in CASES:
    r = c.search(q, 3)
    if not r.found or r.hits[0].passage_id != want:
        fail(f"search {q!r}: top {[h.passage_id for h in r.hits]}, want {want}")
    else:
        rank_ok += 1
OFF = ["basketball schedule", "weather forecast tomorrow", "interest rate for car loans", "karaoke sa fiesta"]
off_ok = 0
for q in OFF:
    r = c.search(q)
    if r.found:
        fail(f"off-topic {q!r} returned {[h.passage_id for h in r.hits]}")
    else:
        off_ok += 1
for bad in ("", "   ", "x" * 501):
    try:
        c.search(bad)
        fail(f"query {bad[:5]!r} accepted")
    except ValueError:
        pass
if c.search("expired ID").model_dump() != c.search("expired ID").model_dump():
    fail("search is not deterministic")

# ---------- ingestion: a circular dropped into the folder (test document, not BSP text) ----------
tmp = Path(tempfile.mkdtemp(prefix="ruribot_policydocs_"))
shutil.copytree(BASE / "policy_docs", tmp / "docs")
(tmp / "docs" / "bsp" / "test_circular.md").write_text(
    "---\nid: TEST-CIRC-1\ntitle: Test circular for the ingestion check\nsource_kind: bsp_circular\n"
    "synthetic: true\nsource: check_policy_search.py\n---\n\n## 1.1 Zebra protocol\n\nZebra quokka protocol text.\n",
    encoding="utf-8")
c2 = policy_search.Corpus(tmp / "docs")
r_all, r_man = c2.search("zebra quokka protocol"), c2.search("zebra quokka protocol", sources=["manual"])
ingest_ok = (len(c2.passages) == 23 and r_all.found and r_all.hits[0].passage_id == "TEST-CIRC-1-S1.1"
             and r_all.hits[0].source_kind == "bsp_circular" and not r_man.found and c2.sha256 != c.sha256)
if not ingest_ok:
    fail("a circular dropped into policy_docs/bsp was not indexed as expected")
(tmp / "docs" / "bsp" / "dup.md").write_text("---\nid: TEST-CIRC-1\nsource_kind: bsp_circular\n---\n## 1.1 Again\n\nx\n",
                                              encoding="utf-8")
try:
    policy_search.Corpus(tmp / "docs")
    fail("duplicate passage ids accepted")
except ValueError:
    pass
(tmp / "docs" / "bsp" / "dup.md").write_text("---\nid: TEST-OTHER\nsource_kind: blog\n---\n## 1.1 X\n\nx\n", encoding="utf-8")
try:
    policy_search.Corpus(tmp / "docs")
    fail("unknown source kind accepted")
except ValueError:
    pass
shutil.rmtree(tmp, ignore_errors=True)

# ---------- agent: references on open needs ----------
store_dir = Path(tempfile.mkdtemp(prefix="ruribot_polsearch_"))
store = case_store.scratch_store(store_dir)  # a fresh Postgres schema when DATABASE_URL is set, else files in store_dir
eng = case_engine.CaseEngine(store)
st = eng.open_case("C10")
refs = {n["key"]: tuple(n["references"]) for n in st.open_needs}
want_refs = {"income_evidence": "MAN-AGRI-S2.5", "application_form": "MAN-AGRI-S2.6",
             "no_past_due:LN-10010-02": "MAN-AGRI-S5.4", "not_checked:income_plausibility": "MAN-AGRI-S4.3"}
agent = {}
agent["needs carry the expected passage first"] = all(refs.get(k, ("",))[0] == v for k, v in want_refs.items())
st = eng.record_borrower_reply(st.case_id, "Pwede po bang resibo na lang ng buyer? Approved na po ba?")
q = [n for n in st.open_needs if n["kind"] == "borrower_question"]
agent["a borrower question gets the passage for the item it names"] = bool(q) and q[0]["references"][:1] == ["MAN-AGRI-S2.5"]
evs = eng.events(st.case_id)
searches = [e for e in evs if e.source == "lookup.search_policy"]
agent["searches are logged lookups citing real passages"] = bool(searches) and all(
    e.kind == "lookup" and e.actor == "lookup" and e.citations and all(c.passage(x) for x in e.citations)
    and e.payload["corpus_sha256"] == c.sha256 for e in searches)
agent["search queries never use the borrower's words"] = not any("resibo" in json.dumps(e.payload) for e in searches)
log = json.dumps([e.model_dump() for e in evs if e.kind != "borrower_reply"], ensure_ascii=False)
agent["no passage text in the audit log"] = all(p.text[:60] not in log for p in c.passages)
agent["references deterministic"] = {n["key"]: tuple(n["references"]) for n in eng.open_case("C10").open_needs} == refs
agent["hash chain verifies"] = eng.verify(st.case_id)[0]

# ---------- officer search ----------
off = {}
n = len(eng.events(st.case_id))
res = eng.record_officer_search(st.case_id, "demo-officer", "can I approve if the loan is past due because of a typhoon?")
e = eng.events(st.case_id)[-1]
off["logged with the officer's own words"] = (
    e.kind == "officer_search" and e.actor == "officer" and e.source == "officer:demo-officer"
    and e.payload["query"].startswith("can I approve") and list(e.citations) == list(res.citations)
    and res.citations[:1] == ("MAN-AGRI-S5.4",) and set(e.payload) == case_engine.OFFICER_SEARCH_KEYS)
n = len(eng.events(st.case_id))
for bad in (("", "x"), ("demo-officer", ""), ("demo-officer", "x" * 501)):
    try:
        eng.record_officer_search(st.case_id, *bad)
        fail(f"officer search {bad!r} accepted")
    except ValueError:
        pass
off["bad searches write nothing"] = len(eng.events(st.case_id)) == n
for name, fn in {
    "agent writes an officer search": lambda: eng._append(st.case_id, 1, "lookup", "officer_search", "x", [],
                                                          {"officer": "x", "query": "q", "corpus_sha256": "s", "hits": []}),
    "officer search with extra fields": lambda: eng._append(st.case_id, 1, "officer", "officer_search", "officer:x", [],
                                                            {"officer": "x", "query": "q", "corpus_sha256": "s", "hits": [], "text": "t"}),
}.items():
    try:
        fn()
        off[name + " refused"] = False
    except case_engine.DecisionGuardError:
        off[name + " refused"] = True
off["replay identical"] = case_engine.CaseEngine(store).get(st.case_id) == eng.get(st.case_id)
shutil.rmtree(store_dir, ignore_errors=True)
for k, ok in {**agent, **off}.items():
    if not ok:
        fail(k)

print(f"manual passages               {len(ids)} (synthetic), no BSP circulars loaded")
print(f"ranking                       {rank_ok}/{len(CASES)} expected passage first; {off_ok}/{len(OFF)} off-topic return nothing")
print(f"circular ingestion            {'indexed and filtered by source' if ingest_ok else 'FAILED'}")
print(f"agent loop                    {sum(agent.values())}/{len(agent)}")
print(f"officer search                {sum(off.values())}/{len(off)}")
if fails:
    print("\nFAIL:")
    for m in fails:
        print("  " + m)
    sys.exit(1)
print("\nPASS: policy text is searchable, cited by passage ID, logged, and never copied into agent output")
