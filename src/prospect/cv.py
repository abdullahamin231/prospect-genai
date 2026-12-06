"""F1: PDF CV -> structured, validated profile.

Pipeline: PyMuPDF/pypdf text layer -> deterministic section parser -> LLM
normalisation into the Profile schema -> Pydantic validation -> merge.
The deterministic parser is the fallback when no model is available, and it
also fills any field the model leaves empty.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field

from .llm import get_provider, parse_json
from .schemas import Education, Profile
from .safety import sanitize_untrusted_text

DEGREE_WORDS = (
    "bachelor",
    "bs ",
    "b.sc",
    "bsc",
    "master",
    "ms ",
    "m.sc",
    "msc",
    "phd",
    "ph.d",
    "doctor",
)
UNIVERSITY_WORDS = ("university", "institute", "college", "school", "academy", "iit", "nust", "fast")

SECTION_ALIASES = {
    "research_interests": ["research interest", "interests", "research areas", "areas of interest"],
    "skills": ["skills", "technical skills", "programming", "technologies", "tools"],
    "education": ["education", "academic background", "academics"],
    "publications": ["publication", "papers", "conference", "journal"],
    "experience": ["experience", "research experience", "projects", "work experience", "internship"],
}


@dataclass
class ExtractionMeta:
    provider: str = "deterministic"
    model: str = ""
    latency_ms: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    schema_valid: bool = False
    used_fallback: bool = False
    warnings: list[str] = field(default_factory=list)


def extract_text(pdf_bytes: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(pdf_bytes))
    pages = [(p.extract_text() or "") for p in reader.pages]
    return "\n".join(pages).strip()


def _sections(text: str) -> dict[str, list[str]]:
    """Split a CV into named sections using heading lines."""
    lines = [ln.strip() for ln in text.splitlines()]
    found: dict[str, list[str]] = {}
    current = None
    for ln in lines:
        low = ln.lower().strip(" :-")
        matched = None
        for name, aliases in SECTION_ALIASES.items():
            if any(low == a or low.startswith(a + ":") or low.startswith(a + " ") for a in aliases):
                matched = name
                break
        if matched:
            current = matched
            found.setdefault(current, [])
            rest = re.sub(r"^[^:]*:", "", ln).strip()
            if rest:
                found[current].append(rest)
        elif current and ln:
            found[current].append(ln)
    return found


def _clean_items(lines: list[str]) -> list[str]:
    items: list[str] = []
    for ln in lines:
        ln = ln.strip("•-–—*| \t")
        if not ln or len(ln) < 2:
            continue
        for part in re.split(r"\s*[;|]\s*", ln):
            part = part.strip(" .,")
            if 1 < len(part) <= 160:
                items.append(part)
    # de-duplicate, preserve order
    seen, out = set(), []
    for x in items:
        k = x.lower()
        if k not in seen:
            seen.add(k)
            out.append(x)
    return out


def rule_profile(text: str) -> Profile:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    email = ""
    m = re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text)
    if m:
        email = m.group(0)
    name = ""
    for ln in lines[:6]:
        if "@" in ln or re.search(r"\d{3}", ln):
            continue
        words = ln.split()
        if 1 < len(words) <= 4 and all(w[0].isupper() for w in words if w[0].isalpha()):
            name = ln
            break
    sec = _sections(text)
    interests = _clean_items(sec.get("research_interests", []))[:8]
    skills = _clean_items(sec.get("skills", []))[:15]
    pubs = _clean_items(sec.get("publications", []))[:8]
    exp = _clean_items(sec.get("experience", []))[:8]

    education: list[Education] = []
    for ln in _clean_items(sec.get("education", []))[:4]:
        if not any(w in ln.lower() for w in UNIVERSITY_WORDS + DEGREE_WORDS):
            continue
        year = ""
        ym = re.search(r"(19|20)\d{2}", ln)
        if ym:
            year = ym.group(0)
        inst = ""
        for w in UNIVERSITY_WORDS:
            if w in ln.lower():
                inst = ln
                break
        degree = ""
        for w in DEGREE_WORDS:
            if w in ln.lower():
                degree = ln
                break
        education.append(
            Education(
                degree=degree or ln[:80],
                field="",
                institution=inst[:100],
                year=year,
            )
        )
    degree_goal = "MS"
    low = text.lower()
    if "phd" in low or "ph.d" in low or "doctor" in low:
        degree_goal = "PhD"
    elif "msc" in low or "m.sc" in low:
        degree_goal = "MSc"
    summary = ""
    for ln in lines[:12]:
        if 30 < len(ln) < 300 and ("." in ln or "research" in ln.lower()):
            summary = ln
            break
    return Profile(
        name=name,
        email=email,
        degree_goal=degree_goal,
        research_interests=interests,
        skills=skills,
        education=education,
        publications=pubs,
        experience=exp,
        summary=summary,
    )


SYSTEM = (
    "You are a precise CV parser. You extract only facts that appear in the CV. "
    "Never invent a degree, skill, publication or interest. Return a single JSON object."
)

PROMPT = """Extract the student profile from this CV into exactly this JSON shape:
{{
  "name": "", "email": "", "degree_goal": "MS|MSc|PhD",
  "research_interests": ["..."], "skills": ["..."],
  "education": [{{"degree": "", "field": "", "institution": "", "year": ""}}],
  "publications": ["..."], "experience": ["..."], "summary": "one sentence"
}}

Rules:
- research_interests: 3-8 short noun phrases describing the student's research areas.
- skills: tools, languages and methods only.
- publications: keep the paper title; do not invent venues.
- summary: one sentence, grounded in the CV.

CV:
---
{cv}
---"""


def merge(primary: Profile, fallback: Profile) -> Profile:
    data = primary.model_dump()
    fb = fallback.model_dump()
    for key, value in data.items():
        if not value and fb.get(key):
            data[key] = fb[key]
    if not data.get("education") and fb.get("education"):
        data["education"] = fb["education"]
    return Profile(**data)


def extract_profile(text: str, provider=None) -> tuple[Profile, ExtractionMeta]:
    fallback = rule_profile(text)
    meta = ExtractionMeta()
    provider = provider or get_provider()
    cleaned_text, injection_matches = sanitize_untrusted_text(text)
    if injection_matches:
        meta.warnings.append("Removed instruction-like text found in CV")
    if provider is None or not text.strip():
        meta.used_fallback = True
        meta.schema_valid = True
        return fallback, meta
    prompt = PROMPT.format(cv=cleaned_text[:9000])
    result = provider.generate(prompt, SYSTEM, max_tokens=900, json_mode=True)
    meta.provider, meta.model = result.provider, result.model
    meta.latency_ms = result.latency_ms
    meta.input_tokens, meta.output_tokens = result.input_tokens, result.output_tokens
    meta.cost_usd = result.cost_usd
    if not result.text:
        meta.warnings.append(result.error or "model returned no text")
        meta.used_fallback = True
        meta.schema_valid = True
        return fallback, meta
    try:
        parsed = parse_json(result.text)
        profile = Profile(**parsed)
        meta.schema_valid = True
        return merge(profile, fallback), meta
    except Exception as exc:  # noqa: BLE001
        meta.warnings.append(f"model output rejected: {exc}")
        meta.used_fallback = True
        meta.schema_valid = True
        return fallback, meta
