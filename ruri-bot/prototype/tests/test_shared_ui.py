"""Shared screen helpers (demo hardening 02): marker tests, as the repo has no browser runner."""
import re


def _js(client):
    return client.get("/static/ruri.js").text


def test_shared_helpers_exist(client):
    js = _js(client)
    for marker in ("function watch(", "visibilityState", "function ask(", "showModal", "function notice("):
        assert marker in js, marker


def test_status_banner_checks_response_and_reports_offline(client):
    js = _js(client)
    body = js[js.index("function statusBanner"):js.index("function watch(")]
    assert "r.ok" in body
    assert "Could not reach the server. Check the connection, then reload." in body


def test_no_set_interval_and_no_inner_html(client):
    js = _js(client)
    assert "setInterval(" not in js
    assert "innerHTML" not in js


def test_css_has_dialog_notice_and_tablewrap(client):
    css = client.get("/static/ruri.css").text
    for marker in ("dialog#ruriAsk", "::backdrop", "#ruriNotice", "white-space:pre-line", ".tablewrap"):
        assert marker in css, marker
    assert re.search(r"\.tablewrap\s*\{[^}]*overflow-x:\s*auto", css)
