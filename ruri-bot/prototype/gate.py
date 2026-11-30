"""Shared-password gate for the live demo (ADR 0002).

The password lives in the DEMO_PASSWORD environment secret. Signing in exchanges it for a
signed, HTTP-only, same-site session cookie that lasts one working day. The signing key is
derived from the password, so rotating the secret invalidates every existing session.

Locally, with no password and no VERCEL_ENV, the gate is off and the app behaves as before.
On Vercel a missing password fails closed: gated routes stay shut and no password works.
"""
import hashlib
import hmac
import os
import time

from fastapi import APIRouter, Form
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse

COOKIE = "ruri_session"
SESSION_SECONDS = 10 * 3600  # one working day
OPEN_PATHS = {"/login", "/healthz"}
OPEN_GET_PATHS = {"/static/ruri.css"}  # the sign-in page's stylesheet: no data, nothing else under /static
PAGE_PATHS = {"/", "/borrower"}  # the officer screen and the simulated Borrower view

router = APIRouter()


def password() -> str:
    return os.environ.get("DEMO_PASSWORD", "")


def enabled() -> bool:
    return bool(password() or os.environ.get("VERCEL_ENV"))


def _sign(expires: int, pw: str) -> str:
    key = hashlib.sha256(b"ruri-session-v1\0" + pw.encode()).digest()
    return hmac.new(key, str(expires).encode(), hashlib.sha256).hexdigest()


def make_token(now: float | None = None) -> str:
    expires = int(now if now is not None else time.time()) + SESSION_SECONDS
    return f"{expires}.{_sign(expires, password())}"


def valid_token(token: str | None, now: float | None = None) -> bool:
    pw = password()
    if not pw or not token or "." not in token:
        return False
    expires, _, sig = token.partition(".")
    if not expires.isdigit():
        return False
    if int(expires) <= (now if now is not None else time.time()):
        return False
    return hmac.compare_digest(sig, _sign(int(expires), pw))


def _secure(request: Request) -> bool:
    return (request.url.scheme == "https" or bool(os.environ.get("VERCEL_ENV"))
            or request.headers.get("x-forwarded-proto") == "https")


WRONG = "That password is not right. Check it with the demo team and try again."

# Styled by the shared stylesheet (DESIGN.md), the one static file open before sign-in. Only
# what is particular to this page is inline.
PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sign in · RuriBot demo</title>
<link rel="stylesheet" href="/static/ruri.css">
<style>
main.signin{max-width:26rem;margin-top:8vh}
main.signin form{background:var(--paper);border-radius:var(--r-lg);box-shadow:var(--shadow);padding:22px 24px}
main.signin button{width:100%;justify-content:center;margin-top:14px}
main.signin .err{border:1px solid var(--red-ink);border-radius:var(--r-sm);background:var(--red-wash);padding:12px 16px;margin:0 0 20px}
</style></head><body>
<header class="band"><div class="in"><span class="mark">RuriBot</span></div></header>
<main class="signin">
<h1>Sign in to the demo</h1>
<p class="lede">Synthetic data only. Enter the shared demo password from the demo team.</p>
{message}
<form method="post" action="/login">
<label for="password">Password</label>
<input id="password" name="password" type="password" autocomplete="current-password" required autofocus>
<button type="submit">Sign in</button>
</form></main></body></html>"""


def page(message: str = "", status: int = 200) -> HTMLResponse:
    msg = f'<p class="err" role="alert">{message}</p>' if message else ""
    return HTMLResponse(PAGE.replace("{message}", msg), status_code=status)


def password_ok(given: str) -> bool:
    pw = password()
    # Compare digests so the comparison is constant-time regardless of length.
    same = hmac.compare_digest(hashlib.sha256(given.encode()).digest(),
                               hashlib.sha256(pw.encode()).digest())
    return bool(pw) and same


@router.get("/healthz")
def healthz():
    return {"ok": True}


@router.get("/login")
def login_page():
    return page()


@router.post("/login")
def login(request: Request, password_: str = Form("", alias="password")):
    if not password_ok(password_):
        return page(WRONG, status=401)
    resp = RedirectResponse("/", status_code=303)
    resp.set_cookie(COOKIE, make_token(), max_age=SESSION_SECONDS, path="/",
                    httponly=True, samesite="lax", secure=_secure(request))
    return resp


async def middleware(request: Request, call_next):
    if not enabled() or request.url.path in OPEN_PATHS or (
            request.method in ("GET", "HEAD") and request.url.path in OPEN_GET_PATHS):
        return await call_next(request)
    if valid_token(request.cookies.get(COOKIE)):
        return await call_next(request)
    wants_page = request.method == "GET" and (
        request.url.path in PAGE_PATHS or "text/html" in request.headers.get("accept", ""))
    if wants_page:
        return RedirectResponse("/login", status_code=303)
    return JSONResponse(status_code=401, content={"detail": "Sign in to use the demo."})
