"""Live model calls: the one place that knows a model call happened, what it used and what it cost.

Every live Claude call (process.read_live, solution.claude_rewrite, replies.claude_read) reports
its response here with record(). Inside a meter() block (the Case engine opens one for each
operation on a Case) the calls are collected, and the engine writes one "model_call" event per
call to the Case timeline: tokens and estimated cost. Sidecar reads, reused extractions, template
messages and keyword readings make no model call and cost nothing.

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
from typing import Any, Iterator, Optional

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
CALLS = {"read_document": ("process", "process.read_live"),
         "rewrite_borrower_message": ("solution", "solution.claude_rewrite"),
         "interpret_reply": ("process", "replies.claude_read")}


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

_sink: contextvars.ContextVar[Optional[list]] = contextvars.ContextVar("model_usage_sink", default=None)


@contextlib.contextmanager
def meter() -> Iterator[list[dict]]:
    """Collect the live calls made inside this block (this thread / task only)."""
    calls: list[dict] = []
    token = _sink.set(calls)
    try:
        yield calls
    finally:
        _sink.reset(token)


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
        sink.append(rec)
    return rec
