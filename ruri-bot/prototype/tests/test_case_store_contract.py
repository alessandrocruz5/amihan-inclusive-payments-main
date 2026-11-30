"""Case store contract (spec test seam 2).

One suite, run against every Case store implementation. A store joins the suite by adding a
parameter to the `kit` fixture: a factory that returns a StoreKit (the store plus two tamper
hooks that change the stored timeline behind the store's back, the way an attacker with storage
access would). Tests use only the CaseStore interface and case_store.verify_chain.
"""
from dataclasses import dataclass
from typing import Callable

import pytest

import case_store
from case_store import GENESIS, CaseStore, StaleHeadError


@dataclass
class StoreKit:
    store: CaseStore
    edit_event: Callable[[str, int], None]    # change the payload of event <seq> without re-hashing
    delete_event: Callable[[str, int], None]  # remove event <seq> from the timeline


def _file_kit(tmp_path) -> StoreKit:
    import json
    root = tmp_path / "file_store"
    log = lambda cid: root / cid / "events.jsonl"  # noqa: E731

    def rewrite(cid, fn):
        lines = log(cid).read_text(encoding="utf-8").splitlines()
        log(cid).write_text("".join(line + "\n" for line in fn(lines)), encoding="utf-8")

    def edit(cid, seq):
        def fn(lines):
            ev = json.loads(lines[seq - 1])
            ev["payload"] = {**ev["payload"], "n": -1}
            lines[seq - 1] = json.dumps(ev)
            return lines
        rewrite(cid, fn)

    def delete(cid, seq):
        rewrite(cid, lambda lines: lines[:seq - 1] + lines[seq:])

    return StoreKit(case_store.FileCaseStore(root), edit, delete)


def _memory_kit(tmp_path) -> StoreKit:
    from memory_store import MemoryCaseStore
    s = MemoryCaseStore()

    def edit(cid, seq):
        s.rows[cid][seq - 1]["payload"] = {**s.rows[cid][seq - 1]["payload"], "n": -1}

    def delete(cid, seq):
        del s.rows[cid][seq - 1]

    return StoreKit(s, edit, delete)


def _postgres_kit(tmp_path, request) -> StoreKit:
    import psycopg
    import pg_store
    url = request.getfixturevalue("pg_scratch")  # skips unless TEST_DATABASE_URL or pgserver

    def sql(q, *args):
        with psycopg.connect(url, autocommit=True) as c:
            c.execute(q, args)

    def edit(cid, seq):
        sql("UPDATE case_events SET payload = '{\"n\": -1}'::json WHERE case_id = %s AND seq = %s", cid, seq)

    def delete(cid, seq):
        sql("DELETE FROM case_events WHERE case_id = %s AND seq = %s", cid, seq)

    return StoreKit(pg_store.PostgresCaseStore(url), edit, delete)


# postgres runs against TEST_DATABASE_URL, else an embedded pgserver; skipped when neither exists.
KITS = {"file": lambda tmp_path, request: _file_kit(tmp_path),
        "memory": lambda tmp_path, request: _memory_kit(tmp_path),
        "postgres": _postgres_kit}


@pytest.fixture(params=sorted(KITS))
def kit(request, tmp_path) -> StoreKit:
    return KITS[request.param](tmp_path, request)


def _append(store: CaseStore, cid: str, n: int) -> dict:
    """Append one event with payload {"n": n} on top of the current head."""
    head = store.head(cid)
    ev = case_store.chain_event(head, {"at": "2026-01-01T00:00:00+08:00", "case_id": cid, "visit": 1,
                                       "actor": "system", "kind": "check", "source": "contract",
                                       "citations": [], "payload": {"n": n}})
    store.append(cid, ev, expected_prev_hash=head.hash)
    return ev


def test_append_and_read_back_in_order(kit):
    s = kit.store
    s.create("C01-aaaa1111", {"sample_case": "C01"})
    written = [_append(s, "C01-aaaa1111", n) for n in range(5)]
    assert s.events("C01-aaaa1111") == written
    assert [e["seq"] for e in s.events("C01-aaaa1111")] == [1, 2, 3, 4, 5]


def test_chain_head_advances_with_each_append(kit):
    s = kit.store
    s.create("C02-aaaa1111", {})
    assert s.head("C02-aaaa1111") == (0, GENESIS)
    first = _append(s, "C02-aaaa1111", 1)
    assert s.head("C02-aaaa1111") == (1, first["hash"])
    second = _append(s, "C02-aaaa1111", 2)
    assert s.head("C02-aaaa1111") == (2, second["hash"])
    assert second["prev_hash"] == first["hash"]


def test_append_with_stale_previous_hash_is_refused(kit):
    s = kit.store
    s.create("C03-aaaa1111", {})
    stale = s.head("C03-aaaa1111")
    _append(s, "C03-aaaa1111", 1)
    late = case_store.chain_event(stale, {"at": "x", "case_id": "C03-aaaa1111", "visit": 1, "actor": "system",
                                          "kind": "check", "source": "contract", "citations": [], "payload": {}})
    with pytest.raises(StaleHeadError):
        s.append("C03-aaaa1111", late, expected_prev_hash=stale.hash)
    assert len(s.events("C03-aaaa1111")) == 1
    assert case_store.verify_chain(s, "C03-aaaa1111") == (True, [])


def test_append_that_does_not_extend_the_claimed_head_is_refused(kit):
    s = kit.store
    s.create("C04-aaaa1111", {})
    first = _append(s, "C04-aaaa1111", 1)
    forged = {**first, "payload": {"n": 9}}  # replays seq 1 against the new head
    with pytest.raises(StaleHeadError):
        s.append("C04-aaaa1111", forged, expected_prev_hash=first["hash"])
    assert s.events("C04-aaaa1111") == [first]


def test_untouched_timeline_verifies(kit):
    s = kit.store
    s.create("C05-aaaa1111", {})
    for n in range(4):
        _append(s, "C05-aaaa1111", n)
    assert case_store.verify_chain(s, "C05-aaaa1111") == (True, [])


@pytest.mark.parametrize("seq", [1, 3])
def test_verification_detects_a_tampered_event(kit, seq):
    s = kit.store
    s.create("C06-aaaa1111", {})
    for n in range(4):
        _append(s, "C06-aaaa1111", n)
    kit.edit_event("C06-aaaa1111", seq)
    ok, problems = case_store.verify_chain(s, "C06-aaaa1111")
    assert not ok and any(f"event {seq}: content changed" in p for p in problems)


@pytest.mark.parametrize("seq", [2, 4])
def test_verification_detects_a_missing_event(kit, seq):
    s = kit.store
    s.create("C07-aaaa1111", {})
    for n in range(4):
        _append(s, "C07-aaaa1111", n)
    kit.delete_event("C07-aaaa1111", seq)
    ok, problems = case_store.verify_chain(s, "C07-aaaa1111")
    assert not ok and problems


def test_list_cases_and_existence(kit):
    s = kit.store
    assert s.list_case_ids() == []
    assert not s.exists("C09-bbbb2222")
    for cid in ("C09-bbbb2222", "C08-aaaa1111"):
        s.create(cid, {})
        _append(s, cid, 1)
    assert s.list_case_ids() == ["C08-aaaa1111", "C09-bbbb2222"]
    assert s.exists("C08-aaaa1111")
    with pytest.raises(case_store.CaseExistsError):
        s.create("C08-aaaa1111", {})


def test_unknown_case_is_a_key_error(kit):
    s = kit.store
    for call in (lambda: s.events("C10-nope0000"), lambda: s.head("C10-nope0000"),
                 lambda: _append(s, "C10-nope0000", 1)):
        with pytest.raises(KeyError):
            call()
    assert case_store.verify_chain(s, "C10-nope0000")[0] is False


def test_extraction_cache_round_trip(kit):
    s = kit.store
    s.create("C11-aaaa1111", {})
    assert s.load_extraction("C11-aaaa1111", "abc_offline") is None
    s.save_extraction("C11-aaaa1111", "abc_offline", '{"doc_type":"x"}')
    assert s.load_extraction("C11-aaaa1111", "abc_offline") == '{"doc_type":"x"}'


def test_concurrent_appends_to_one_case_cannot_both_succeed(kit):
    import threading
    s = kit.store
    s.create("C12-aaaa1111", {})
    _append(s, "C12-aaaa1111", 0)
    head = s.head("C12-aaaa1111")
    racers = 8
    start, results = threading.Barrier(racers), []

    def race(n):
        ev = case_store.chain_event(head, {"at": "x", "case_id": "C12-aaaa1111", "visit": 1, "actor": "system",
                                           "kind": "check", "source": "contract", "citations": [],
                                           "payload": {"n": n}})
        start.wait()
        try:
            s.append("C12-aaaa1111", ev, expected_prev_hash=head.hash)
            results.append("ok")
        except StaleHeadError:
            results.append("stale")

    threads = [threading.Thread(target=race, args=(n,)) for n in range(racers)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results) == ["ok"] + ["stale"] * (racers - 1)
    assert len(s.events("C12-aaaa1111")) == 2
    assert case_store.verify_chain(s, "C12-aaaa1111") == (True, [])


def test_purge_removes_cases_opened_before_the_cutoff_and_leaves_the_rest_verifiable(kit):
    import time
    from datetime import datetime, timezone
    s = kit.store
    for cid in ("C13-old00001", "C13-old00002"):
        s.create(cid, {})
        for n in range(3):
            _append(s, cid, n)
        s.save_extraction(cid, "abc_offline", '{"doc_type":"x"}')
    time.sleep(0.05)
    cutoff = datetime.now(timezone.utc)
    time.sleep(0.05)
    s.create("C14-new00001", {})
    for n in range(3):
        _append(s, "C14-new00001", n)
    s.save_extraction("C14-new00001", "abc_offline", '{"doc_type":"y"}')

    assert sorted(s.purge_created_before(cutoff)) == ["C13-old00001", "C13-old00002"]

    assert s.list_case_ids() == ["C14-new00001"]
    for cid in ("C13-old00001", "C13-old00002"):
        assert not s.exists(cid)
        with pytest.raises(KeyError):
            s.events(cid)
    assert case_store.verify_chain(s, "C14-new00001") == (True, [])
    assert s.load_extraction("C14-new00001", "abc_offline") == '{"doc_type":"y"}'
    assert s.purge_created_before(cutoff) == []  # nothing left to purge
    # a purged id is free again, and starts a fresh timeline with no extractions left behind
    s.create("C13-old00001", {})
    assert s.events("C13-old00001") == [] and s.load_extraction("C13-old00001", "abc_offline") is None


def test_every_store_keeps_the_case_summary_given_at_creation(kit):
    s = kit.store
    s.create("C01-meta0001", {"sample_case": "C01", "applicant": "Test Person", "reader": "offline",
                              "policy_sha": "0123456789ab", "prompt_sha": "ba9876543210", "not_a_field": "x"})
    m = s.meta("C01-meta0001")
    assert set(m) == set(case_store.META_FIELDS)
    assert (m["sample_case"], m["applicant"], m["reader"], m["policy_sha"], m["prompt_sha"]) == \
        ("C01", "Test Person", "offline", "0123456789ab", "ba9876543210")
    assert m["language"] is None
    with pytest.raises(KeyError):
        s.meta("C99-nothere01")


# ---------- append_many: one atomic write for a chain of events ----------

def _chain(head, cid: str, ns) -> list[dict]:
    """Events with payload {"n": n} for each n, each extending the one before, starting on `head`."""
    out = []
    for n in ns:
        ev = case_store.chain_event(head, {"at": "2026-01-01T00:00:00+08:00", "case_id": cid, "visit": 1,
                                           "actor": "system", "kind": "check", "source": "contract",
                                           "citations": [f"c{n}"], "payload": {"n": n, "nested": {"x": [n, 0.5]}}})
        out.append(ev)
        head = case_store.Head(ev["seq"], ev["hash"])
    return out


def test_append_many_lands_an_ordered_chain_that_verifies(kit):
    s = kit.store
    s.create("C15-aaaa1111", {})
    first = _append(s, "C15-aaaa1111", 0)
    batch = _chain(s.head("C15-aaaa1111"), "C15-aaaa1111", range(1, 6))
    s.append_many("C15-aaaa1111", batch, expected_prev_hash=first["hash"])
    assert s.events("C15-aaaa1111") == [first, *batch]
    assert s.head("C15-aaaa1111") == (6, batch[-1]["hash"])
    assert case_store.verify_chain(s, "C15-aaaa1111") == (True, [])
    _append(s, "C15-aaaa1111", 9)  # a later single append extends the batch
    assert case_store.verify_chain(s, "C15-aaaa1111") == (True, [])


@pytest.mark.parametrize("break_at", ["gap_in_seq", "broken_link", "first_does_not_extend"])
def test_append_many_refuses_a_broken_chain_and_writes_nothing(kit, break_at):
    s = kit.store
    s.create("C16-aaaa1111", {})
    first = _append(s, "C16-aaaa1111", 0)
    batch = _chain(s.head("C16-aaaa1111"), "C16-aaaa1111", range(1, 5))
    if break_at == "gap_in_seq":
        batch = batch[:2] + batch[3:]
    elif break_at == "broken_link":
        batch[2] = {**batch[2], "prev_hash": "f" * 64}
    else:
        batch = batch[1:]
    with pytest.raises(StaleHeadError):
        s.append_many("C16-aaaa1111", batch, expected_prev_hash=first["hash"])
    assert s.events("C16-aaaa1111") == [first]
    assert s.head("C16-aaaa1111") == (1, first["hash"])


def test_append_many_on_a_stale_head_is_refused_and_writes_nothing(kit):
    s = kit.store
    s.create("C17-aaaa1111", {})
    stale = s.head("C17-aaaa1111")
    moved = _append(s, "C17-aaaa1111", 0)
    with pytest.raises(StaleHeadError):
        s.append_many("C17-aaaa1111", _chain(stale, "C17-aaaa1111", range(1, 4)), expected_prev_hash=stale.hash)
    assert s.events("C17-aaaa1111") == [moved]
    assert case_store.verify_chain(s, "C17-aaaa1111") == (True, [])


def test_append_many_to_an_unknown_case_is_a_key_error(kit):
    with pytest.raises(KeyError):
        kit.store.append_many("C18-nope0000", _chain(case_store.Head(0, GENESIS), "C18-nope0000", [1]),
                              expected_prev_hash=GENESIS)


def test_concurrent_append_many_to_one_case_exactly_one_wins(kit):
    import threading
    s = kit.store
    s.create("C19-aaaa1111", {})
    head = s.head("C19-aaaa1111")
    racers = 6
    start, results = threading.Barrier(racers), []

    def race(n):
        batch = _chain(head, "C19-aaaa1111", range(n * 10, n * 10 + 4))
        start.wait()
        try:
            s.append_many("C19-aaaa1111", batch, expected_prev_hash=head.hash)
            results.append(n)
        except StaleHeadError:
            results.append("stale")

    threads = [threading.Thread(target=race, args=(n,)) for n in range(racers)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    winners = [r for r in results if r != "stale"]
    assert len(winners) == 1 and results.count("stale") == racers - 1
    assert [e["payload"]["n"] for e in s.events("C19-aaaa1111")] == list(range(winners[0] * 10, winners[0] * 10 + 4))
    assert case_store.verify_chain(s, "C19-aaaa1111") == (True, [])


def test_from_env_fails_closed_on_vercel_without_a_database(monkeypatch, tmp_path):
    monkeypatch.setenv("CASE_STORE_DIR", str(tmp_path))
    monkeypatch.setenv("VERCEL_ENV", "preview")
    with pytest.raises(case_store.StoreUnavailable):
        case_store.from_env()


def test_from_env_selects_the_file_store_by_default(monkeypatch, tmp_path):
    monkeypatch.setenv("CASE_STORE_DIR", str(tmp_path))
    s = case_store.from_env()
    assert isinstance(s, case_store.FileCaseStore) and isinstance(s, CaseStore)


def test_from_env_selects_postgres_when_a_database_url_is_set(monkeypatch, pg_scratch):
    import pg_store
    monkeypatch.setenv("DATABASE_URL", pg_scratch)
    s = case_store.from_env()
    assert isinstance(s, pg_store.PostgresCaseStore) and isinstance(s, CaseStore)
