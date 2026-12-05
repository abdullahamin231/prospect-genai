"""Claim verification: the guardrail that stops an email misquoting a professor.

Two verifiers are available:

* ``lexical``  - deterministic content-word / number / phrase entailment. Always
  available, fast, and used as the baseline and as the offline fallback.
* ``llm``      - a strict judge prompted with the claim and the cited abstract.
  Used when a generator is configured (Gemini or Qwen).

The product ships with ``llm`` when a model exists, otherwise ``lexical``; the
evaluation reports both so the difference is visible.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .corpus import Paper
from .llm import get_provider, parse_json
from .schemas import Claim, PaperOut
from .text import content_words, numbers, sentences, tokenize


def is_professor_claim(sentence: str) -> bool:
    """Heuristic: does this sentence make a factual claim about the professor?"""
    s = (sentence or "").strip()
    if not s or s.endswith("?") or len(s) < 20:
        return False
    if re.search(r"\[W\d{6,}\]", s):
        return True
    if re.search(
        r"\b(your (recent )?(work|research|paper|group|lab|study|project)|"
        r"you (have|developed|showed|study|studied|work|proposed|introduced|found)|"
        r"prof(essor)?\.?\s+[A-Z][a-z]+'s (work|research))",
        s,
    ):
        return True
    return False


@dataclass
class Support:
    supported: bool
    score: float
    reason: str
    evidence: str = ""


def _bigrams(tokens: list[str]) -> set[tuple[str, str]]:
    return {(tokens[i], tokens[i + 1]) for i in range(len(tokens) - 1)}


FRAMING_RE = re.compile(
    r"\b(their|his|her|the)\s+(recent\s+)?(paper|work|research|study|article|chapter)\b|"
    r"\b(reports?|shows?|finds?|found|argues?|proposes?|introduces?|presents?|describes?|studies|examines?)\s+that\b|"
    r"\b(professor|prof\.?)\s+[A-Z][a-z]+('s)?\b",
    re.I,
)


def _strip_framing(claim: str) -> str:
    text = re.sub(r"\[W\d{6,}\]", "", claim or "")
    text = re.sub(r"[\"“”'][^\"“”']{3,160}[\"“”']", " ", text)  # quoted paper title
    text = re.sub(r"\((?:19|20)\d{2}\)", " ", text)
    text = FRAMING_RE.sub(" ", text)
    return text


def lexical_support(claim: str, abstract: str, title: str = "") -> Support:
    claim = re.sub(r"\[W\d{6,}\]", "", claim)
    cw = content_words(claim)
    aw = content_words(abstract + " " + title)
    if not cw or not aw:
        return Support(False, 0.0, "empty claim or abstract")
    overlap = len(cw & aw) / len(cw)
    cb = _bigrams(tokenize(claim))
    ab = _bigrams(tokenize(abstract + " " + title))
    bigram = len(cb & ab) / len(cb) if cb else 0.0
    score = 0.6 * overlap + 0.4 * bigram
    claim_numbers = numbers(re.sub(r"\((?:19|20)\d{2}\)", "", claim))
    number_ok = claim_numbers.issubset(numbers(abstract + " " + title))
    best, best_score, best_bigram = "", 0.0, 0.0
    for s in sentences(abstract):
        sw = content_words(s)
        if not sw:
            continue
        s_overlap = len(cw & sw) / len(cw)
        sb = _bigrams(tokenize(s))
        s_bigram = len(cb & sb) / len(cb) if cb else 0.0
        if s_overlap + 0.25 * s_bigram > best_score + 0.25 * best_bigram:
            best, best_score, best_bigram = s, s_overlap, s_bigram

    # A quoted or lightly paraphrased abstract sentence should pass even when
    # the surrounding email prose adds framing words. Compare the de-framed
    # claim to the best supporting sentence as well as to the whole abstract.
    stripped = _strip_framing(claim)
    scw = content_words(stripped)
    s_overlap = len(scw & content_words(best)) / len(scw) if scw and best else 0.0
    scb = _bigrams(tokenize(stripped))
    sb = _bigrams(tokenize(best))
    s_bigram = len(scb & sb) / len(scb) if scb and sb else 0.0
    supported = number_ok and (
        score >= 0.42
        or bigram >= 0.5
        or s_overlap >= 0.45
        or s_bigram >= 0.5
    )
    reason = (
        f"lexical overlap {overlap:.2f}, phrase overlap {bigram:.2f}, "
        f"best-sentence overlap {s_overlap:.2f}"
        + ("" if number_ok else ", year/number not in source")
    )
    return Support(supported, round(max(score, s_overlap), 3), reason, best)


JUDGE_SYSTEM = (
    "You are a strict scientific fact-checker. You decide whether a sentence about a "
    "professor's work is entailed by the abstract it cites. Topical similarity is not "
    "support. If the abstract does not state it, answer false. Return JSON only."
)

JUDGE_PROMPT = """CLAIM: {claim}

CITED PAPER
Title: {title}
Abstract: {abstract}

Does the abstract support every factual part of the claim?
Return {{"supported": true|false, "score": 0.0-1.0, "reason": "short", "evidence": "the supporting sentence or empty"}}"""


class Verifier:
    def __init__(self, mode: str = "auto", provider=None):
        self.mode = mode
        self.provider = provider if provider is not None else (
            get_provider() if mode in ("auto", "llm") else None
        )
        self.used = "llm" if self.provider else "lexical"
        self.last_meta = {"input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0, "latency_ms": 0.0}

    def verify(self, claim: str, paper: PaperOut | dict) -> Support:
        if isinstance(paper, dict):
            paper = PaperOut(**paper)
        lexical = lexical_support(claim, paper.abstract, paper.title)
        if not self.provider:
            return lexical
        prompt = JUDGE_PROMPT.format(
            claim=claim, title=paper.title, abstract=paper.abstract[:3500] or "(no abstract)"
        )
        try:
            res = self.provider.generate(prompt, JUDGE_SYSTEM, max_tokens=220, json_mode=True)
            self.last_meta["input_tokens"] += res.input_tokens
            self.last_meta["output_tokens"] += res.output_tokens
            self.last_meta["cost_usd"] += res.cost_usd
            self.last_meta["latency_ms"] += res.latency_ms
            data = parse_json(res.text)
            score = float(data.get("score", 0.0))
            supported = bool(data.get("supported", False))
            # Never let the judge overrule a hard numeric contradiction.
            if not numbers(claim).issubset(numbers(paper.abstract + " " + paper.title)):
                supported = False
            return Support(
                supported,
                round(score, 3),
                str(data.get("reason", ""))[:200],
                str(data.get("evidence", ""))[:400] or lexical.evidence,
            )
        except Exception as exc:  # noqa: BLE001
            return Support(
                lexical.supported,
                lexical.score,
                f"judge failed ({type(exc).__name__}); {lexical.reason}",
                lexical.evidence,
            )

    def verify_claims(
        self, claims: list[Claim], papers: list[PaperOut] | list[Paper] | list[dict]
    ) -> list[Claim]:
        by_id = {}
        for p in papers:
            if isinstance(p, PaperOut):
                by_id[p.id] = p
            elif isinstance(p, Paper):
                by_id[p.id] = p
            elif isinstance(p, dict):
                by_id[p["id"]] = p
        for claim in claims:
            if not claim.paper_ids:
                claim.supported = False
                claim.reason = "no citation: claim about the professor has no source"
                continue
            best: Support | None = None
            for pid in claim.paper_ids:
                paper = by_id.get(pid)
                if paper is None:
                    continue
                s = self.verify(claim.text, paper)
                if best is None or s.score > best.score:
                    best = s
                if s.supported:
                    best = s
                    break
            if best is None:
                claim.supported = False
                claim.reason = "cited paper not in retrieved set"
            else:
                claim.supported = best.supported
                claim.support_score = best.score
                claim.reason = best.reason
                claim.evidence_sentence = best.evidence
        return claims
