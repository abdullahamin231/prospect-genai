"""F5: grounded email drafting with a claim verifier and one regeneration.

Three conditions are exposed for the T2 experiment:

* ``no_retrieval``  - the model sees only the professor's name/title/institution.
* ``rag``           - the model sees the top-3 retrieved papers.
* ``rag_verified``  - RAG plus claim extraction, verification and one regeneration.

Deterministic code owns length limits, banned phrases, citation extraction and
the decision to block unsupported sentences; the model only writes prose.
"""

from __future__ import annotations

import re

from . import config
from .corpus import Paper, Professor
from .llm import get_provider
from .retrieval import rank_papers
from .schemas import Claim, EmailDraft, Profile
from .text import sentences, strip_citations, truncate, word_count
from .verify import Verifier

SYSTEM = (
    "You write short, specific academic outreach emails for a graduate applicant. "
    "You never invent a paper, result, award, funding offer or opening. You cite the "
    "supplied paper IDs in square brackets for every sentence about the professor's work."
)

PROMPT = """Write an email from a graduate applicant to a professor.

APPLICANT
{profile}

PROFESSOR
{name}, {institution}. Research topics: {topics}.

{evidence_block}

RULES
- Start with a line "Subject: ..." then a blank line, then the email.
- 120-170 words in the body. No more than 180.
- Paragraph 1: who the applicant is and the specific research area they want to pursue.
- Paragraph 2: one or two of the professor's papers and the concrete connection to the applicant's work. Every sentence about the professor's work must cite that paper, e.g. [W1234567890].
- Paragraph 3: one short question about openings for a {degree} student in {intake}, and a polite close.
- Sign with the applicant's name.
- Do not say the professor has funding, is recruiting, or will accept the applicant.
- Do not use these phrases: {banned}.
{feedback}
Return only the email."""

NO_RETRIEVAL_BLOCK = (
    "You have NOT been given any papers. Do not cite papers and do not describe the "
    "professor's specific findings; refer only to their general research area."
)


def evidence_for(profile: Profile, papers: list[Paper], k: int = 3) -> list[Paper]:
    return [p for p, _ in rank_papers(profile.search_text(), papers, method="hybrid", k=k)]


def _evidence_block(papers: list[Paper]) -> str:
    if not papers:
        return NO_RETRIEVAL_BLOCK
    lines = ["PROFESSOR'S RECENT PAPERS (cite by ID):"]
    for p in papers:
        lines.append(f"[{p.id}] {p.title} ({p.year}). {truncate(p.abstract, 1100)}")
    return "\n".join(lines)


def _is_professor_claim(sentence: str) -> bool:
    s = sentence.strip()
    if not s or s.endswith("?") or len(s) < 20:
        return False
    if re.search(config.CITATION_RE, s):
        return True
    if re.search(
        r"\b(your (recent )?(work|research|paper|group|lab|study|project)|"
        r"you (have|developed|showed|study|studied|work|proposed|introduced|found)|"
        r"prof(essor)?\.?\s+[A-Z][a-z]+'s (work|research))",
        s,
    ):
        return True
    return False


def extract_claims(body: str, evidence_ids: set[str], profile_text: str = "") -> list[Claim]:
    claims: list[Claim] = []
    for s in sentences(body):
        if not _is_professor_claim(s):
            continue
        ids = re.findall(config.CITATION_RE, s)
        ids = [i for i in ids if i in evidence_ids]
        claims.append(Claim(text=strip_citations(s), paper_ids=ids))
    return claims


def parse_email(text: str, fallback_subject: str) -> tuple[str, str]:
    text = (text or "").strip()
    m = re.search(r"^\s*(?:subject|Subject)\s*:\s*(.+?)\s*$", text, re.M)
    subject = m.group(1).strip() if m else fallback_subject
    body = text[m.end() :].strip() if m else text
    body = re.sub(r"^```(?:text)?|```$", "", body).strip()
    return subject[:160], body


def enforce_style(body: str) -> tuple[str, list[str], int]:
    banned = [p for p in config.BANNED_PHRASES if p in body.lower()]
    wc = word_count(body)
    if wc > config.MAX_EMAIL_WORDS:
        # trim at a sentence boundary, then restore the signature
        kept, total = [], 0
        for s in sentences(body):
            n = word_count(s)
            if total + n > config.MAX_EMAIL_WORDS - 8:
                break
            kept.append(s)
            total += n
        sig = ""
        m = re.search(r"(Best regards|Kind regards|Sincerely|Regards)[,\s].*$", body, re.S | re.I)
        if m:
            sig = m.group(0).strip()
        body = " ".join(kept).strip()
        if sig and sig not in body:
            body = body + "\n\n" + sig
        wc = word_count(body)
    return body, banned, wc


def _extractive(
    profile: Profile, professor: Professor, evidence: list[Paper], degree: str, intake: str
) -> tuple[str, str]:
    interest = (profile.research_interests or ["machine learning"])[0]
    last = professor.name.split()[-1]
    subject = f"Prospective {degree} student interested in {interest}"
    paras = [
        f"Dear Professor {last},",
        f"I am a final-year student applying for {degree} positions for {intake}. "
        f"My work is in {interest}, and I am looking for a group where I can continue it.",
    ]
    for paper in evidence[:2]:
        first = sentences(paper.abstract)
        detail = truncate(first[0], 160) if first else truncate(paper.title, 130)
        paras.append(
            f"Your paper \"{paper.title}\" ({paper.year}) reports that {detail} [{paper.id}]. "
            f"This is close to the direction I want to pursue, particularly the part on {interest}."
        )
    paras.append(
        f"Would you have an opening for a {degree} student in {intake}, or advice on whether my "
        f"background would fit your group? I have attached my CV and would be glad to send more detail."
    )
    paras.append(f"Best regards,\n{profile.name or 'Applicant'}")
    return subject, "\n\n".join(paras)


def _call_model(prompt: str, max_tokens: int = 420):
    provider = get_provider()
    if provider is None:
        return None
    return provider.generate(prompt, SYSTEM, max_tokens=max_tokens)


def draft_email(
    profile: Profile,
    professor: Professor,
    papers: list[Paper],
    mode: str = "rag_verified",
    degree: str = "MS",
    intake: str = "Fall 2027",
    verifier: Verifier | None = None,
) -> EmailDraft:
    verifier = verifier or Verifier()
    # Keep judge cost and latency local to this email even when a verifier is
    # reused by a service or evaluation run.
    verifier.last_meta = {
        "input_tokens": 0,
        "output_tokens": 0,
        "cost_usd": 0.0,
        "latency_ms": 0.0,
    }
    evidence = [] if mode == "no_retrieval" else evidence_for(profile, papers)
    evidence_ids = {p.id for p in evidence}
    cost = tokens_in = tokens_out = 0.0
    latency = 0.0
    fallback_subject = f"Prospective {degree} student interested in {(profile.research_interests or ['research'])[0]}"

    def generate(feedback: str = "") -> tuple[str, str]:
        nonlocal cost, tokens_in, tokens_out, latency
        res = _call_model(
            PROMPT.format(
                profile=truncate(profile.search_text(), 1100),
                name=professor.name,
                institution=professor.institution,
                topics=", ".join(professor.topic_names[:5]),
                evidence_block=_evidence_block(evidence),
                degree=degree,
                intake=intake,
                banned="; ".join(config.BANNED_PHRASES[:5]),
                feedback=feedback,
            )
        )
        if res is None:
            return _extractive(profile, professor, evidence, degree, intake)
        cost += res.cost_usd
        tokens_in += res.input_tokens
        tokens_out += res.output_tokens
        latency += res.latency_ms
        return parse_email(res.text, fallback_subject)

    subject, body = generate()
    body, banned, wc = enforce_style(body)

    claims = extract_claims(body, evidence_ids, profile.search_text())
    claims = verifier.verify_claims(claims, evidence)
    unsupported = sum(1 for c in claims if not c.supported)
    regenerated = False

    if mode == "rag_verified" and unsupported and get_provider() is not None:
        bad = [c.text for c in claims if not c.supported][:4]
        feedback = (
            "\nREWRITE REQUIRED. These sentences were not supported by the cited abstracts:\n- "
            + "\n- ".join(bad)
            + "\nRemove them or cite a supplied paper that states them. Do not invent support.\n"
        )
        subject, body = generate(feedback)
        body, banned, wc = enforce_style(body)
        claims = verifier.verify_claims(
            extract_claims(body, evidence_ids, profile.search_text()), evidence
        )
        unsupported = sum(1 for c in claims if not c.supported)
        regenerated = True

    meta = verifier.last_meta
    cost += meta.get("cost_usd", 0.0)
    tokens_in += meta.get("input_tokens", 0)
    tokens_out += meta.get("output_tokens", 0)
    latency += meta.get("latency_ms", 0.0)

    return EmailDraft(
        subject=subject,
        body=body,
        claims=claims,
        unsupported=unsupported,
        verified=(unsupported == 0 and bool(claims)),
        regenerated=regenerated,
        banned_phrases=banned,
        word_count=wc,
        mode=mode,  # type: ignore[arg-type]
        latency_ms=round(latency, 1),
        cost_usd=round(cost, 6),
        input_tokens=int(tokens_in),
        output_tokens=int(tokens_out),
    )
