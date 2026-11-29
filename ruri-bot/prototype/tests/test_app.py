"""Offline baseline: pins the v1 /check behaviour on the six-document sample set."""
import json

import pytest

import app

EXPECTED = json.loads((app.SAMPLES / "expected.json").read_text())


def test_sample_set_offline(client, offline):
    r = client.post("/check", data={"applicant": EXPECTED["applicant"], "use_samples": "1"})
    assert r.status_code == 200
    body = r.json()
    assert {i["id"]: i["status"] for i in body["items"]} == EXPECTED["status"]
    assert sorted(body["unrecognised"]) == sorted(EXPECTED["unrecognised"])


def test_blank_applicant_400(client, offline):
    r = client.post("/check", data={"applicant": "  ", "use_samples": "1"})
    assert r.status_code == 400


def test_no_files_400(client, offline):
    r = client.post("/check", data={"applicant": "Juan Dela Cruz"})
    assert r.status_code == 400


def test_mode_none_503(client):
    r = client.post("/check", data={"applicant": "Juan Dela Cruz", "use_samples": "1"})
    assert r.status_code == 503


def test_unsupported_file_flagged(client, offline):
    r = client.post("/check", data={"applicant": "Juan Dela Cruz", "synthetic_ack": "1"},
                    files=[("files", ("note.txt", b"hello", "text/plain"))])
    assert r.status_code == 200
    doc = r.json()["documents"]["note.txt"]
    assert doc["legible"] is False
    assert "unsupported file type" in doc["legibility_note"]


def test_status_offline(client, offline):
    body = client.get("/status").json()
    assert body["mode"] == "offline"
    assert body["samples"] == sorted(p.name for p in app.SAMPLES.glob("*.png"))
    assert len(body["samples"]) == 6


@pytest.mark.parametrize("applicant,on_doc,ok", [
    ("Juan M. Dela Cruz", "DELA CRUZ, JUAN M.", True),
    ("Juan M. Dela Cruz", "Juan Dela Cruz", True),
    ("José Rizal", "Jose Rizal", True),
    ("Juan M. Dela Cruz", "Jose M. Dela Cruz", False),
    ("Juan Dela Cruz", None, False),
])
def test_names_match(applicant, on_doc, ok):
    assert app.names_match(applicant, on_doc) is ok
