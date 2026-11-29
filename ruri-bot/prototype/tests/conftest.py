import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import app  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture(autouse=True)
def _no_real_services(monkeypatch):
    for k in ("ANTHROPIC_API_KEY", "DEMO_OFFLINE", "VERCEL_ENV", "DATABASE_URL", "IP_HASH_SALT",
              "DEMO_PASSWORD"):
        monkeypatch.delenv(k, raising=False)


@pytest.fixture
def client():
    with TestClient(app.app) as c:
        yield c


@pytest.fixture
def offline(monkeypatch):
    monkeypatch.setenv("DEMO_OFFLINE", "1")
