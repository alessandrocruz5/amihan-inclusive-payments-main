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
    case_box = page[page.index('id="caseBox"'):page.index('<details class="presenter">')]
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
