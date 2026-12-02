"""Migration runner: ordered SQL files, applied once each, recorded in schema_migrations."""
import psycopg

import pg_store


def _applied(url):
    with psycopg.connect(url) as c:
        return [r[0] for r in c.execute("SELECT version FROM schema_migrations ORDER BY version")]


def test_migrate_applies_each_migration_once_and_records_it(pg_url):
    url = pg_store.create_scratch_schema(pg_url, "mig")
    try:
        first = pg_store.migrate(url)
        assert first and first == sorted(first)
        assert _applied(url) == first
        assert pg_store.migrate(url) == []  # nothing left to apply
        assert _applied(url) == first
        s = pg_store.PostgresCaseStore(url)  # the migrated schema is usable by the store
        s.create("C01-mig00001", {"sample_case": "C01"})
        assert s.list_case_ids() == ["C01-mig00001"]
    finally:
        pg_store.drop_scratch_schema(url)


def test_autonomy_settings_live_in_postgres_and_the_latest_wins(pg_url):
    import supervision
    url = pg_store.create_scratch_schema(pg_url, "aut")
    try:
        pg_store.migrate(url)
        s = supervision.PostgresSettings(url)
        assert s.mode_for("C07-abc") == "manual"  # the policy default
        s.set("all", "supervised", "test.officer", "pilot")
        s.set("C07-abc", "manual", "test.officer", "this borrower asked for calls only")
        assert s.mode_for("C07-abc") == "manual" and s.mode_for("C08-abc") == "supervised"
        assert s.entries()[-1]["officer"] == "test.officer"
    finally:
        pg_store.drop_scratch_schema(url)
