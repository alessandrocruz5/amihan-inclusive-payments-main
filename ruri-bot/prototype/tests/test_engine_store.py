"""The Case engine reads and writes Case timelines only through a CaseStore."""
import pytest

import case_engine
import case_store
from memory_store import MemoryCaseStore


@pytest.fixture(params=["memory", "postgres"])
def any_store(request):
    if request.param == "memory":
        return MemoryCaseStore()
    import pg_store
    return pg_store.PostgresCaseStore(request.getfixturevalue("pg_scratch"))


def test_engine_runs_a_case_on_any_case_store(any_store):
    store = any_store
    eng = case_engine.CaseEngine(store)
    st = eng.open_case("C01")
    assert store.list_case_ids() == [st.case_id]
    assert [e.model_dump(mode="json") for e in eng.events(st.case_id)] == store.events(st.case_id)
    assert store.head(st.case_id).hash == st.head_hash
    assert eng.verify(st.case_id) == (True, [])
    # a return visit reuses readings through the store's extraction cache
    st2 = eng.submit_documents(st.case_id, [str(case_engine.SAMPLES_20 / "C01" / f) for f in st.files[:1]])
    assert len(st2.visits) == 2 and eng.verify(st.case_id)[0]
    assert case_engine.CaseEngine(store).get(st.case_id) == eng.get(st.case_id)  # replay from the store


def test_engine_selects_the_file_store_by_default(monkeypatch, tmp_path):
    monkeypatch.setenv("CASE_STORE_DIR", str(tmp_path))
    eng = case_engine.CaseEngine()
    assert isinstance(eng.store, case_store.FileCaseStore)
    st = eng.open_case("C02")
    assert (tmp_path / st.case_id / "events.jsonl").is_file()  # the existing on-disk layout is kept
