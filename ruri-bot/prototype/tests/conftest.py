import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import app  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture(autouse=True)
def _no_real_services(monkeypatch):
    for k in ("ANTHROPIC_API_KEY", "DEMO_OFFLINE", "VERCEL_ENV", "DATABASE_URL", "IP_HASH_SALT",
              "DEMO_PASSWORD", "LIVE_CAP_DAILY", "LIVE_CAP_HOURLY_PER_CLIENT",
              "SESSION_SECRET", "OFFICERS_FILE", "OFFICER_PASSWORD"):
        monkeypatch.delenv(k, raising=False)
    import caps
    caps.reset_memory()  # each test starts with an empty in-process usage counter


OFFICER_USER = "test.officer"
OFFICER_PW = "correct horse battery staple"
SESSION_SECRET_TEST = "test-session-secret-0123456789abcdef0123456789"


def officer_env(monkeypatch, tmp_path):
    """A session secret and one officer account in a file store (no database)."""
    import officers
    monkeypatch.setenv("SESSION_SECRET", SESSION_SECRET_TEST)
    path = tmp_path / "officers.json"
    monkeypatch.setenv("OFFICERS_FILE", str(path))
    officers.FileOfficerStore(path).add(OFFICER_USER, officers.hash_password(OFFICER_PW))


def sign_in_officer(client, username=OFFICER_USER, password=OFFICER_PW):
    return client.post("/login", data={"username": username, "password": password}, follow_redirects=False)


def vercel_officer(monkeypatch, client, salt=True):
    """Sets up a Vercel-style run and signs in as the test officer. The officer is added to the
    account store active right now (Postgres when DATABASE_URL is set; none without a database)."""
    import officers
    monkeypatch.setenv("VERCEL_ENV", "production")
    monkeypatch.setenv("SESSION_SECRET", SESSION_SECRET_TEST)
    if salt:
        monkeypatch.setenv("IP_HASH_SALT", "test-salt-not-secret")
    store = officers.from_env()
    if store is not None:
        store.add(OFFICER_USER, officers.hash_password(OFFICER_PW))
    return sign_in_officer(client)


@pytest.fixture
def client():
    with TestClient(app.app) as c:
        yield c


@pytest.fixture
def offline(monkeypatch):
    monkeypatch.setenv("DEMO_OFFLINE", "1")


@pytest.fixture(scope="session")
def pg_url(tmp_path_factory):
    """A Postgres server for store tests: TEST_DATABASE_URL if set (CI), else an embedded
    pgserver from requirements-dev when installed. Skips cleanly when neither is available."""
    import os
    url = os.environ.get("TEST_DATABASE_URL")
    if url:
        return url
    try:
        import pgserver
    except ImportError:
        pytest.skip("Postgres not available: set TEST_DATABASE_URL or install pgserver (requirements-dev)")
    try:
        srv = pgserver.get_server(tmp_path_factory.mktemp("pgdata"), cleanup_mode="stop")
    except Exception as e:  # platform without the embedded binaries
        pytest.skip(f"embedded Postgres failed to start: {e}")
    return srv.get_uri()


@pytest.fixture
def pg_scratch(pg_url):
    """A fresh, migrated schema on the test server; yields its connection string. Dropped after."""
    import pg_store
    url = pg_store.create_scratch_schema(pg_url, "test")
    pg_store.migrate(url)
    yield url
    pg_store.drop_scratch_schema(url)
