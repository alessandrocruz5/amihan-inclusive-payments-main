"""Chat plan v1 (docs/plans/2026-12-02-borrower-chat-voice): the Borrower view is one chat.

B1 one chat with a pinned summary; B2 photos from the chat through the same route and the same
synthetic acknowledgement; B3 tap replies; B4/B5 Listen reads aloud on the phone only, and hides
when the phone has no voice for the language; B10 supervised-autonomy parts still on the page.
The page is checked as served; reading aloud itself was checked in a browser (it needs a phone's voices).
"""
import re


def _page(client):
    r = client.get("/borrower")
    assert r.status_code == 200
    return r.text


def test_b1_one_chat_with_the_summary_pinned_and_no_separate_cards(client):
    page = _page(client)
    for marker in ('id="statusCard"', 'class="summary status"', 'id="sumToggle"', 'aria-controls="sumList"',
                   'id="checklist"', 'id="chat"', 'id="replyBox"'):
        assert marker in page, marker
    case_box = page[page.index('id="caseBox"'):page.index('<details class="presenter"')]
    assert case_box.count('<section class="card') == 1  # the chat is the only card; the old papers and photo cards are gone


def test_b2_photos_go_from_the_chat_through_the_same_route_with_the_same_acknowledgement(client):
    page = _page(client)
    composer = page[page.index('id="replyBox"'):]
    for marker in ('id="visitFiles"', 'id="attachBtn"', 'for="visitFiles"', 'id="visitAck"', "synthetic test documents only",
                   "Anthropic's Claude API", 'id="sendVisit"'):
        assert marker in composer, marker
    assert "/documents" in page and "addAck(fd, $('visitAck'))" in page


def test_b3_tap_replies_come_before_the_text_box(client):
    page = _page(client)
    assert page.index('id="replySamples"') < page.index('id="replyText"')


def test_b4_b5_listen_uses_only_voices_on_the_phone_and_hides_without_one(client):
    page = _page(client)
    assert "speechSynthesis" in page and "v.localService" in page          # on-phone voices only: nothing sent to be spoken
    assert re.search(r"btn\.hidden = !v;", page)                           # no voice for the language: no button
    assert "getUserMedia" not in page  # the page never records raw audio; talk-to-reply (v2) is tested in test_voice_and_translation.py
    for lang in ("en: ['en']", "tl: ['fil', 'tl']", "ceb: ['ceb']", "ilo: ['ilo']", "hil: ['hil']"):
        assert lang in page, lang
    for word in ("listen: 'Listen'", "listen: 'Pakinggan'", "listen: 'Paminawa'"):
        assert word in page, word


def test_b10_supervised_autonomy_parts_stay_on_the_chat_page(client):
    page = _page(client)
    for marker in ('id="stopMessages"', 'data-t="hoursNote"', "phoneNote(", "follow_ups"):
        assert marker in page, marker


def test_the_chat_opens_with_one_tap_to_apply_and_the_borrower_picker_is_for_the_presenter(client):
    page = _page(client)
    start = page[page.index('id="empty"'):page.index('id="caseBox"')]
    assert 'id="startApply"' in start and 'id="startChat"' in start and 'id="applyText"' in start
    for gone in ('id="applyLangs"', 'data-t="step1"', 'id="applyWho"'):   # no form, no list of borrowers
        assert gone not in start, gone
    presenter = page[page.index('<details class="presenter"'):]
    assert 'id="applyWho"' in presenter and "Synthetic borrowers only" in presenter
    for words in ("startApplyBtn: 'I want to apply for a farm loan'", "startApplyBtn: 'Gusto kong mag-apply ng pautang pansakahan'",
                  "startApplyBtn: 'Gusto ko mo-apply og pautang sa uma'"):
        assert words in page, words


def test_starting_with_the_tap_logs_the_borrowers_words_as_written(client, monkeypatch, tmp_path):
    import app
    monkeypatch.setenv("DEMO_OFFLINE", "1")
    monkeypatch.setenv("CASE_STORE_DIR", str(tmp_path))
    monkeypatch.delattr(app._engine, "inst", raising=False)
    words = "Magandang araw po. Gusto ko pong mag-apply ng pautang pansakahan."
    r = client.post("/v2/engine/cases", json={"sample_case": "C07", "application_text": words, "channel": "chat"})
    assert r.status_code == 201 and r.json()["application"]["text"] == words
    monkeypatch.delattr(app._engine, "inst", raising=False)


def test_the_presenter_can_check_what_this_phone_supports_without_recording(client):
    page = _page(client)
    box = page[page.index('<details class="presenter"'):]
    assert 'id="phoneCheckBtn"' in box and "Nothing is recorded and nothing is sent." in box
    check = page[page.index("$('phoneCheckBtn').onclick"):page.index("// a follow-up that left the app")]
    assert "SR.available" in check and "localService" in check
    assert ".start(" not in check and "getUserMedia" not in check   # it reads capabilities, never listens


# Eval case 32 (plan 2026-12-02-demo-hardening, prompt 06): the Borrower view refreshes on its own,
# asks in the page instead of a native dialog, and its refresh never writes to the Case.
def test_eval32_borrower_page_polls_asks_in_page_and_has_no_native_dialog(client):
    page = _page(client)
    for marker in ("watch(", "ask(", "newMessage", "stopYes", "stopNo", "somethingWrong"):
        assert marker in page, marker
    assert "confirm(" not in page


def test_eval32_borrower_refresh_reads_write_nothing(monkeypatch, tmp_path, client):
    from conftest import officer_env, sign_in_officer
    monkeypatch.setenv("DEMO_OFFLINE", "1")
    officer_env(monkeypatch, tmp_path)
    r = client.post("/v2/engine/cases", json={"sample_case": "C10"})
    assert r.status_code == 201, r.text[:300]
    cid = r.json()["engine_case_id"]
    for _ in range(5):  # anonymous, as the Borrower view polls
        assert client.get(f"/v2/engine/cases/{cid}").status_code == 200
    sign_in_officer(client)
    before = client.get(f"/v2/engine/cases/{cid}/events").json()["total"]
    for _ in range(5):
        assert client.get(f"/v2/engine/cases/{cid}").status_code == 200
    after = client.get(f"/v2/engine/cases/{cid}/events").json()["total"]
    assert after == before
