"""Small text utilities shared by retrieval, generation and evaluation."""

from __future__ import annotations

import math
import re
from collections import Counter

STOP = set(
    """a an the and or of to in for on with by from at as is are was were be been being this that these those
    we our us it its their they them he she his her i you your my me not no but if then than so such can could
    may might will would should do does did done have has had using used use based via into over under between
    across within without also more most other others new novel propose proposed approach method methods results
    paper work works study studies show shows shown present presents""".split()
)

TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9+#.\-]*")
SENT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])")


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()


def tokenize(text: str, keep_stop: bool = False) -> list[str]:
    toks = TOKEN_RE.findall((text or "").lower())
    toks = [t.strip(".-") for t in toks]
    toks = [t for t in toks if t]
    if keep_stop:
        return toks
    return [t for t in toks if t not in STOP and len(t) > 1]


def sentences(text: str) -> list[str]:
    return [s.strip() for s in SENT_RE.split(normalize(text)) if s.strip()]


def words(text: str) -> list[str]:
    return re.findall(r"[A-Za-z0-9][A-Za-z0-9'+#.\-]*", text or "")


def word_count(text: str) -> int:
    return len(words(text))


def truncate(text: str, max_chars: int) -> str:
    text = normalize(text)
    if len(text) <= max_chars:
        return text
    cut = text[:max_chars].rsplit(" ", 1)[0]
    return cut + " ..."


def content_words(text: str) -> set[str]:
    return set(tokenize(text))


def numbers(text: str) -> set[str]:
    return set(re.findall(r"\b(?:19|20)\d{2}\b|\b\d+(?:\.\d+)?%?\b", text or ""))


def jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def cosine_counter(a: Counter, b: Counter) -> float:
    if not a or not b:
        return 0.0
    dot = sum(a[k] * b[k] for k in a.keys() & b.keys())
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    return dot / (na * nb) if na and nb else 0.0


def strip_citations(text: str) -> str:
    return re.sub(r"\s*\[W\d{6,}\]", "", text or "").strip()


class BM25:
    """Okapi BM25 over an in-memory collection. Deterministic and dependency-free."""

    def __init__(self, docs: list[str], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.tokens = [tokenize(d) for d in docs]
        self.n = len(self.tokens)
        self.avgdl = sum(len(t) for t in self.tokens) / max(1, self.n)
        self.tf = [Counter(t) for t in self.tokens]
        self.df: Counter = Counter()
        for t in self.tokens:
            self.df.update(set(t))
        self.idf = {
            term: math.log(1 + (self.n - df + 0.5) / (df + 0.5)) for term, df in self.df.items()
        }

    def scores(self, query: str) -> list[float]:
        q = tokenize(query)
        out = []
        for i in range(self.n):
            s = 0.0
            dl = len(self.tokens[i]) or 1
            for term in q:
                f = self.tf[i].get(term, 0)
                if f:
                    denom = f + self.k1 * (1 - self.b + self.b * dl / self.avgdl)
                    s += self.idf.get(term, 0.0) * (f * (self.k1 + 1)) / denom
            out.append(s)
        return out
