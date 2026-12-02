"""Eval case 33: the demo-hardening screens behave, not just contain their markers (test review of 2026-12-02).

tests/js/harness.js runs the page code from static/*.html and ruri.js in node against a fake DOM and fake timers:
the poller (hidden tab, backoff, no overlap), the in-page dialog, the demo-run marker and run filter, the loop
replay on the recorded C10 and C21 timelines, the open-Case poll and its stale-file gate, the decision words, and
the Borrower view's poll, busy guard and error text. No browser and no npm packages: only `node`.
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from conftest import officer_env, sign_in_officer

HARNESS = Path(__file__).parent / "js" / "harness.js"
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")


@pytest.fixture(scope="module")
def results(tmp_path_factory):
    mp = pytest.MonkeyPatch()
    tmp = tmp_path_factory.mktemp("js")
    import app
    from conftest import _no_real_services  # noqa: F401  (documented: the autouse fixture is function-scoped)
    from fastapi.testclient import TestClient
    mp.setenv("DEMO_OFFLINE", "1")
    mp.setenv("CASE_STORE_DIR", str(tmp / "cases"))
    mp.delattr(app._engine, "inst", raising=False)
    officer_env(mp, tmp)
    client = TestClient(app.app)
    try:
        assert sign_in_officer(client).status_code == 303
        fixtures = {}
        for sample in ("C10", "C21"):
            r = client.post("/v2/engine/cases", json={"sample_case": sample})
            assert r.status_code == 201, r.text[:300]
            ev = client.get(f"/v2/engine/cases/{r.json()['engine_case_id']}/events")
            assert ev.status_code == 200
            fixtures[sample] = ev.json()["events"]
    finally:
        mp.delattr(app._engine, "inst", raising=False)
        mp.undo()
    path = tmp / "fixtures.json"
    path.write_text(json.dumps(fixtures))
    out = subprocess.run(["node", str(HARNESS), str(path)], capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr[-1500:]
    return json.loads(out.stdout)


def test_the_harness_ran_its_checks(results):
    assert len(results) >= 30


def test_every_js_behaviour_check_passes(results):
    failed = [f"{r['name']}\n{r.get('error', '')}" for r in results if not r["ok"]]
    assert not failed, "\n\n".join(failed)
