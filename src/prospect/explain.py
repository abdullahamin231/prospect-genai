"""F4: cited fit explanations.

Every sentence that describes the professor's work must cite a retrieved paper
ID. Deterministic code checks that each cited ID exists in the retrieved set and
that the cited abstract supports the sentence; otherwise the text is replaced by
a safe extractive explanation.
"""

from __future__ import annotations

import re

from . import config
from .corpus import Paper, Professor
from .llm import get_provider
from .retrieval import rank_papers
from .schemas import Citation, FitExplanation, PaperOut, Profile
from .text import sentences, strip_citations, truncate
from .verify import Verifier, is_professor_claim

SYSTEM = (
    "You explain research fit to a graduate applicant. You are precise, specific and "
    "never invent facts. Every factual sentence about the professor ends with the ID of "
    "the paper that supports it, in square brackets, exactly as supplied."
)

PROMPT = """Student profile:
{profile}

Professor: {name}, {institution}
Topics: {topics}

Retrieved papers (use ONLY these; the ID is in brackets):
{evidence}

Write 3-4 sentences explaining why this professor is a good fit. Rules:
- Cite every sentence about the professor's work, e.g. "... studies X [W1234567890]."
- Connect at most one paper to a specific student interest or skill.
- Do not mention funding, openings, prestige, or citation counts.
- Do not use the words "perfect", "ideal" or "world-class".
Return only the explanation, no heading."""


def evidence_for(profile: Profile, papers: list[Paper], k: int = 3) -> list[Paper]:
    query = profile.search_text()
    return [p for p, _ in rank_papers(query, papers, method="hybrid", k=k)]


def _evidence_block(papers: list[Paper]) -> str:
    lines = []
    for p in papers:
        lines.append(f"[{p.id}] {p.title} ({p.year}). {truncate(p.abstract, 900)}")
    return "\n".join(lines)


def _citations(text: str) -> list[str]:
    return re.findall(config.CITATION_RE, text)


def _extractive(profile: Profile, professor: Professor, evidence: list[Paper]) -> str:
    interests = profile.research_interests or ["your research area"]
    out = []
    for paper in evidence[:2]:
        first = sentences(paper.abstract)
        detail = truncate(first[0], 180) if first else truncate(paper.title, 140)
        out.append(f"Their paper \"{paper.title}\" ({paper.year}) reports that {detail} [{paper.id}].")
    out.append(
        f"This connects to your interest in {interests[0]}, and I would like to build on "
        f"these directions in a group working on {', '.join(professor.topic_names[:2]) or 'related topics'}."
    )
    return " ".join(out)


def generate_explanation(
    profile: Profile,
    professor: Professor,
    papers: list[Paper],
    verifier: Verifier | None = None,
    provider=None,
    use_model: bool = True,
) -> FitExplanation:
    verifier = verifier or Verifier(provider=provider)
    active_provider = (provider if provider is not None else get_provider()) if use_model else None
    verifier.last_meta = {
        "input_tokens": 0,
        "output_tokens": 0,
        "cost_usd": 0.0,
        "latency_ms": 0.0,
    }
    evidence = evidence_for(profile, papers)
    if not evidence:
        return FitExplanation(
            text="No recent papers were available to ground a fit explanation.",
            verified=False,
        )
    provider = active_provider
    text = ""
    meta = {}
    if provider is not None:
        prompt = PROMPT.format(
            profile=truncate(profile.search_text(), 1200),
            name=professor.name,
            institution=professor.institution,
            topics=", ".join(professor.topic_names[:5]),
            evidence=_evidence_block(evidence),
        )
        res = provider.generate(prompt, SYSTEM, max_tokens=320)
        text = (res.text or "").strip()
        meta = {
            "input_tokens": res.input_tokens,
            "output_tokens": res.output_tokens,
            "cost_usd": res.cost_usd,
            "latency_ms": res.latency_ms,
        }
    evidence_ids = {p.id for p in evidence}
    cited = _citations(text)
    if not text or not cited or not set(cited).issubset(evidence_ids):
        text = _extractive(profile, professor, evidence)
        cited = _citations(text)

    # Verify each sentence that describes the professor's work. A sentence
    # without a citation is unsupported even when the prose is otherwise true,
    # because the product contract is "every factual claim is linked".
    by_id = {p.id: p for p in evidence}
    unsupported = []
    checked = 0
    for s in sentences(text):
        if not is_professor_claim(s):
            continue
        checked += 1
        ids = _citations(s)
        if not ids:
            unsupported.append(s)
            continue
        ok = False
        for pid in ids:
            paper = by_id.get(pid)
            if paper and verifier.verify(strip_citations(s), paper).supported:
                ok = True
                break
        if not ok:
            unsupported.append(s)
    citations = [
        Citation(
            paper_id=p.id,
            title=p.title,
            year=p.year,
            url=p.url,
        )
        for p in evidence
        if p.id in set(cited)
    ]
    judge = verifier.last_meta
    return FitExplanation(
        text=text,
        citations=citations,
        verified=(not unsupported and checked > 0),
        unsupported_sentences=unsupported,
        latency_ms=round(float(meta.get("latency_ms", 0.0)) + judge.get("latency_ms", 0.0), 1),
        cost_usd=round(float(meta.get("cost_usd", 0.0)) + judge.get("cost_usd", 0.0), 6),
    )


def explanation_is_grounded(exp: FitExplanation, evidence_ids: set[str]) -> bool:
    return bool(_citations(exp.text)) and set(_citations(exp.text)).issubset(evidence_ids)
