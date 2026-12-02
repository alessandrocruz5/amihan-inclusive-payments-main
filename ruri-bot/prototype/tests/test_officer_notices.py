"""Eval case 27: officers get a facts-only Telegram notice when a borrower applies (ADR 0007, proposed;
CLAUDE.md Hard rules 2, 5, 8, 9).

One notice per new borrower application, sent by code (no model), to the configured officer chats
only. A retry or an officer-opened Case sends nothing. The text has no decision wording, masked
numbers, and never the borrower's own words. Every attempt is on the Case timeline, without the bot
token or chat IDs. A failed send never fails the application. Telegram is faked: nothing leaves.

Synthetic data only.
"""
import json

import pytest

import app
import notify

TOKEN = "123456:TEST-not-a-real-token"
CHATS = "111111111,222222222"
APPLY = "Gusto ko pong mag-apply ng agri loan. Account ko 1234-5678-9012 po."


class FakeTelegram:
    def __init__(self, fail=False):
        self.calls, self.fail = [], fail

    def __call__(self, url, payload, timeout):
        self.calls.append({"url": url, "payload": payload, "timeout": timeout})
        if self.fail:
            raise OSError("network down")
        return 200, {"ok": True, "result": {"message_id": len(self.calls)}}


@pytest.fixture
def setup(monkeypatch, tmp_path):
    monkeypatch.setenv("DEMO_OFFLINE", "1")
    monkeypatch.setenv("CASE_STORE_DIR", str(tmp_path))
    monkeypatch.setenv("TELEGRAM_NOTIFY_BOT_TOKEN", TOKEN)
    monkeypatch.setenv("TELEGRAM_NOTIFY_CHAT_IDS", CHATS)
    monkeypatch.setenv("RURIBOT_PUBLIC_URL", "https://ruribot.example.test")
    monkeypatch.delattr(app._engine, "inst", raising=False)
    fake = FakeTelegram()
    monkeypatch.setattr(notify, "_post", fake)
    yield fake
    monkeypatch.delattr(app._engine, "inst", raising=False)


def _apply(client, key=None, case="C10"):
    body = {"sample_case": case, "application_text": APPLY, "channel": "chat"}
    if key:
        body["retry_key"] = key
    r = client.post("/v2/engine/cases", json=body)
    assert r.status_code == 201, r.text[:300]
    return r.json()["engine_case_id"]


def _notices(case_id):
    return [e for e in app._engine()[0].events(case_id) if e.kind == "officer_notified"]


def test_a_borrower_application_sends_one_notice_to_each_officer_chat(setup, client):
    cid = _apply(client)
    assert sorted(c["payload"]["chat_id"] for c in setup.calls) == [111111111, 222222222]
    assert all(c["url"].endswith("/sendMessage") and c["timeout"] <= 5 for c in setup.calls)
    text = setup.calls[0]["payload"]["text"]
    assert cid in text and "https://ruribot.example.test" in text
    st = app._engine()[0].get(cid)
    assert st.applicant in text


def test_the_notice_is_facts_only_masked_and_without_the_borrowers_words(setup, client):
    from solution import DECISION_WORDS
    import masking
    _apply(client)
    text = setup.calls[0]["payload"]["text"]
    assert DECISION_WORDS.search(text) is None
    assert not masking.has_unmasked_number(text)
    assert "Gusto ko" not in text and "1234-5678" not in text, "the borrower's own text is never repeated"


def test_the_notice_lists_what_the_app_says_is_outstanding(setup, client):
    cid = _apply(client)
    eng = app._engine()[0]
    items, _ = eng.outstanding(eng.get(cid))
    text = setup.calls[0]["payload"]["text"]
    for it in items:
        assert it.key in text or it.key.replace("_", " ") in text


def test_every_attempt_is_on_the_case_timeline_without_secrets(setup, client):
    cid = _apply(client)
    evs = _notices(cid)
    assert len(evs) == 1
    p = evs[0].payload
    assert p["channel"] == "telegram" and p["recipients"] == 2 and p["delivered"] == 2 and p["error"] is None
    assert p["text"] == setup.calls[0]["payload"]["text"]
    dumped = json.dumps(p)
    assert TOKEN not in dumped and "111111111" not in dumped and "222222222" not in dumped


def test_a_retry_with_the_same_key_sends_nothing_more(setup, client):
    a = _apply(client, key="retry-key-0001")
    b = _apply(client, key="retry-key-0001")
    assert a == b
    assert len(setup.calls) == 2, "one notice per officer chat, once"
    assert len(_notices(a)) == 1


def test_an_officer_opened_case_sends_nothing(setup, client):
    r = client.post("/v2/engine/cases", json={"sample_case": "C10"})
    assert r.status_code == 201
    assert setup.calls == []
    assert _notices(r.json()["engine_case_id"]) == []


def test_a_failed_send_never_fails_the_application_and_is_logged(setup, client, monkeypatch):
    monkeypatch.setattr(notify, "_post", FakeTelegram(fail=True))
    cid = _apply(client)
    p = _notices(cid)[0].payload
    assert p["delivered"] == 0 and p["error"] and TOKEN not in p["error"]


def test_without_settings_nothing_is_sent(setup, client, monkeypatch):
    monkeypatch.delenv("TELEGRAM_NOTIFY_BOT_TOKEN")
    cid = _apply(client)
    assert setup.calls == []
    assert _notices(cid) == []


@pytest.mark.parametrize("chats", ["@someone", "111, abc", "", "1;2"])
def test_only_numeric_chat_ids_are_accepted(chats, monkeypatch):
    monkeypatch.setenv("TELEGRAM_NOTIFY_BOT_TOKEN", TOKEN)
    monkeypatch.setenv("TELEGRAM_NOTIFY_CHAT_IDS", chats)
    assert notify.Notifier.from_env() is None


def test_the_api_base_must_be_https_except_locally(monkeypatch):
    monkeypatch.setenv("TELEGRAM_NOTIFY_BOT_TOKEN", TOKEN)
    monkeypatch.setenv("TELEGRAM_NOTIFY_CHAT_IDS", CHATS)
    monkeypatch.setenv("TELEGRAM_API_BASE", "http://evil.example.com")
    assert notify.Notifier.from_env() is None
    monkeypatch.setenv("TELEGRAM_API_BASE", "http://127.0.0.1:9999")
    assert notify.Notifier.from_env() is not None


def test_a_notice_with_decision_wording_is_not_sent(setup, monkeypatch):
    n = notify.Notifier.from_env()
    sent = n.send("Case C10-x is approved")
    assert sent.delivered == 0 and sent.error and "decision wording" in sent.error
    assert setup.calls == []
