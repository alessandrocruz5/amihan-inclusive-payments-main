"""The Case engine reads and writes Case timelines only through a CaseStore."""
import pytest

import case_engine
import case_store
from memory_store import MemoryCaseStore
from tests.test_go_live_fixes import failing_claude  # noqa: F401  (fixture re-export)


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


class ExtractionWriteFails(MemoryCaseStore):
    """A store whose next extraction write fails (a database error part-way through a visit)."""
    fail_next = False

    def save_extraction(self, case_id, key, body):
        if self.fail_next:
            self.fail_next = False
            raise RuntimeError("database went away")
        super().save_extraction(case_id, key, body)


def test_a_failed_operation_still_records_the_work_that_happened(failing_claude):
    store = ExtractionWriteFails()
    eng = case_engine.CaseEngine(store)
    store.fail_next = True
    with pytest.raises(RuntimeError, match="database went away"):
        eng.open_case("C10", message_mode="live")  # the live message rewrite runs, then a write fails
    [cid] = store.list_case_ids()
    kinds = [e["kind"] for e in store.events(cid)]
    assert kinds[:3] == ["case_opened", "documents_submitted", "plan"]
    calls = [e for e in store.events(cid) if e["kind"] == "model_call"]
    assert len(calls) == len(failing_claude) >= 1 and calls[0]["payload"]["failed"] == "BadRequestError"
    assert eng.verify(cid) == (True, [])

    # nothing of the failed operation is left waiting to be written into the next one
    st = eng.open_case("C01")
    assert [e["case_id"] for e in store.events(st.case_id)] == [st.case_id] * st.events
    assert store.events(cid) == [e.model_dump(mode="json") for e in eng.events(cid)]
    assert eng.verify(cid) == (True, []) and eng.verify(st.case_id) == (True, [])


def test_engine_rechains_its_writes_when_another_instance_moved_the_head(any_store):
    eng, other = case_engine.CaseEngine(any_store), case_engine.CaseEngine(any_store)
    st = eng.open_case("C01")
    other.record_officer_view(st.case_id, "Officer B")  # moves the head behind eng's back
    after = eng.record_officer_view(st.case_id, "Officer A")
    assert [v["officer"] for v in after.officer_views] == ["Officer B", "Officer A"]
    assert eng.verify(st.case_id) == (True, [])


def test_engine_selects_the_file_store_by_default(monkeypatch, tmp_path):
    monkeypatch.setenv("CASE_STORE_DIR", str(tmp_path))
    eng = case_engine.CaseEngine()
    assert isinstance(eng.store, case_store.FileCaseStore)
    st = eng.open_case("C02")
    assert (tmp_path / st.case_id / "events.jsonl").is_file()  # the existing on-disk layout is kept
