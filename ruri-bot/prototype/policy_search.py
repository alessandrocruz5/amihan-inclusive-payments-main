"""Policy search: keyword search over unstructured policy text (lending manual, BSP circulars).

CLAUDE.md guardrail 3 keeps two kinds of lookup apart. Customer records and the checklist rules in
policy.yaml are exact lookups (lookup.py). This module is the other kind: a ranked search over prose
documents, for questions like "what does the manual say about tenants without a land title?".

Corpus: Markdown files under policy_docs/ (or POLICY_DOCS_DIR) with a YAML header naming the
document (id, title, source_kind manual | bsp_circular, synthetic, source). Each numbered `##`
heading is one passage, cited as <doc id>-S<number>, e.g. MAN-AGRI-S2.2. Files without an id are
not indexed. The prototype ships one SYNTHETIC manual and no BSP circulars (see policy_docs/bsp).

Ranking: BM25 over passage heading + text, with a small fixed list of English, Tagalog and Cebuano
synonyms (titulo -> title, resibo -> receipt...). Deterministic and offline: the same corpus and
query always give the same passages, so an audit log can be replayed. Below a minimum score nothing
is returned and found is False: a question no passage covers goes to a person, nothing is guessed.

Agent output never contains passage text: RuriBot attaches passage IDs to the needs it leaves open,
and the officer reads the passage itself. Nothing here approves, declines or scores.
"""
from __future__ import annotations

import hashlib
import math
import os
import re
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Literal, Optional

import yaml
from pydantic import BaseModel, ConfigDict

BASE = Path(__file__).parent
DOCS_DIR = Path(os.environ.get("POLICY_DOCS_DIR") or (BASE / "policy_docs"))
SourceKind = Literal["manual", "bsp_circular"]
MIN_SCORE = 2.0       # below this nothing counts as found
REL_CUTOFF = 0.4      # hits below this share of the top score are dropped
K1, B = 1.2, 0.75

STOP = set("""a an and are as at be by can do does for from has have how i if in is it its me my no not of on or
our should so that the their them then there these they this to us was we what when where which who will with
you your ang ng mga sa na po ba ko ako ka mo ni si at ay kung para pa lang din rin yung iyong niya nila namin
kami tayo kayo ito iyan iyon may wala o ug sa ang mga nga og ba si ni kay ko nako ako imo ka mi kami sila
""".split())
SYNONYMS = {  # query term -> extra terms (lower-case, already tokenised form)
    "titulo": ["title", "land"], "lupa": ["land", "farm"], "yuta": ["land", "farm"], "upa": ["lease", "tenancy"],
    "abang": ["lease", "tenancy"], "tenant": ["tenancy", "lease"], "tax": ["declaration"],
    "resibo": ["receipts"], "receipt": ["receipts"], "kita": ["income"], "sweldo": ["income"],
    "gcash": ["ewallet", "statement"], "wallet": ["ewallet"], "ewallet": ["statement"],
    "lisensya": ["id"], "license": ["id"], "philsys": ["national", "id"], "identification": ["id"],
    "expire": ["expired"], "paso": ["expired"], "luma": ["older", "replace"],
    "utang": ["loan"], "atraso": ["past", "due"], "overdue": ["past", "due"], "late": ["past", "due"],
    "kasal": ["marriage", "surname"], "apelyido": ["surname", "name"], "married": ["marriage", "surname"],
    "tirahan": ["address"], "puyanan": ["address"], "lipat": ["moved", "address"],
    "kapanganakan": ["birth"], "birthday": ["birth"],
    "peke": ["alteration", "original"], "fake": ["alteration", "original"], "edited": ["alteration"],
    "tampered": ["alteration"], "altered": ["alteration"],
    "magsasaka": ["farmer", "farm"], "maguuma": ["farmer", "farm"], "rsbsa": ["registration", "farmer"],
    "miyembro": ["member", "membership"], "deposito": ["deposit"], "ipon": ["deposit"],
    "bagyo": ["typhoon"], "ani": ["harvest"], "anihan": ["harvest"],
}


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Passage(_Strict):
    passage_id: str
    doc_id: str
    doc_title: str
    source_kind: SourceKind
    synthetic: bool
    source: str
    section: str
    heading: str
    text: str


class Hit(_Strict):
    passage_id: str
    doc_id: str
    doc_title: str
    source_kind: SourceKind
    synthetic: bool
    heading: str
    score: float
    matched: tuple[str, ...]   # query terms found in the passage
    excerpt: str


class SearchResult(_Strict):
    tool: Literal["search_policy"] = "search_policy"
    query: str
    sources: tuple[str, ...]
    found: bool
    corpus_sha256: str
    hits: tuple[Hit, ...]
    citations: tuple[str, ...]


def _fold(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()


def tokens(text: str) -> list[str]:
    out = []
    for w in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", _fold(text)):
        w = w.replace("-", "")  # e-wallet -> ewallet, puy-anan -> puyanan
        if w in STOP or len(w) < 2:
            continue
        if len(w) > 4 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]  # crude plural folding: receipts -> receipt, documents -> document
        out.append(w)
    return out


def _expand(q: list[str]) -> list[str]:
    extra = [s for t in q for s in SYNONYMS.get(t, [])]
    return q + [t for t in tokens(" ".join(extra)) if t not in q]


class Corpus:
    def __init__(self, root: Path = DOCS_DIR):
        self.root = Path(root)
        self.passages: list[Passage] = []
        h = hashlib.sha256()
        for f in sorted(self.root.rglob("*.md")):
            raw = f.read_text(encoding="utf-8").replace("\r\n", "\n")
            h.update(f.relative_to(self.root).as_posix().encode() + b"\0" + raw.encode())
            m = re.match(r"^---\n(.*?)\n---\n(.*)$", raw, re.S)
            if not m:
                continue
            meta = yaml.safe_load(m.group(1)) or {}
            if not meta.get("id"):
                continue
            self._split(meta, m.group(2))
        self.sha256 = h.hexdigest()
        ids = [p.passage_id for p in self.passages]
        dup = {i for i in ids if ids.count(i) > 1}
        if dup:
            raise ValueError(f"duplicate passage ids: {sorted(dup)}")
        self._by_id = {p.passage_id: p for p in self.passages}
        self._tf = [Counter(tokens(p.heading) * 2 + tokens(p.text)) for p in self.passages]
        self._len = [sum(c.values()) for c in self._tf]
        self._avg = (sum(self._len) / len(self._len)) if self._len else 1.0
        df = Counter(t for c in self._tf for t in c)
        n = len(self.passages)
        self._idf = {t: math.log(1 + (n - d + 0.5) / (d + 0.5)) for t, d in df.items()}

    def _split(self, meta: dict, body: str):
        kind = meta.get("source_kind", "manual")
        if kind not in ("manual", "bsp_circular"):
            raise ValueError(f"{meta['id']}: source_kind must be manual or bsp_circular")
        parts = re.split(r"^## +", body, flags=re.M)[1:]
        for part in parts:
            heading, _, text = part.partition("\n")
            num = re.match(r"(\d+(?:\.\d+)*)\s+(.*)", heading.strip())
            if not num:
                continue  # unnumbered headings are not citable passages
            self.passages.append(Passage(
                passage_id=f"{meta['id']}-S{num.group(1)}", doc_id=str(meta["id"]), doc_title=str(meta.get("title", meta["id"])),
                source_kind=kind, synthetic=bool(meta.get("synthetic", False)), source=str(meta.get("source", "")),
                section=num.group(1), heading=num.group(2).strip(), text=" ".join(text.split())))

    def passage(self, passage_id: str) -> Optional[Passage]:
        return self._by_id.get(passage_id)

    def search(self, query: str, k: int = 5, sources: Optional[list[str]] = None) -> SearchResult:
        query = (query or "").strip()
        if not query:
            raise ValueError("empty query")
        if len(query) > 500:
            raise ValueError("query is limited to 500 characters")
        srcs = tuple(sources or ("manual", "bsp_circular"))
        q = _expand(tokens(query))
        scored = []
        for i, p in enumerate(self.passages):
            if p.source_kind not in srcs:
                continue
            tf, dl, s, matched = self._tf[i], self._len[i], 0.0, []
            for t in dict.fromkeys(q):
                f = tf.get(t, 0)
                if f:
                    s += self._idf[t] * f * (K1 + 1) / (f + K1 * (1 - B + B * dl / self._avg))
                    matched.append(t)
            if s >= MIN_SCORE:
                scored.append((-round(s, 6), p.passage_id, s, matched, p))
        scored.sort()
        top = scored[0][2] if scored else 0
        hits = tuple(Hit(passage_id=p.passage_id, doc_id=p.doc_id, doc_title=p.doc_title, source_kind=p.source_kind,
                         synthetic=p.synthetic, heading=p.heading, score=round(s, 3), matched=tuple(m),
                         excerpt=p.text[:280] + ("..." if len(p.text) > 280 else ""))
                     for _, _, s, m, p in scored if s >= REL_CUTOFF * top)[:max(1, min(k, 20))]
        return SearchResult(query=query, sources=srcs, found=bool(hits), corpus_sha256=self.sha256, hits=hits,
                            citations=tuple(h.passage_id for h in hits))

    def documents(self) -> list[dict]:
        docs = {}
        for p in self.passages:
            d = docs.setdefault(p.doc_id, {"doc_id": p.doc_id, "title": p.doc_title, "source_kind": p.source_kind,
                                           "synthetic": p.synthetic, "source": p.source, "passages": 0})
            d["passages"] += 1
        return list(docs.values())


_corpus: Optional[Corpus] = None


def corpus() -> Corpus:
    global _corpus
    if _corpus is None:
        _corpus = Corpus()
    return _corpus


def search_policy(query: str, k: int = 5, sources: Optional[list[str]] = None, timeline=None) -> SearchResult:
    """The agent's tool. Logs the query and the passage IDs returned, never the passage text."""
    res = corpus().search(query, k, sources)
    if timeline is not None:
        timeline.log("lookup", "search_policy", {"query": query, "k": k, "sources": list(res.sources)},
                     {"found": res.found, "source": "policy_docs", "corpus_sha256": res.corpus_sha256,
                      "hits": [{"passage_id": h.passage_id, "score": h.score} for h in res.hits],
                      "citations": list(res.citations)})
    return res
