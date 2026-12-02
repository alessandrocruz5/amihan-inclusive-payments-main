"""Lookup layer for the Loan File Assembly Agent.

Two kinds of lookup, kept apart on purpose (CLAUDE.md guardrail 3):

  Core banking  EXACT lookups by ID only (borrower_id, application_id). No fuzzy or name
                matching, no trimming or case-folding. A miss returns found=False with no
                records: nothing is ever filled in or guessed.
  Policy        exact lookup by clause_id or rule id, plus a keyword search over rule labels
                for "which rules are about X" questions.

Every result carries `citations`: the record IDs or clause IDs it came from. Every call can
append an event to a case timeline (guardrail 5). Nothing here approves, declines or scores:
the financial summary reports observed figures with the record IDs behind them.

Data source today: samples_20/core_banking.json (SYNTHETIC). Swap CoreBanking's loader for a
real core-banking API later; the result types stay the same.

    .venv/Scripts/python lookup.py CIF-10001      # print one borrower's lookups as JSON
"""
from __future__ import annotations

import copy
import hashlib
import os
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal, Optional

if __name__ == "__main__":  # run as a script: make sure we are inside the project venv
    import _venv
    _venv.ensure()

import yaml  # noqa: E402
from pydantic import BaseModel, ConfigDict

BASE = Path(__file__).parent
CORE_BANKING_FILE = BASE / "samples_20" / "core_banking.json"
POLICY_FILE = BASE / "policy.yaml"
PH_TZ = timezone(timedelta(hours=8))  # PH has no DST


# ---------- typed records (mirror core_banking.json exactly; unknown fields are rejected) ----------

class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class BorrowerRecord(_Strict):
    borrower_id: str
    full_name: str
    birth_date: date
    address: str
    preferred_language: Literal["en", "tl", "ceb", "ilo", "hil", "taglish"]
    member_since: date
    status: str
    deposit_account_id: str


class DepositRecord(_Strict):
    deposit_id: str
    borrower_id: str
    account_id: str
    month: str  # YYYY-MM
    inflow: float
    outflow: float
    ending_balance: float
    txn_count: int


class LoanRecord(_Strict):
    loan_id: str
    borrower_id: str
    product: str
    principal: float
    released: date
    maturity: date
    status: Literal["paid", "active"]
    max_days_past_due: int
    current_days_past_due: int


class ApplicationRecord(_Strict):
    application_id: str
    borrower_id: str
    product: str
    requested_amount: float
    term_months: int
    channel: str
    submitted: date


class PolicyRule(_Strict):
    clause_id: str
    rule_id: str
    section: Literal["checklist", "cross_document", "tamper", "core_banking"]
    label: str
    params: dict[str, Any]  # every other key from policy.yaml, unchanged


# ---------- lookup results ----------

class FinancialSummary(_Strict):
    """Observed figures only, each traceable to `citations`. Evidence for the officer, not a score."""
    window_months: int
    months_on_record: int
    months_with_inflow: int
    avg_monthly_inflow: Optional[float]  # None when there are no deposit months
    total_inflow: float
    active_loans: int
    paid_loans: int
    max_current_days_past_due: int
    citations: tuple[str, ...]


class LookupResult(_Strict):
    tool: str
    query: dict[str, Any]
    found: bool
    source: str
    citations: tuple[str, ...] = ()


class CoreBankingUnavailable(RuntimeError):
    """The core-banking records in Postgres are missing or not seeded: nothing is looked up or guessed."""


class BorrowerLookup(LookupResult):
    record: Optional[BorrowerRecord] = None


class ApplicationLookup(LookupResult):
    record: Optional[ApplicationRecord] = None


class FinancialHistoryLookup(LookupResult):
    deposits: tuple[DepositRecord, ...] = ()
    loans: tuple[LoanRecord, ...] = ()
    summary: Optional[FinancialSummary] = None


class PolicyLookup(LookupResult):
    policy_version: int
    policy_sha256: str
    rules: tuple[PolicyRule, ...] = ()


# ---------- case timeline (append-only) ----------

class TimelineEvent(_Strict):
    seq: int
    at: str  # ISO timestamp, PH time
    case_id: Optional[str]
    actor: str
    step: str
    inputs: dict[str, Any]
    outputs: dict[str, Any]


class Timeline:
    """Append-only event log for one case. Day 5's case engine persists it."""

    def __init__(self, case_id: Optional[str] = None):
        self.case_id = case_id
        self._events: list[TimelineEvent] = []

    def log(self, actor: str, step: str, inputs: dict, outputs: dict) -> TimelineEvent:
        ev = TimelineEvent(seq=len(self._events) + 1, at=datetime.now(PH_TZ).isoformat(timespec="seconds"),
                           case_id=self.case_id, actor=actor, step=step,
                           inputs=copy.deepcopy(inputs), outputs=copy.deepcopy(outputs))
        self._events.append(ev)
        return ev

    @property
    def events(self) -> tuple[TimelineEvent, ...]:
        return tuple(self._events)


def _log(timeline: Optional[Timeline], result: LookupResult) -> None:
    if timeline is not None:
        timeline.log("lookup", result.tool, result.query,
                     {"found": result.found, "source": result.source, "citations": list(result.citations)})


def _require_id(name: str, value: Any) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{name} must be a non-empty string, got {value!r}")
    return value


# ---------- core banking (exact) ----------

class CoreBanking:
    """Exact-ID lookups over a core-banking snapshot. Read-only."""

    def __init__(self, path: Path = CORE_BANKING_FILE):
        raw = json.loads(Path(path).read_text())
        self.source = Path(path).name
        self.as_of = date.fromisoformat(raw["as_of"])
        self._borrowers = self._index(raw["borrowers"], BorrowerRecord, "borrower_id")
        self._applications = self._index(raw["applications"], ApplicationRecord, "application_id")
        self._deposits = self._index(raw["deposits"], DepositRecord, "deposit_id")
        self._loans = self._index(raw["loans"], LoanRecord, "loan_id")

    @classmethod
    def from_postgres(cls, url: str) -> "CoreBanking":
        """The same records, read from the seeded core-banking tables (migration 0004, seeded by
        core_seed.py). Refuses (CoreBankingUnavailable) rather than fall back when they are not there."""
        import psycopg
        bank = cls.__new__(cls)
        try:
            with psycopg.connect(url, connect_timeout=10) as c:
                meta = dict(c.execute("SELECT key, value FROM core_meta").fetchall())
                if "as_of" not in meta:
                    raise CoreBankingUnavailable("core-banking tables are not seeded: run core_seed.py on DATABASE_URL")
                rows = {t: [r[0] for r in c.execute(f"SELECT body FROM {t}")]
                        for t in ("core_borrowers", "core_applications", "core_deposits", "core_loans")}
        except psycopg.errors.UndefinedTable as e:
            raise CoreBankingUnavailable("core-banking tables are missing: run pg_store.py migrate") from e
        bank.source = "core_banking (postgres)"
        bank.as_of = date.fromisoformat(meta["as_of"])
        bank._borrowers = cls._index(rows["core_borrowers"], BorrowerRecord, "borrower_id")
        bank._applications = cls._index(rows["core_applications"], ApplicationRecord, "application_id")
        bank._deposits = cls._index(rows["core_deposits"], DepositRecord, "deposit_id")
        bank._loans = cls._index(rows["core_loans"], LoanRecord, "loan_id")
        return bank

    @staticmethod
    def _index(rows, model, key):
        out = {}
        for row in rows:
            rec = model.model_validate(row)
            k = getattr(rec, key)
            if k in out:
                raise ValueError(f"duplicate {key} {k} in core-banking data")
            out[k] = rec
        return out

    def borrower(self, borrower_id: str, timeline: Optional[Timeline] = None) -> BorrowerLookup:
        _require_id("borrower_id", borrower_id)
        rec = self._borrowers.get(borrower_id)
        res = BorrowerLookup(tool="lookup_borrower_profile", query={"borrower_id": borrower_id},
                             found=rec is not None, source=self.source, record=rec,
                             citations=(rec.borrower_id,) if rec else ())
        _log(timeline, res)
        return res

    def application(self, application_id: str, timeline: Optional[Timeline] = None) -> ApplicationLookup:
        _require_id("application_id", application_id)
        rec = self._applications.get(application_id)
        res = ApplicationLookup(tool="lookup_application", query={"application_id": application_id},
                                found=rec is not None, source=self.source, record=rec,
                                citations=(rec.application_id,) if rec else ())
        _log(timeline, res)
        return res

    def financial_history(self, borrower_id: str, window_months: int = 6,
                          timeline: Optional[Timeline] = None) -> FinancialHistoryLookup:
        """Deposits (oldest first) and loans for one borrower, plus observed figures over the
        last `window_months` deposit months. Not found -> found=False and nothing else."""
        _require_id("borrower_id", borrower_id)
        if window_months < 1:
            raise ValueError("window_months must be >= 1")
        query = {"borrower_id": borrower_id, "window_months": window_months}
        if borrower_id not in self._borrowers:
            res = FinancialHistoryLookup(tool="lookup_financial_history", query=query, found=False,
                                         source=self.source)
            _log(timeline, res)
            return res

        deposits = tuple(sorted((d for d in self._deposits.values() if d.borrower_id == borrower_id),
                                key=lambda d: d.month))
        loans = tuple(sorted((l for l in self._loans.values() if l.borrower_id == borrower_id),
                             key=lambda l: l.released))
        window = deposits[-window_months:]
        active = [l for l in loans if l.status == "active"]
        summary = FinancialSummary(
            window_months=window_months,
            months_on_record=len(window),
            months_with_inflow=sum(1 for d in window if d.inflow > 0),
            avg_monthly_inflow=round(sum(d.inflow for d in window) / len(window), 2) if window else None,
            total_inflow=round(sum(d.inflow for d in window), 2),
            active_loans=len(active),
            paid_loans=sum(1 for l in loans if l.status == "paid"),
            max_current_days_past_due=max((l.current_days_past_due for l in active), default=0),
            citations=tuple(d.deposit_id for d in window) + tuple(l.loan_id for l in loans),
        )
        res = FinancialHistoryLookup(
            tool="lookup_financial_history", query=query, found=True, source=self.source,
            deposits=deposits, loans=loans, summary=summary,
            citations=(borrower_id,) + tuple(d.deposit_id for d in deposits) + tuple(l.loan_id for l in loans))
        _log(timeline, res)
        return res


# ---------- policy ----------

_SECTIONS = (("items", "checklist"), ("cross_document_checks", "cross_document"),
             ("tamper_checks", "tamper"), ("core_banking_checks", "core_banking"))
_STOP = {"a", "an", "the", "of", "and", "or", "is", "are", "on", "in", "for", "to", "with", "by", "be"}


def _words(text: str) -> set[str]:
    return {w for w in re.split(r"[^a-z0-9]+", text.lower()) if w and w not in _STOP}


class Policy:
    """Rules from policy.yaml with their clause IDs. Read-only."""

    def __init__(self, path: Path = POLICY_FILE):
        text = Path(path).read_bytes()
        raw = yaml.safe_load(text)
        self.source = Path(path).name
        self.version = int(raw.get("version", 1))
        self.product = raw.get("product")
        self.sha256 = hashlib.sha256(text).hexdigest()
        rules = []
        for key, section in _SECTIONS:
            for r in raw.get(key, []):
                params = {k: v for k, v in r.items() if k not in ("id", "label", "clause")}
                rules.append(PolicyRule(clause_id=r["clause"], rule_id=r["id"], section=section,
                                        label=r["label"], params=params))
        seen = {}
        for r in rules:
            for k in (r.clause_id, r.rule_id):
                if k in seen:
                    raise ValueError(f"duplicate policy id/clause {k}")
                seen[k] = r
        self._rules = tuple(rules)
        self._by_clause = {r.clause_id: r for r in rules}
        self._by_rule = {r.rule_id: r for r in rules}

    def _result(self, tool, query, rules, timeline):
        res = PolicyLookup(tool=tool, query=query, found=bool(rules), source=self.source,
                           policy_version=self.version, policy_sha256=self.sha256, rules=tuple(rules),
                           citations=tuple(r.clause_id for r in rules))
        _log(timeline, res)
        return res

    def _check_product(self, product_type: str) -> bool:
        return self.product is None or product_type == self.product

    def clause(self, clause_id: str, timeline: Optional[Timeline] = None) -> PolicyLookup:
        """Exact lookup by clause ID (e.g. POL-AGRI-2.1) or rule id (e.g. name_consistency)."""
        _require_id("clause_id", clause_id)
        rule = self._by_clause.get(clause_id) or self._by_rule.get(clause_id)
        return self._result("lookup_policy_clause", {"clause_id": clause_id}, [rule] if rule else [], timeline)

    def checklist(self, product_type: str, timeline: Optional[Timeline] = None) -> PolicyLookup:
        """The required-document checklist for a product, in policy order."""
        _require_id("product_type", product_type)
        rules = [r for r in self._rules if r.section == "checklist"] if self._check_product(product_type) else []
        return self._result("retrieve_checklist", {"product_type": product_type}, rules, timeline)

    def retrieve(self, product_type: str, query_topics: list[str] | str | None = None,
                 sections: Optional[list[str]] = None, timeline: Optional[Timeline] = None) -> PolicyLookup:
        """Keyword search over rule ids and labels. Returns rules matching ANY topic, best first;
        with no topics, every rule (optionally limited to `sections`). An unknown product returns
        nothing: rules are never borrowed from another product."""
        _require_id("product_type", product_type)
        topics = [query_topics] if isinstance(query_topics, str) else list(query_topics or [])
        query = {"product_type": product_type, "query_topics": topics, "sections": sections}
        if not self._check_product(product_type):
            return self._result("retrieve_policy_clauses", query, [], timeline)
        pool = [r for r in self._rules if not sections or r.section in sections]
        if not topics:
            return self._result("retrieve_policy_clauses", query, pool, timeline)
        want = set().union(*(_words(t) for t in topics))
        scored = []
        for i, r in enumerate(pool):
            hay = _words(r.label) | _words(r.rule_id.replace("_", " ")) | _words(r.section.replace("_", " "))
            hay |= {w[:-1] for w in hay if w.endswith("s")}  # crude plural folding
            hits = len({w for w in want if w in hay or w.rstrip("s") in hay})
            if hits:
                scored.append((-hits, i, r))
        return self._result("retrieve_policy_clauses", query, [r for *_, r in sorted(scored)], timeline)


# ---------- module-level tools (the names the agent orchestrator will expose) ----------

_bank: Optional[CoreBanking] = None
_policy: Optional[Policy] = None


CORE_BANKING_SOURCE_ENV = "CORE_BANKING_SOURCE"


def core_banking() -> CoreBanking:
    """The core-banking records for this process. The synthetic file by default; Postgres only when
    CORE_BANKING_SOURCE=postgres, so a deployment that already has DATABASE_URL (the Case store) keeps
    reading the file until its core-banking tables are seeded and the flag is turned on.
    With the flag on and no DATABASE_URL, or unseeded tables, it refuses (CoreBankingUnavailable)."""
    global _bank
    if _bank is None:
        source = (os.environ.get(CORE_BANKING_SOURCE_ENV) or "file").strip().lower()
        if source == "postgres":
            url = os.environ.get("DATABASE_URL")
            if not url:
                raise CoreBankingUnavailable("CORE_BANKING_SOURCE=postgres needs DATABASE_URL")
            _bank = CoreBanking.from_postgres(url)
        elif source == "file":
            _bank = CoreBanking()
        else:
            raise CoreBankingUnavailable(f"unknown CORE_BANKING_SOURCE {source!r}: use 'file' or 'postgres'")
    return _bank


def policy() -> Policy:
    global _policy
    if _policy is None:
        _policy = Policy()
    return _policy


def lookup_borrower_profile(borrower_id: str, timeline: Optional[Timeline] = None) -> BorrowerLookup:
    return core_banking().borrower(borrower_id, timeline)


def lookup_financial_history(borrower_id: str, window_months: int = 6,
                             timeline: Optional[Timeline] = None) -> FinancialHistoryLookup:
    return core_banking().financial_history(borrower_id, window_months, timeline)


def lookup_application(application_id: str, timeline: Optional[Timeline] = None) -> ApplicationLookup:
    return core_banking().application(application_id, timeline)


def retrieve_policy_clauses(product_type: str, query_topics: list[str] | str | None = None,
                            timeline: Optional[Timeline] = None) -> PolicyLookup:
    return policy().retrieve(product_type, query_topics, timeline=timeline)


def lookup_policy_clause(clause_id: str, timeline: Optional[Timeline] = None) -> PolicyLookup:
    return policy().clause(clause_id, timeline)


def retrieve_checklist(product_type: str, timeline: Optional[Timeline] = None) -> PolicyLookup:
    return policy().checklist(product_type, timeline)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python lookup.py <borrower_id>")
    t = Timeline()
    out = {"borrower": lookup_borrower_profile(sys.argv[1], t).model_dump(mode="json"),
           "financial_history": lookup_financial_history(sys.argv[1], timeline=t).model_dump(mode="json"),
           "timeline": [e.model_dump() for e in t.events]}
    print(json.dumps(out, indent=2))
