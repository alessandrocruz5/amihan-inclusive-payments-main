"""Eval case 17: core-banking records come from Postgres and match the synthetic file exactly
(CLAUDE.md Hard rules 6, 7, 11).

With DATABASE_URL set, CoreBanking reads the seeded tables. The records must equal the synthetic
file, lookups stay exact by ID, an unseeded database refuses instead of guessing, and seeding twice
changes nothing. Synthetic data only.
"""
import pytest

import lookup
import core_seed
from lookup import CoreBanking, CoreBankingUnavailable


@pytest.fixture
def seeded_url(pg_scratch):
    core_seed.seed(pg_scratch)
    return pg_scratch


def test_postgres_records_equal_the_synthetic_file(seeded_url):
    file_bank = CoreBanking()
    db_bank = CoreBanking.from_postgres(seeded_url)
    assert db_bank.as_of == file_bank.as_of
    assert db_bank._borrowers == file_bank._borrowers
    assert db_bank._applications == file_bank._applications
    assert db_bank._deposits == file_bank._deposits
    assert db_bank._loans == file_bank._loans


def test_lookups_stay_exact_by_id(seeded_url):
    db_bank = CoreBanking.from_postgres(seeded_url)
    known = next(iter(db_bank._borrowers))
    hit = db_bank.borrower(known)
    assert hit.found and hit.record.borrower_id == known and hit.citations == (known,)
    for near in (known.lower(), f" {known} ", known[:-1]):
        miss = db_bank.borrower(near)
        assert miss.found is False and miss.record is None, f"{near!r} must not match"


def test_an_unseeded_database_refuses_rather_than_guessing(pg_scratch):
    with pytest.raises(CoreBankingUnavailable):
        CoreBanking.from_postgres(pg_scratch)


def test_seeding_twice_changes_nothing(seeded_url):
    before = CoreBanking.from_postgres(seeded_url)._borrowers
    core_seed.seed(seeded_url)
    assert CoreBanking.from_postgres(seeded_url)._borrowers == before


def test_database_url_alone_keeps_the_file(seeded_url, monkeypatch):
    """A live deployment already has DATABASE_URL for its Case store: that alone must not switch
    core banking to Postgres, so merging this change cannot break a deployment that is not seeded."""
    monkeypatch.setenv("DATABASE_URL", seeded_url)
    monkeypatch.delenv("CORE_BANKING_SOURCE", raising=False)
    monkeypatch.setattr(lookup, "_bank", None)
    assert lookup.core_banking().source == "core_banking.json"
    monkeypatch.setattr(lookup, "_bank", None)


def test_the_flag_selects_postgres(seeded_url, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", seeded_url)
    monkeypatch.setenv("CORE_BANKING_SOURCE", "postgres")
    monkeypatch.setattr(lookup, "_bank", None)
    assert lookup.core_banking().source == "core_banking (postgres)"
    monkeypatch.setattr(lookup, "_bank", None)


@pytest.mark.parametrize("env", [{"CORE_BANKING_SOURCE": "postgres"}, {"CORE_BANKING_SOURCE": "sheets"}])
def test_a_bad_setting_refuses(env, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(lookup, "_bank", None)
    with pytest.raises(CoreBankingUnavailable):
        lookup.core_banking()
    monkeypatch.setattr(lookup, "_bank", None)
