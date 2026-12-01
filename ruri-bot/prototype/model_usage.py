"""Live model calls: the one place that makes a model call count, records what it used and what it cost.

Every live Claude call (app.read_live for v1, process.read_live, solution.claude_rewrite,
replies.claude_read) goes through live_call(): it reserves the call under the caps (caps.take),
makes it, and records its usage (record). A call the caps refuse is not made and is noted as a
refusal. Inside a meter() block (the Case engine opens one for each operation on a Case, the
stateless /v2/cases routes one per request) the calls and refusals are collected, so each lands on
its Case timeline: a "model_call" event (tokens and estimated cost) or a "live_call_refused" event.
Sidecar reads, reused extractions, template messages and keyword readings make no model call and
cost nothing.

Prices: PRICES below, USD per million tokens, Anthropic first-party API rates (Claude API skill
table cached 2026-11-03). Override or add models without a code change with MODEL_PRICES_JSON, e.g.
  MODEL_PRICES_JSON='{"claude-haiku-5-5": {"input": 0.1, "output": 0.5, "cache_write": 0.125, "cache_read": 0.01}}'
A model with no price records its tokens and cost_usd null (never a guessed price).
"""
from __future__ import annotations

import contextlib
import contextvars
import json
import os
from dataclasses import dataclass, field
from typing import Any, Callable, Iterator, Optional, TypeVar

import caps

T = TypeVar("T")

# ---------- PRICES: USD per million tokens (edit here, or override with MODEL_PRICES_JSON) ----------
# cache_write is the 5-minute TTL rate (1.25x input). Haiku 5.5's rates are for prompts of up to
# 100K tokens; above that it bills $0.50 / $2.50 ("long_context").
PRICES: dict[str, dict[str, Any]] = {
    "claude-haiku-5-5": {"input": 0.10, "output": 0.50, "cache_write": 0.125, "cache_read": 0.01,
                         "long_context": {"above_input_tokens": 100_000, "input": 0.50, "output": 2.50}},
    "claude-sonnet-5-5": {"input": 2.00, "output": 10.00, "cache_write": 2.50, "cache_read": 0.10},
    "claude-opus-5-5": {"input": 4.00, "output": 20.00, "cache_write": 5.00, "cache_read": 0.20},
    "claude-haiku-4-5": {"input": 1.00, "output": 5.00, "cache_write": 1.25, "cache_read": 0.10},
}
PRICES_ENV = "MODEL_PRICES_JSON"

TOKEN_FIELDS = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
# call name -> (actor that writes its model_call event, the step that made the call)
CALLS = {"read_document_v1": ("process", "app.read_live"),
         "read_document": ("process", "process.read_live"),
         "rewrite_borrower_message": ("solution", "solution.claude_rewrite"),
         "interpret_reply": ("process", "replies.claude_read"),
         "translate_reply": ("process", "translate.claude_translate")}


def prices() -> dict[str, dict[str, Any]]:
    """PRICES with MODEL_PRICES_JSON applied on top (read at call time). A malformed override is
    ignored rather than guessed at."""
    out = {k: dict(v) for k, v in PRICES.items()}
    raw = os.environ.get(PRICES_ENV)
    if raw:
        try:
            extra = json.loads(raw)
            if isinstance(extra, dict):
                out.update({k: dict(v) for k, v in extra.items() if isinstance(v, dict)})
        except ValueError:
            pass
    return out


def estimate_cost_usd(model: str, tokens: dict[str, int]) -> Optional[float]:
    p = prices().get(model)
    if not p:
        return None
    try:
        inp, outp = float(p["input"]), float(p["output"])
        lc = p.get("long_context")
        prompt = tokens["input_tokens"] + tokens["cache_creation_input_tokens"] + tokens["cache_read_input_tokens"]
        if lc and prompt > lc["above_input_tokens"]:
            inp, outp = float(lc["input"]), float(lc["output"])
        cost = (tokens["input_tokens"] * inp + tokens["output_tokens"] * outp
                + tokens["cache_creation_input_tokens"] * float(p.get("cache_write", inp * 1.25))
                + tokens["cache_read_input_tokens"] * float(p.get("cache_read", inp * 0.1))) / 1_000_000
    except (KeyError, TypeError, ValueError):
        return None
    return round(cost, 8)


# ---------- recording ----------

REFUSAL_REASONS = {caps.CapExceeded: "cap_exceeded", caps.CapsUnavailable: "caps_unavailable"}


@dataclass
class Meter:
    calls: list[dict] = field(default_factory=list)      # usage records, one per call made
    refusals: list[dict] = field(default_factory=list)   # calls the caps refused (not made)
    listener: Optional[Callable[[str, dict], None]] = None  # ("model_call" | "live_call_refused", record)

    def add(self, kind: str, rec: dict) -> None:
        (self.calls if kind == "model_call" else self.refusals).append(rec)
        if self.listener is not None:
            self.listener(kind, rec)


_sink: contextvars.ContextVar[Optional[Meter]] = contextvars.ContextVar("model_usage_sink", default=None)


@contextlib.contextmanager
def meter(listener: Optional[Callable[[str, dict], None]] = None) -> Iterator[Meter]:
    """Collect the live calls made (and refused) inside this block: this request's context, and
    worker threads started with a copy of it. `listener(kind, record)` also sees each as it happens."""
    m = Meter(listener=listener)
    token = _sink.set(m)
    try:
        yield m
    finally:
        _sink.reset(token)


def refusal(call: str, exc: Exception, calls_needed: int = 1) -> dict:
    """A refused live call as recorded on a Case timeline: no names, files or document content."""
    reason = next((r for cls, r in REFUSAL_REASONS.items() if isinstance(exc, cls)), "caps_unavailable")
    return {"call": call, "reason": reason, "calls_needed": calls_needed, "detail": str(exc)[:300]}


def live_call(call: str, model: str, make: Callable[[], T]) -> T:
    """The one way to make a live model call: reserve it under the caps, make it, record its usage.
    If the caps refuse it (CapExceeded / CapsUnavailable) no call is made, the refusal is noted for
    the enclosing meter() and the error is raised for the caller to fall back."""
    if call not in CALLS:
        raise ValueError(f"unknown model call {call!r}")
    try:
        caps.take()
    except (caps.CapExceeded, caps.CapsUnavailable) as e:
        sink = _sink.get()
        if sink is not None:
            sink.add("live_call_refused", refusal(call, e))
        raise
    try:
        resp = make()
    except Exception as e:
        record_failure(call, model, e)  # reserved and attempted: it belongs on the Case timeline
        raise
    record(call, model, resp)  # billed even when the model then declines or the output is unusable
    return resp


def record_failure(call: str, model: str, exc: Exception) -> dict:
    """Report a live model call that was reserved and attempted but raised (API error, timeout).
    Zero tokens and cost; only the error class is kept, never its message (it can carry detail
    from the provider)."""
    rec = {"call": call, "model": model, **{f: 0 for f in TOKEN_FIELDS}, "cost_usd": 0.0,
           "failed": type(exc).__name__}
    sink = _sink.get()
    if sink is not None:
        sink.add("model_call", rec)
    return rec


def record(call: str, model: str, resp: Any) -> dict:
    """Report one live model call from its response. Returns the usage record (also collected by
    the enclosing meter(), if any). Never raises: a response without usage records zeros."""
    if call not in CALLS:
        raise ValueError(f"unknown model call {call!r}")
    usage = getattr(resp, "usage", None)
    tokens = {}
    for f in TOKEN_FIELDS:
        v = getattr(usage, f, None)
        tokens[f] = int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else 0
    m = getattr(resp, "model", None)
    model = m if isinstance(m, str) and m else model
    rec = {"call": call, "model": model, **tokens, "cost_usd": estimate_cost_usd(model, tokens)}
    sink = _sink.get()
    if sink is not None:
        sink.add("model_call", rec)
    return rec
